"""Organizations run agents on services that share the Chat Completions format.

Everything is real (API, database, vault, worker code) except the services, which are replaced
below the HTTP client, so these tests see exactly what would have been sent and where.
"""

import json
import uuid
from typing import Any

import httpx
import pytest
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.engine.executor import execute_run
from tests.integration.engine_helpers import ADMIN, DEV, Queue, Workspace, agent_config

Maker = async_sessionmaker[AsyncSession]
KEY = "sk-OUR-ORG-SECRET-key-1"
MODEL = "company/some-model:free"


class Services:
    """Answers instead of every service: first a tool call, then the answer."""

    def __init__(self) -> None:
        self.requests: list[httpx.Request] = []
        self.models: list[dict[str, Any]] = [{"id": MODEL, "name": "Some Model"}]

    def respond(self, request: httpx.Request) -> httpx.Response:
        if request.method == "GET":
            return httpx.Response(200, json={"data": self.models})
        asked = json.loads(request.content)
        if asked["messages"][-1]["role"] == "tool":
            message: dict[str, Any] = {"role": "assistant", "content": "It is 2."}
        else:
            function = {"name": "utility_calculate", "arguments": '{"expression": "1+1"}'}
            message = {
                "role": "assistant",
                "content": None,
                "reasoning_content": "I should calculate.",
                "tool_calls": [{"id": "abc123def", "type": "function", "function": function}],
            }
        body = {
            "choices": [{"finish_reason": "stop", "message": message}],
            "usage": {"prompt_tokens": 10, "completion_tokens": 5},
        }
        return httpx.Response(200, json=body)


@pytest.fixture
def services(monkeypatch: pytest.MonkeyPatch) -> Services:
    fake = Services()

    async def handle(_self: object, request: httpx.Request) -> httpx.Response:
        fake.requests.append(request)
        return fake.respond(request)

    monkeypatch.setattr(httpx.AsyncHTTPTransport, "handle_async_request", handle)
    return fake


@pytest.fixture(autouse=True)
def _ready(queue: Queue, vault_key: str, services: Services) -> None:
    """Celery is a recorder, secrets can be saved, and nothing can reach a real service."""


async def connect(ws: Workspace, kind: str, config: dict[str, Any] | None = None) -> str:
    base = f"{ws.base}/integrations"
    body = {"provider": kind, "name": f"Our {kind}", "config": config or {}}
    created = await ws.api.post(ADMIN, base, json=body)
    assert created.status_code == 201, created.text
    connection_id = str(created.json()["id"])
    saved = await ws.api.put(ADMIN, f"{base}/{connection_id}/credential", json={"secret": KEY})
    assert saved.status_code == 200, saved.text
    return connection_id


@pytest.mark.parametrize(
    ("provider", "kind", "config", "address"),
    [
        ("openrouter", "openrouter", {}, "https://openrouter.ai/api/v1"),
        ("groq", "groq", {}, "https://api.groq.com/openai/v1"),
        ("mistral", "mistral", {}, "https://api.mistral.ai/v1"),
        ("deepseek", "deepseek", {}, "https://api.deepseek.com"),
        (
            "custom",
            "custom_ai",
            {"base_url": "https://ai.example.com/v1"},
            "https://ai.example.com/v1",
        ),
    ],
)
async def test_an_agent_runs_on_each_service_with_a_tool(
    workspace: Workspace,
    services: Services,
    runtime_maker: Maker,
    provider: str,
    kind: str,
    config: dict[str, Any],
    address: str,
) -> None:
    connection_id = await connect(workspace, kind, config)
    agent_id = await workspace.create_agent(
        provider=provider,
        model=MODEL,
        connection_id=connection_id,
        tools=[{"tool_key": "utility.calculate"}],
    )
    run_id = await workspace.new_run(agent_id)
    await execute_run(uuid.UUID(run_id), uuid.UUID(workspace.org_id), maker=runtime_maker)

    run = await workspace.detail(run_id)
    assert (run["status"], run["error"]) == ("succeeded", None)
    assert run["output"]["text"] == "It is 2."
    assert [str(r.url) for r in services.requests] == [f"{address}/chat/completions"] * 2
    assert {r.headers["authorization"] for r in services.requests} == {f"Bearer {KEY}"}
    again = json.loads(services.requests[1].content)["messages"]
    assert [m["role"] for m in again] == ["system", "user", "assistant", "tool"]
    assert again[-1]["tool_call_id"] == "abc123def" and "2" in again[-1]["content"]
    assert ("reasoning_content" in again[2]) is (provider in ("deepseek", "custom"))
    assert KEY not in json.dumps(run)


async def test_the_model_list_leaves_out_what_an_agent_cannot_be_saved_with(
    workspace: Workspace, services: Services
) -> None:
    services.models += [{"id": "bad name"}, {"id": "x" * 101}, {"id": "~also/bad"}]
    connection_id = await connect(workspace, "groq")
    response = await workspace.api.get(DEV, f"{workspace.base}/integrations/{connection_id}/models")
    assert [(m["id"], m["name"]) for m in response.json()["models"]] == [(MODEL, "Some Model")]


async def test_a_connection_only_fits_agents_of_its_own_provider(workspace: Workspace) -> None:
    connection_id = await connect(workspace, "groq")
    config = agent_config(provider="mistral", model="m", connection_id=connection_id)
    response = await workspace.api.post(
        DEV, f"{workspace.base}/agents", json={"name": "Helper", "config": config}
    )
    assert response.status_code == 422
    assert response.json()["error"]["code"] == "ai_connection_wrong_type"


async def test_without_a_connection_only_gemini_can_use_the_platforms_key(
    workspace: Workspace, services: Services, gemini_key: None
) -> None:
    agent_id = await workspace.create_agent(provider="groq", model="m")
    response = await workspace.start_run(agent_id)
    assert response.status_code == 503
    assert response.json()["error"]["code"] == "ai_not_configured"
    assert services.requests == []


async def test_the_address_cannot_change_while_a_key_is_saved(workspace: Workspace) -> None:
    """Keys are write-only. Moving the address would hand the key to another server's owner."""
    old, new = {"base_url": "https://ai.example.com"}, {"base_url": "https://evil.example.com"}
    connection_id = await connect(workspace, "custom_ai", old)
    url = f"{workspace.base}/integrations/{connection_id}"

    refused = await workspace.api.patch(ADMIN, url, json={"config": new})
    assert refused.status_code == 409
    assert refused.json()["error"]["code"] == "ai_address_locked"
    assert (await workspace.api.get(ADMIN, url)).json()["config"] == old
    # Saving the form without touching the address is fine.
    same = await workspace.api.patch(ADMIN, url, json={"name": "Renamed", "config": old})
    assert same.status_code == 200, same.text

    assert (await workspace.api.delete(ADMIN, f"{url}/credential")).status_code == 204
    moved = await workspace.api.patch(ADMIN, url, json={"config": new})
    assert moved.status_code == 200 and moved.json()["config"] == new
