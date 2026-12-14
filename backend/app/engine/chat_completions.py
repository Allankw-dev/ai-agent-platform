"""The Chat Completions format, which many AI services share, using httpx.

One client serves all of them. What differs between services is written down in `Service`, from each
one's documentation (read 2026-12-14). Notes that matter:

- Some services need the model's reasoning back with the next request: DeepSeek answers a request
  that has tools with a 400 without it. Only the fields a service is known to read are sent back
  (`returns`), because others refuse fields they do not know (Groq does for a message's `name`).
- OpenRouter's model list is public, so it proves nothing about the key: `key_check` does.
- OpenRouter can report a failure inside a reply with status 200.
- Any service can be used by address (`CUSTOM`). Such a server is not trusted: it must be on the
  public internet, and its replies are checked like anybody's input.
"""

import json
import uuid
from dataclasses import dataclass, field
from typing import Any

import httpx

from app.engine.llm import (
    FinishReason,
    LLMError,
    LLMResponse,
    Message,
    ModelInfo,
    ToolCall,
    ToolSpec,
)
from app.engine.provider_http import RETRY_DELAYS, UNREADABLE, ProviderHttp, error_for_status
from app.models.enums import LLMProvider

CHARS_PER_TOKEN = 4  # a rough rule, for services that do not count tokens
MAX_COUNTED_TOKENS = 100_000_000  # a count above this is not believable


@dataclass(frozen=True)
class Service:
    base_url: str | None  # None: the connection says where
    # Fields of the model's reply to send back with it. Of each group, the first that is present.
    returns: tuple[tuple[str, ...], ...] = ()
    key_check: str | None = None  # a path that refuses a wrong key, if the model list does not
    models_filter: dict[str, str | int] = field(default_factory=dict)


OPENROUTER = Service(
    "https://openrouter.ai/api/v1",
    returns=(("reasoning_details", "reasoning"),),
    key_check="/key",
    models_filter={"supported_parameters": "tools"},
)
GROQ = Service("https://api.groq.com/openai/v1")
MISTRAL = Service("https://api.mistral.ai/v1")
DEEPSEEK = Service("https://api.deepseek.com", returns=(("reasoning_content",),))
# A server that sends reasoning_content is following DeepSeek's format, so it can read it back.
CUSTOM = Service(None, returns=(("reasoning_content",),))

SERVICES: dict[LLMProvider, Service] = {
    LLMProvider.OPENROUTER: OPENROUTER,
    LLMProvider.GROQ: GROQ,
    LLMProvider.MISTRAL: MISTRAL,
    LLMProvider.DEEPSEEK: DEEPSEEK,
    LLMProvider.CUSTOM: CUSTOM,
}


def _explain(status: int, body: bytes, model: str) -> LLMError | None:
    """Groq's answer when the model wrote a tool call that cannot be read."""
    if status != 400 or b"tool_use_failed" not in body:
        return None
    return LLMError(
        f"The model {model!r} could not write a valid tool call. Try again or choose another model."
    )


def to_messages(system: str, messages: list[Message]) -> list[dict[str, Any]]:
    converted: list[dict[str, Any]] = [{"role": "system", "content": system}]
    for message in messages:
        role = message["role"]
        if role == "user":
            converted.append({"role": "user", "content": message["text"]})
        elif role == "assistant":
            state = message.get("provider_state")
            converted.append(
                {"role": "assistant", **(state if isinstance(state, dict) else _rebuilt(message))}
            )
        elif role == "tool":
            for result in message["results"]:
                text = result["content"]
                converted.append(
                    {
                        "role": "tool",
                        "tool_call_id": result["id"],
                        "content": f"Error: {text}" if result.get("is_error") else text,
                    }
                )
    return converted


def _rebuilt(message: Message) -> dict[str, Any]:
    calls = [
        _wire_call(call["id"], call["name"], json.dumps(call["args"]))
        for call in message.get("tool_calls", [])
    ]
    content = {"content": message.get("text") or ""}
    return {**content, "tool_calls": calls} if calls else content


def _wire_call(call_id: str, name: str, arguments: str) -> dict[str, Any]:
    return {
        "id": call_id,
        "type": "function",
        "function": {"name": name, "arguments": arguments},
    }


def _read_call(raw: Any) -> tuple[ToolCall, dict[str, Any]]:
    """A call as the engine sees it, and as it is sent back to the service."""
    function = raw.get("function") if isinstance(raw, dict) else None
    if not isinstance(function, dict):
        raise LLMError(UNREADABLE)
    name = function.get("name")
    if not isinstance(name, str) or not name:
        raise LLMError(UNREADABLE)
    # Mistral's ids are exactly nine letters and digits, so one made here is too.
    call_id = str(raw.get("id") or uuid.uuid4().hex[:9])
    written = function.get("arguments") or "{}"
    args = written
    if isinstance(written, str):
        try:
            args = json.loads(written)
        except (ValueError, RecursionError):
            pass  # the engine tells the model that its arguments were not valid
    arguments = json.dumps(args) if isinstance(args, dict) else "{}"
    if isinstance(written, str) and isinstance(args, dict):
        arguments = written  # exactly as received
    return ToolCall(id=call_id, name=name, args=args), _wire_call(call_id, name, arguments)


def _text(content: Any) -> str:
    """The answer's text. Mistral's reasoning models send pieces, some of which are thinking."""
    if content is None:
        return ""
    if isinstance(content, str):
        return content
    if not isinstance(content, list):
        raise LLMError(UNREADABLE)
    return "".join(
        piece["text"]
        for piece in content
        if isinstance(piece, dict)
        and piece.get("type") == "text"
        and isinstance(piece.get("text"), str)
    )


def _finish(reason: Any, calls: list[ToolCall]) -> FinishReason:
    if reason in ("length", "model_length"):
        return FinishReason.MAX_TOKENS
    if reason == "content_filter":
        return FinishReason.REFUSED
    if reason in ("stop", "tool_calls", None):
        return FinishReason.TOOL_CALLS if calls else FinishReason.STOP
    raise LLMError(f"The AI provider stopped unexpectedly ({str(reason)[:40]}).")


def _tokens(usage: Any, name: str, measured: Any) -> int:
    """The service's count, or an estimate. Never nothing: budgets and quotas rely on it."""
    count = usage.get(name) if isinstance(usage, dict) else None
    if isinstance(count, int) and 0 <= count <= MAX_COUNTED_TOKENS:
        return count
    return len(json.dumps(measured, ensure_ascii=False)) // CHARS_PER_TOKEN + 1


class ChatCompletionsClient:
    def __init__(
        self,
        service: Service,
        *,
        api_key: str,
        key_name: str,
        timeout: float,
        base_url: str | None = None,  # only for a service that has no address of its own
        retry_delays: tuple[float, ...] = RETRY_DELAYS,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        address = service.base_url or base_url
        if not address:
            raise LLMError("This AI connection has no address. An admin can add it.")
        self._service = service
        self._http = ProviderHttp(
            base_url=address,
            api_key=api_key,
            key_name=key_name,
            key_header=("Authorization", "Bearer "),
            timeout=timeout,
            explain=_explain,
            public_only=service.base_url is None,
            retry_delays=retry_delays,
            transport=transport,
        )

    @property
    def address(self) -> str:
        return self._http.base_url

    async def complete(
        self,
        *,
        model: str,
        system: str,
        messages: list[Message],
        tools: list[ToolSpec],
        max_output_tokens: int | None,
    ) -> LLMResponse:
        question: dict[str, Any] = {"model": model, "messages": to_messages(system, messages)}
        if max_output_tokens:
            question["max_tokens"] = max_output_tokens
        if tools:
            question["tools"] = [
                {
                    "type": "function",
                    "function": {
                        "name": tool["name"],
                        "description": tool["description"],
                        "parameters": tool["input_schema"],
                    },
                }
                for tool in tools
            ]
        data = await self._http.post("/chat/completions", question, model)
        return self._parse(data, question, model)

    async def list_models(self) -> list[ModelInfo]:
        """The models this key can use. Generates nothing, so it costs no tokens."""
        if self._service.key_check:
            await self._http.get(self._service.key_check)
        data = await self._http.get("/models", self._service.models_filter)
        entries = data.get("data")
        if not isinstance(entries, list):
            raise LLMError(UNREADABLE)
        found: dict[str, ModelInfo] = {}
        for entry in entries:
            model = entry.get("id") if isinstance(entry, dict) else None
            if not isinstance(model, str) or not model or model in found or not _usable(entry):
                continue
            found[model] = ModelInfo(id=model, name=str(entry.get("name") or model))
        return list(found.values())

    def _parse(self, data: dict[str, Any], question: dict[str, Any], model: str) -> LLMResponse:
        if data.get("error"):
            code = data["error"].get("code") if isinstance(data["error"], dict) else None
            raise error_for_status(code if isinstance(code, int) else 500, model)
        choices = data.get("choices")
        choice = choices[0] if isinstance(choices, list) and choices else None
        message = choice.get("message") if isinstance(choice, dict) else None
        if not isinstance(choice, dict) or not isinstance(message, dict):
            raise LLMError(UNREADABLE)
        raw_calls = message.get("tool_calls") or []
        if not isinstance(raw_calls, list):
            raise LLMError(UNREADABLE)
        read = [_read_call(raw) for raw in raw_calls]
        calls = [seen for seen, _ in read]
        text = _text(message.get("content"))

        state: dict[str, Any] = {"content": message.get("content") or ""}
        if read:
            state["tool_calls"] = [wire for _, wire in read]
        for group in self._service.returns:
            present = next((name for name in group if message.get(name)), None)
            if present:
                state[present] = message[present]

        finish = _finish(choice.get("finish_reason"), calls)
        if message.get("refusal") and not calls:
            finish = FinishReason.REFUSED
        usage = data.get("usage")
        return LLMResponse(
            text=text,
            tool_calls=calls,
            finish=finish,
            input_tokens=_tokens(usage, "prompt_tokens", question),
            output_tokens=_tokens(usage, "completion_tokens", message),
            provider_state=state,
        )


def _usable(entry: dict[str, Any]) -> bool:
    """Whether an agent could use this model, as far as the list says."""
    if entry.get("active") is False:  # Groq
        return False
    can = entry.get("capabilities")  # Mistral
    if not isinstance(can, dict):
        return True
    return can.get("completion_chat") is not False and can.get("function_calling") is not False
