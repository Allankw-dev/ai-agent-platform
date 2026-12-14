"""The model provider boundary.

The engine speaks only the neutral types in this module. Each provider client translates them to
its own wire format, so the loop can be tested with a scripted fake and a provider can be added
without touching the engine.

Conversation messages are plain JSON-serializable dicts (so a run can be checkpointed later):

    {"role": "user", "text": "..."}
    {"role": "assistant", "text": "...", "tool_calls": [{"id", "name", "args"}],
     "provider_state": ...}
    {"role": "tool", "results": [{"id", "name", "content": "...", "is_error": bool}]}

`provider_state` is whatever the provider returned for that turn, stored verbatim and sent back
verbatim. Some providers require this: Gemini 3 and newer reject a function-calling request with
a 400 if the "thought signatures" they issued are not returned exactly as received.
"""

import enum
from dataclasses import dataclass
from typing import Any, Protocol

from app.core.config import get_settings
from app.models.enums import LLMProvider, RunErrorCode

Message = dict[str, Any]
ToolSpec = dict[str, Any]  # {"name": str, "description": str, "input_schema": JSON Schema}


class LLMError(Exception):
    """The provider could not answer. The message is safe to show to users."""

    def __init__(self, message: str, code: RunErrorCode | None = None) -> None:
        super().__init__(message)
        self.code = code


class FinishReason(enum.StrEnum):
    STOP = "stop"  # the model finished its answer
    TOOL_CALLS = "tool_calls"  # the model wants tools run before it continues
    MAX_TOKENS = "max_tokens"  # the reply was cut off by the output limit
    REFUSED = "refused"  # blocked by the provider's safety systems


@dataclass(frozen=True)
class ToolCall:
    id: str
    name: str  # the name the model saw (see ToolDefinition.llm_name)
    args: Any


@dataclass(frozen=True)
class LLMResponse:
    text: str
    tool_calls: list[ToolCall]
    finish: FinishReason
    input_tokens: int
    output_tokens: int  # includes hidden "thinking" tokens, which providers bill as output
    provider_state: Any = None


@dataclass(frozen=True)
class ModelInfo:
    id: str  # what an agent's `model` must be
    name: str  # what people call it


class LLMClient(Protocol):
    async def complete(
        self,
        *,
        model: str,
        system: str,
        messages: list[Message],
        tools: list[ToolSpec],
        max_output_tokens: int | None,
    ) -> LLMResponse: ...


def user_message(text: str) -> Message:
    return {"role": "user", "text": text}


def assistant_message(response: LLMResponse) -> Message:
    return {
        "role": "assistant",
        "text": response.text,
        "tool_calls": [{"id": c.id, "name": c.name, "args": c.args} for c in response.tool_calls],
        "provider_state": response.provider_state,
    }


def tool_message(results: list[dict[str, Any]]) -> Message:
    return {"role": "tool", "results": results}


class ProviderClient(LLMClient, Protocol):
    """A provider's own client: besides answering, it can say which models its key may use."""

    async def list_models(self) -> list[ModelInfo]: ...


CONNECT_FIRST = (
    "Connect an AI provider to run agents. An owner or admin can do this in the Integrations tab; "
    "then choose it in the agent's settings."
)


def provider_client(
    provider: LLMProvider,
    api_key: str,
    *,
    key_name: str,
    base_url: str | None = None,
    timeout_seconds: float | None = None,
) -> ProviderClient:
    """The client for a provider, using this key. `key_name` is how messages refer to the key.

    `base_url` is only for a provider that has no address of its own (a custom connection).
    """
    settings = get_settings()
    if provider.value not in settings.enabled_llm_providers:
        raise LLMError(f"The {provider.value} provider is not enabled on this platform.")
    timeout = timeout_seconds or settings.llm_timeout_seconds
    if provider is LLMProvider.GEMINI:
        from app.engine.gemini import GeminiClient

        return GeminiClient(
            api_key=api_key,
            key_name=key_name,
            base_url=settings.gemini_base_url,
            timeout=timeout,
        )
    from app.engine.chat_completions import SERVICES, ChatCompletionsClient

    if provider in SERVICES:
        return ChatCompletionsClient(
            SERVICES[provider],
            api_key=api_key,
            key_name=key_name,
            base_url=base_url,
            timeout=timeout,
        )
    raise LLMError(f"The {provider.value} provider is not implemented yet.")


def limited(client: LLMClient, provider: LLMProvider, *, scope: str | None = None) -> LLMClient:
    """The client, made to respect the provider's limits. `scope` is the connection it uses."""
    from app.engine.provider_limiter import LimitedLLM, ProviderLimiter

    limiter = ProviderLimiter.from_settings(get_settings())
    return LimitedLLM(client, provider.value, limiter, scope=scope)


def platform_key(provider: LLMProvider) -> str | None:
    """The platform's own key for this provider, if it has one that organizations may use."""
    settings = get_settings()
    if provider is not LLMProvider.GEMINI or provider.value not in settings.enabled_llm_providers:
        return None
    if settings.gemini_api_key is None or not settings.platform_ai_key_shared:
        return None
    return settings.gemini_api_key.get_secret_value()


def get_llm_client(provider: LLMProvider) -> LLMClient:
    """The client that uses the platform's own key, or LLMError if that cannot be used."""
    key = platform_key(provider)
    if key is None:
        raise LLMError(CONNECT_FIRST)
    return limited(provider_client(provider, key, key_name="the platform's API key"), provider)
