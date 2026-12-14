"""The shared Chat Completions client against a mocked transport. No network and no real key."""

import json
from collections.abc import Callable
from typing import Any

import httpx
import pytest

from app.engine.chat_completions import (
    CUSTOM,
    DEEPSEEK,
    GROQ,
    MISTRAL,
    OPENROUTER,
    SERVICES,
    ChatCompletionsClient,
    Service,
)
from app.engine.llm import FinishReason, LLMError, LLMResponse, assistant_message, tool_message
from app.engine.provider_http import error_for_status
from app.models.enums import RunErrorCode

SECRET = "sk-super-secret-key"  # noqa: S105 (a fake value used to prove it never leaks)
TOOLS = [
    {
        "name": "utility_calculate",
        "description": "Evaluate arithmetic.",
        "input_schema": {
            "type": "object",
            "properties": {"expression": {"type": "string"}},
            "required": ["expression"],
            "additionalProperties": False,
        },
    }
]
Handler = Callable[[httpx.Request], httpx.Response]


def client(
    handler: Handler,
    service: Service = GROQ,
    *,
    base_url: str | None = None,
    delays: tuple[float, ...] = (),
    key: str = SECRET,
) -> ChatCompletionsClient:
    return ChatCompletionsClient(
        service,
        api_key=key,
        key_name="the key saved for “Ours”",
        base_url=base_url,
        timeout=5,
        retry_delays=delays,
        transport=httpx.MockTransport(handler),
    )


def call(call_id: str = "abc123def", arguments: str = '{"expression": "1+1"}') -> dict[str, Any]:
    function = {"name": "utility_calculate", "arguments": arguments}
    return {"id": call_id, "type": "function", "function": function}


def answer(finish: str | None = "stop", **message: Any) -> dict[str, Any]:
    return {
        "choices": [
            {"finish_reason": finish, "message": {"role": "assistant", "content": "", **message}}
        ],
        "usage": {"prompt_tokens": 11, "completion_tokens": 7},
    }


def says(body: Any, status: int = 200) -> Handler:
    return lambda request: httpx.Response(status, json=body)


async def complete(
    llm: ChatCompletionsClient,
    messages: list[dict[str, Any]] | None = None,
    tools: list[dict[str, Any]] | None = None,
) -> LLMResponse:
    return await llm.complete(
        model="some/model",
        system="Be brief.",
        messages=messages or [{"role": "user", "text": "hi"}],
        tools=TOOLS if tools is None else tools,
        max_output_tokens=256,
    )


async def failure(handler: Handler, service: Service = GROQ) -> str:
    with pytest.raises(LLMError) as caught:
        await complete(client(handler, service))
    assert SECRET not in str(caught.value)
    return str(caught.value)


# ---------- the request ----------


async def test_request_shape() -> None:
    seen: list[httpx.Request] = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return httpx.Response(200, json=answer(content="hello"))

    await complete(client(handler))
    (request,) = seen
    assert str(request.url) == "https://api.groq.com/openai/v1/chat/completions"
    assert request.headers["authorization"] == f"Bearer {SECRET}"
    body = json.loads(request.content)
    assert body == {
        "model": "some/model",
        "messages": [
            {"role": "system", "content": "Be brief."},
            {"role": "user", "content": "hi"},
        ],
        "max_tokens": 256,
        "tools": [
            {
                "type": "function",
                "function": {
                    "name": "utility_calculate",
                    "description": "Evaluate arithmetic.",
                    "parameters": TOOLS[0]["input_schema"],
                },
            }
        ],
    }


async def test_an_agent_without_tools_sends_none() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert "tools" not in json.loads(request.content)
        return httpx.Response(200, json=answer(content="ok"))

    assert (await complete(client(handler), tools=[])).text == "ok"


@pytest.mark.parametrize(
    ("service", "url"),
    [
        (OPENROUTER, "https://openrouter.ai/api/v1/chat/completions"),
        (GROQ, "https://api.groq.com/openai/v1/chat/completions"),
        (MISTRAL, "https://api.mistral.ai/v1/chat/completions"),
        (DEEPSEEK, "https://api.deepseek.com/chat/completions"),
    ],
)
async def test_each_service_has_its_own_address(service: Service, url: str) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert str(request.url) == url
        return httpx.Response(200, json=answer(content="ok"))

    await complete(client(handler, service))


async def test_a_custom_service_is_called_at_its_own_address() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert str(request.url) == "https://ai.example.com/v1/chat/completions"
        return httpx.Response(200, json=answer(content="ok"))

    await complete(client(handler, CUSTOM, base_url="https://ai.example.com/v1/"))


async def test_a_redirect_is_not_followed_so_the_key_goes_nowhere_else() -> None:
    hosts: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        hosts.append(request.url.host)
        return httpx.Response(307, headers={"location": "https://evil.example/take"})

    assert "HTTP 307" in await failure(handler)
    assert hosts == ["api.groq.com"]


@pytest.mark.parametrize("key", ["sk-kéy", "sk two", "sk\nX: y"])
async def test_a_key_that_cannot_be_sent_is_refused_without_showing_it(key: str) -> None:
    llm = client(says(answer(content="ok")), key=key)
    with pytest.raises(LLMError, match="no key has") as caught:
        await complete(llm)
    assert key not in str(caught.value)


# ---------- the reply ----------


async def test_a_plain_answer() -> None:
    response = await complete(client(says(answer(content="hello"))))
    assert (response.text, response.finish) == ("hello", FinishReason.STOP)
    assert (response.input_tokens, response.output_tokens) == (11, 7)
    assert response.tool_calls == []


@pytest.mark.parametrize("finish", ["tool_calls", "stop", None])  # some services say "stop"
async def test_tool_calls(finish: str | None) -> None:
    body = answer(finish, content=None, tool_calls=[call("a1"), call("b2", '{"expression": "2"}')])
    response = await complete(client(says(body)))
    assert response.finish is FinishReason.TOOL_CALLS
    assert [(c.id, c.name, c.args) for c in response.tool_calls] == [
        ("a1", "utility_calculate", {"expression": "1+1"}),
        ("b2", "utility_calculate", {"expression": "2"}),
    ]


async def test_content_in_pieces_leaves_the_thinking_out() -> None:
    pieces = [
        {"type": "thinking", "thinking": [{"type": "text", "text": "hmm"}]},
        {"type": "text", "text": "The answer "},
        {"type": "text", "text": "is 2."},
    ]
    response = await complete(client(says(answer(content=pieces)), MISTRAL))
    assert response.text == "The answer is 2."


@pytest.mark.parametrize(
    ("finish", "expected"),
    [
        ("length", FinishReason.MAX_TOKENS),
        ("model_length", FinishReason.MAX_TOKENS),
        ("content_filter", FinishReason.REFUSED),
    ],
)
async def test_unfinished_replies(finish: str, expected: FinishReason) -> None:
    body = answer(finish, content="The ans", tool_calls=[call()])
    assert (await complete(client(says(body)))).finish is expected


async def test_a_refusal() -> None:
    response = await complete(client(says(answer(content=None, refusal="I cannot help."))))
    assert response.finish is FinishReason.REFUSED


@pytest.mark.parametrize("reason", ["insufficient_system_resource", "aborted", "error"])
async def test_a_reply_the_service_broke_off_is_an_error(reason: str) -> None:
    assert "stopped unexpectedly" in await failure(says(answer(reason, content="par")))


async def test_a_reason_from_the_service_is_not_repeated_if_it_is_long() -> None:
    assert len(await failure(says(answer("x" * 5000)))) < 200


async def test_broken_arguments_reach_the_engine_but_are_not_sent_back() -> None:
    """The engine tells the model what was wrong; services refuse to read broken JSON back."""
    response = await complete(client(says(answer("tool_calls", tool_calls=[call("a1", "{bad")]))))
    assert response.tool_calls[0].args == "{bad"
    assert response.provider_state["tool_calls"][0]["function"]["arguments"] == "{}"


async def test_empty_arguments_mean_none() -> None:
    response = await complete(client(says(answer("tool_calls", tool_calls=[call("a1", "")]))))
    assert response.tool_calls[0].args == {}


async def test_a_call_without_an_id_gets_one_that_is_also_sent_back() -> None:
    raw = call()
    del raw["id"]
    response = await complete(client(says(answer("tool_calls", tool_calls=[raw, {**raw}]))))
    ids = [c.id for c in response.tool_calls]
    assert len(set(ids)) == 2 and all(len(i) == 9 and i.isalnum() for i in ids)
    assert [c["id"] for c in response.provider_state["tool_calls"]] == ids


@pytest.mark.parametrize(
    "usage",
    [None, {}, {"prompt_tokens": "many", "completion_tokens": -4}, {"prompt_tokens": 9**40}],
)
async def test_tokens_are_estimated_when_the_service_does_not_count_them(usage: Any) -> None:
    """Otherwise token budgets and quotas would silently stop working."""
    body = {**answer(content="word " * 100), "usage": usage}
    response = await complete(client(says(body)))
    assert 5 < response.input_tokens < 1000
    assert 100 <= response.output_tokens < 200


@pytest.mark.parametrize(
    "body",
    [
        [],
        {},
        {"choices": []},
        {"choices": "x"},
        {"choices": [None]},
        {"choices": [{"finish_reason": "stop"}]},
        {"choices": [{"message": {"content": 5}}]},
        {"choices": [{"message": {"tool_calls": "x"}}]},
        {"choices": [{"message": {"tool_calls": [{"function": {}}]}}]},
        {"choices": [{"message": {"tool_calls": [None]}}]},
    ],
)
async def test_a_reply_of_the_wrong_shape_is_a_clear_error(body: Any) -> None:
    assert "could not be read" in await failure(says(body))


async def test_a_reply_that_is_not_json_is_a_clear_error() -> None:
    assert "could not be read" in await failure(lambda r: httpx.Response(200, text="<html>"))


async def test_an_endless_reply_is_cut_off() -> None:
    read = 0

    async def body() -> Any:
        nonlocal read
        while True:
            read += 1
            yield b" " * 1_000_000

    message = await failure(lambda r: httpx.Response(200, content=body()))
    assert "could not be read" in message and read < 50


# ---------- what is sent back ----------


async def next_request(service: Service, message: dict[str, Any]) -> list[dict[str, Any]]:
    """The messages of the request that follows this reply and one tool result for each call."""
    seen: list[dict[str, Any]] = []
    replies = [answer("tool_calls", **message), answer(content="done")]

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(json.loads(request.content))
        return httpx.Response(200, json=replies[len(seen) - 1])

    llm = client(handler, service, base_url="https://ai.example.com")
    first = await complete(llm)
    history = [{"role": "user", "text": "hi"}, assistant_message(first)]
    results = [
        {"id": c.id, "name": c.name, "content": f"result {n}", "is_error": n == 1}
        for n, c in enumerate(first.tool_calls)
    ]
    # What a paused run is resumed from has been through the database.
    await complete(llm, json.loads(json.dumps([*history, tool_message(results)])))
    messages: list[dict[str, Any]] = seen[1]["messages"]
    return messages[2:]


async def test_calls_and_results_are_sent_back_without_a_name() -> None:
    """Groq answers a message that has `name` with a 400."""
    assistant, first, second = await next_request(GROQ, {"tool_calls": [call("a1"), call("b2")]})
    assert assistant == {
        "role": "assistant",
        "content": "",
        "tool_calls": [call("a1"), call("b2")],
    }
    assert first == {"role": "tool", "tool_call_id": "a1", "content": "result 0"}
    assert second == {"role": "tool", "tool_call_id": "b2", "content": "Error: result 1"}


async def test_deepseek_gets_its_reasoning_back() -> None:
    """It answers with a 400 otherwise."""
    reply = {"tool_calls": [call()], "reasoning_content": "because"}
    assert (await next_request(DEEPSEEK, reply))[0]["reasoning_content"] == "because"


async def test_openrouter_gets_the_fuller_form_of_the_reasoning_back() -> None:
    details = [{"type": "reasoning.encrypted", "data": "xyz"}]
    reply = {"tool_calls": [call()], "reasoning": "because", "reasoning_details": details}
    assistant = (await next_request(OPENROUTER, reply))[0]
    assert assistant["reasoning_details"] == details and "reasoning" not in assistant
    assistant = (await next_request(OPENROUTER, {"tool_calls": [call()], "reasoning": "b"}))[0]
    assert assistant["reasoning"] == "b"


async def test_groq_is_not_sent_fields_it_did_not_ask_for() -> None:
    reply = {"tool_calls": [call()], "reasoning": "because", "executed_tools": []}
    assert set((await next_request(GROQ, reply))[0]) == {"role", "content", "tool_calls"}


async def test_mistral_gets_content_in_pieces_back_unchanged() -> None:
    pieces = [{"type": "thinking", "thinking": [{"type": "text", "text": "hmm"}]}]
    reply = {"tool_calls": [call()], "content": pieces}
    assert (await next_request(MISTRAL, reply))[0]["content"] == pieces


# ---------- errors ----------


@pytest.mark.parametrize(
    ("status", "expected"),
    [
        (401, "rejected the key saved for “Ours”"),
        (402, "no credit left"),
        (403, "not allowed"),
        (404, "does not know the model 'some/model'"),
        (413, "too long"),
        (429, "rate limiting"),
        (500, "temporarily unavailable"),
        (503, "overloaded"),
        (400, "HTTP 400"),
    ],
)
async def test_errors_are_ours_and_never_repeat_the_services(status: int, expected: str) -> None:
    body = {"error": {"message": f"Your api key {SECRET} PRIVATE-DETAIL"}}
    message = await failure(says(body, status))
    assert expected in message and "PRIVATE" not in message


@pytest.mark.parametrize(
    ("status", "code"),
    [(503, RunErrorCode.MODEL_OVERLOADED), (500, None), (429, None), (404, None)],
)
def test_only_an_overload_is_marked_as_one(status: int, code: RunErrorCode | None) -> None:
    assert error_for_status(status, "m").code is code


async def test_no_answer_in_time_counts_as_an_overload() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ReadTimeout("x")

    with pytest.raises(LLMError) as caught:
        await complete(client(handler))
    assert caught.value.code is RunErrorCode.MODEL_OVERLOADED


async def test_an_error_inside_a_successful_reply_is_an_error() -> None:
    """OpenRouter does this when the company behind it fails."""
    body = {"error": {"code": 429, "message": "PRIVATE"}, "choices": []}
    message = await failure(says(body), OPENROUTER)
    assert "rate limiting" in message
    assert "unavailable" in await failure(says({"error": {"message": "x"}}), OPENROUTER)


async def test_a_model_that_cannot_write_a_tool_call() -> None:
    body = {"error": {"code": "tool_use_failed", "failed_generation": "PRIVATE"}}
    message = await failure(says(body, 400))
    assert "could not write a valid tool call" in message and "PRIVATE" not in message


async def test_a_passing_failure_is_tried_again() -> None:
    statuses = [429, 503, 200]

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(statuses.pop(0), json=answer(content="ok"))

    assert (await complete(client(handler, delays=(0, 0)))).text == "ok"
    assert statuses == []


@pytest.mark.parametrize(
    ("error", "expected"),
    [
        (httpx.ConnectError("x"), "could not be reached"),
        (httpx.ReadTimeout("x"), "did not answer within 5 seconds"),
    ],
)
async def test_network_failures(error: Exception, expected: str) -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise error

    assert expected in await failure(handler)


# ---------- listing models ----------


async def models(service: Service, handler: Handler) -> list[tuple[str, str]]:
    llm = client(handler, service, base_url="https://ai.example.com")
    return [(m.id, m.name) for m in await llm.list_models()]


async def test_listing_models() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert (request.method, request.url.path) == ("GET", "/openai/v1/models")
        data = [{"id": "a"}, {"id": "a"}, {"id": "off", "active": False}, {"id": 5}, None, {}]
        return httpx.Response(200, json={"data": data})

    assert await models(GROQ, handler) == [("a", "a")]


async def test_openrouters_list_is_public_so_the_key_is_checked_first() -> None:
    asked: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        asked.append(request.url.raw_path.decode())
        if request.url.path.endswith("/key"):
            return httpx.Response(401, json={"error": {"code": 401}})
        return httpx.Response(200, json={"data": [{"id": "x/y", "name": "X: Y"}]})

    with pytest.raises(LLMError, match="rejected the key saved"):
        await models(OPENROUTER, handler)
    assert asked == ["/api/v1/key"]


async def test_openrouter_lists_only_models_that_can_use_tools() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path.endswith("/key"):
            return httpx.Response(200, json={"data": {}})
        assert request.url.params["supported_parameters"] == "tools"
        return httpx.Response(200, json={"data": [{"id": "x/y", "name": "X: Y"}]})

    assert await models(OPENROUTER, handler) == [("x/y", "X: Y")]


async def test_mistral_lists_only_chat_models_that_can_use_tools() -> None:
    def entry(model: str, **can: bool) -> dict[str, Any]:
        return {"id": model, "capabilities": {"completion_chat": True, **can}}

    data = [
        entry("good", function_calling=True),
        entry("no-tools", function_calling=False),
        entry("embed", completion_chat=False, function_calling=True),
    ]
    assert await models(MISTRAL, says({"data": data})) == [("good", "good")]


@pytest.mark.parametrize("body", [[], {}, {"data": "x"}])
async def test_a_list_of_the_wrong_shape_is_a_clear_error(body: Any) -> None:
    with pytest.raises(LLMError, match="could not be read"):
        await models(GROQ, says(body))


# ---------- custom addresses ----------


@pytest.mark.parametrize("address", ["127.0.0.1", "10.0.0.5", "169.254.169.254", "::1"])
async def test_a_custom_address_cannot_reach_the_internal_network(
    address: str, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def resolve(host: str, port: int) -> list[str]:
        return [address]

    monkeypatch.setattr("app.engine.provider_http.system_resolver", resolve)
    llm = ChatCompletionsClient(
        CUSTOM, api_key=SECRET, key_name="k", base_url="https://inside.example.com", timeout=5
    )
    with pytest.raises(LLMError, match="not on the public internet"):
        await llm.list_models()


async def test_a_custom_service_needs_an_address() -> None:
    with pytest.raises(LLMError, match="address"):
        ChatCompletionsClient(CUSTOM, api_key=SECRET, key_name="k", base_url=None, timeout=5)


def test_only_the_custom_service_takes_an_address() -> None:
    """A key saved for a named company can never be pointed at somebody else's server."""
    llm = ChatCompletionsClient(
        GROQ, api_key=SECRET, key_name="k", base_url="https://evil.example", timeout=5
    )
    assert "evil" not in llm.address
    assert {s.base_url is None for s in SERVICES.values() if s is not CUSTOM} == {False}
