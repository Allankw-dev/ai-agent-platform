"""Calling an AI provider over HTTP: what every provider's client has in common.

- The key is sent in a header, only to the configured address. Redirects are never followed.
- 429 and 5xx answers to a question are retried briefly.
- Nothing a provider says in an error is repeated: it may contain part of the key or the prompt.
- Replies are read up to a limit, so a server cannot fill the worker's memory.
"""

import asyncio
import json
import ssl
import time
from collections.abc import Callable
from typing import Any

import httpcore
import httpx
import structlog

from app.engine.llm import LLMError
from app.models.enums import RunErrorCode
from app.tools.netsafety import (
    AddressNotAllowedError,
    HostResolutionError,
    SafeNetworkBackend,
    system_resolver,
)

log = structlog.get_logger()

RETRY_DELAYS = (2.0, 6.0)  # seconds between attempts for 429 / 5xx (so three attempts in all)
# A request that already made us wait this long before failing will not recover in a few seconds
# (an overloaded model can take close to a minute to say so), so it is not retried.
SLOW_FAILURE_SECONDS = 15.0
MAX_REPLY_BYTES = 20_000_000  # a full model list is a few MB; an answer is far smaller
UNREADABLE = "The AI provider's reply could not be read. Try again."
UNREACHABLE = "The AI provider could not be reached."


class PublicOnlyTransport(httpx.AsyncHTTPTransport):
    """Connects only to public addresses. For addresses that a customer typed in."""

    def __init__(self) -> None:
        super().__init__()
        # httpx has no option for this; httpcore, which it is built on, does.
        self._pool = httpcore.AsyncConnectionPool(
            ssl_context=ssl.create_default_context(),
            network_backend=SafeNetworkBackend(resolver=system_resolver),
        )


def error_for_status(status: int, model: str) -> LLMError:
    if status == 402:
        return LLMError("The account with the AI provider has no credit left. Add some there.")
    if status == 403:
        return LLMError(
            f"The AI provider's account is not allowed to use the model {model!r}, or the request "
            "was blocked by the provider."
        )
    if status == 404:
        return LLMError(f"The AI provider does not know the model {model!r}.")
    if status == 413:
        return LLMError(f"The conversation is too long for the model {model!r} on this plan.")
    if status == 429:
        return LLMError(
            "The AI provider is rate limiting requests (free tiers have strict per-minute "
            "limits). Wait a minute and try again."
        )
    if status == 503:
        return LLMError(
            f"The model {model!r} is overloaded right now (HTTP 503). Try again in a few "
            "minutes or choose another model.",
            RunErrorCode.MODEL_OVERLOADED,
        )
    if status >= 500:
        return LLMError("The AI provider is temporarily unavailable. Try again soon.")
    return LLMError(f"The AI provider rejected the request (HTTP {status}).")


def unauthorized(status: int, _body: bytes) -> bool:
    return status == 401


def nothing_special(_status: int, _body: bytes, _model: str) -> LLMError | None:
    return None


def json_object(body: bytes) -> dict[str, Any]:
    try:
        payload = json.loads(body)
    except (ValueError, RecursionError):
        payload = None
    if not isinstance(payload, dict):
        raise LLMError(UNREADABLE)
    return payload


class ProviderHttp:
    """Requests to one provider with one key. `key_name` is how messages refer to the key."""

    def __init__(
        self,
        *,
        base_url: str,
        api_key: str,
        key_name: str,
        key_header: tuple[str, str],  # the header that carries the key, and what precedes the key
        timeout: float,
        key_refused: Callable[[int, bytes], bool] = unauthorized,
        # A better message for an error only this provider has, or None for the usual one.
        explain: Callable[[int, bytes, str], LLMError | None] = nothing_special,
        public_only: bool = False,
        retry_delays: tuple[float, ...] = RETRY_DELAYS,
        transport: httpx.AsyncBaseTransport | None = None,
        clock: Callable[[], float] = time.monotonic,
    ) -> None:
        self.base_url = base_url.rstrip("/")
        self._api_key = api_key
        self._key_name = key_name
        self._key_header = key_header
        self._timeout = timeout
        self._key_refused = key_refused
        self._explain = explain
        self._public_only = public_only
        self._retry_delays = retry_delays
        self._transport = transport
        self._clock = clock

    async def get(self, path: str, params: dict[str, str | int] | None = None) -> dict[str, Any]:
        """Ask for information. Someone is waiting for it, so a failure is not retried."""
        async with self._client() as client:
            try:
                status, body = await self._send(client, "GET", path, params=params)
            except httpx.HTTPError as exc:
                log.warning("llm.connection_error", error=type(exc).__name__)
                raise LLMError(UNREACHABLE) from None
        if status != 200:
            log.warning("llm.status_error", status=status)
            raise self._error(status, body, "models")
        return json_object(body)

    async def post(self, path: str, question: dict[str, Any], model: str) -> dict[str, Any]:
        attempts = len(self._retry_delays) + 1
        async with self._client() as client:
            for attempt in range(attempts):
                started = self._clock()
                try:
                    status, body = await self._send(client, "POST", path, json=question)
                except httpx.ConnectTimeout:
                    log.warning("llm.connect_timeout", model=model)
                    raise LLMError(UNREACHABLE) from None
                except httpx.TimeoutException:
                    log.warning("llm.read_timeout", model=model, seconds=self._timeout)
                    raise LLMError(
                        f"The model {model!r} did not answer within {self._timeout:g} seconds; it "
                        "may be overloaded. Try again or choose another model.",
                        RunErrorCode.MODEL_OVERLOADED,
                    ) from None
                except httpx.HTTPError as exc:
                    log.warning("llm.connection_error", model=model, error=type(exc).__name__)
                    raise LLMError(UNREACHABLE) from None

                if status == 200:
                    return json_object(body)
                retryable = status == 429 or status >= 500
                slow = self._clock() - started > SLOW_FAILURE_SECONDS
                if retryable and not slow and attempt < attempts - 1:
                    await asyncio.sleep(self._retry_delays[attempt])
                    continue
                log.warning("llm.status_error", status=status, model=model)
                raise self._error(status, body, model)
        raise LLMError(UNREACHABLE)  # pragma: no cover

    def _client(self) -> httpx.AsyncClient:
        if self._transport is not None or not self._public_only:
            return httpx.AsyncClient(timeout=self._timeout, transport=self._transport)
        # trust_env=False: a proxy from the environment would go around the address check.
        return httpx.AsyncClient(
            timeout=self._timeout, transport=PublicOnlyTransport(), trust_env=False
        )

    async def _send(
        self, client: httpx.AsyncClient, method: str, path: str, **extra: Any
    ) -> tuple[int, bytes]:
        key = self._api_key
        if not key.isascii() or not key.isprintable() or " " in key:
            # Sending it would fail inside the HTTP library, with the key in the error's text.
            raise LLMError(
                f"The AI provider cannot accept {self._key_name}: it contains characters that no "
                "key has. Copy the key again and save it."
            )
        header, prefix = self._key_header
        try:
            async with client.stream(
                method, f"{self.base_url}{path}", headers={header: f"{prefix}{key}"}, **extra
            ) as response:
                body = bytearray()
                async for chunk in response.aiter_bytes():
                    body += chunk
                    if len(body) > MAX_REPLY_BYTES:
                        raise LLMError(UNREADABLE)
                return response.status_code, bytes(body)
        except AddressNotAllowedError:
            raise LLMError("The AI connection's address is not on the public internet.") from None
        except HostResolutionError:
            raise LLMError("The AI connection's address could not be found.") from None

    def _error(self, status: int, body: bytes, model: str) -> LLMError:
        if self._key_refused(status, body):
            return LLMError(f"The AI provider rejected {self._key_name}.")
        return self._explain(status, body, model) or error_for_status(status, model)
