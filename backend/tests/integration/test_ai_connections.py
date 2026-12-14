"""Organizations use their own AI key (an integration of an AI kind).

Everything is real here (API, database, vault, worker code) except Google, which is replaced below
the HTTP client, so these tests see exactly what would have been sent and where.
"""

import json
import uuid
from collections.abc import Callable
from typing import Any

import httpx
import pytest
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.config import get_settings
from app.engine.executor import execute_run
from tests.fakes import ScriptedLLM, reply
from tests.integration.engine_helpers import (
    ADMIN,
    DEV,
    MEMBER,
    OWNER,
    STRANGER,
    Queue,
    Workspace,
    agent_config,
)

Maker = async_sessionmaker[AsyncSession]

KEY = "AIza-OUR-ORG-SECRET-key-1"
OTHER_KEY = "AIza-THEIR-ORG-SECRET-key-2"
PLATFORM_KEY = "test-key-not-real"  # what the gemini_key fixture sets
CONNECT_FIRST = "Connect an AI provider to run agents"

ANSWER = {
    "candidates": [
        {"content": {"role": "model", "parts": [{"text": "Hello"}]}, "finishReason": "STOP"}
    ],
    "usageMetadata": {"promptTokenCount": 11, "candidatesTokenCount": 7},
}
MODELS = {
    "models": [
        {
            "name": "models/gemini-a",
            "displayName": "Gemini A",
            "supportedGenerationMethods": ["generateContent"],
        }
    ]
}
WRONG_KEY = {"error": {"code": 400, "details": [{"reason": "API_KEY_INVALID"}]}}


class Google:
    """Answers instead of Google, and remembers every request."""

    def __init__(self) -> None:
        self.requests: list[httpx.Request] = []
        self.respond: Callable[[httpx.Request], httpx.Response] = self._works

    @staticmethod
    def _works(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json=MODELS if request.method == "GET" else ANSWER)

    @property
    def keys(self) -> list[str]:
        return [request.headers["x-goog-api-key"] for request in self.requests]


@pytest.fixture
def google(monkeypatch: pytest.MonkeyPatch) -> Google:
    fake = Google()

    async def handle(_self: object, request: httpx.Request) -> httpx.Response:
        assert request.url.host == "generativelanguage.googleapis.com"
        fake.requests.append(request)
        return fake.respond(request)

    monkeypatch.setattr(httpx.AsyncHTTPTransport, "handle_async_request", handle)
    return fake


@pytest.fixture(autouse=True)
def _ready(queue: Queue, vault_key: str, google: Google) -> None:
    """Celery is a recorder, secrets can be saved, and nothing can reach the real Google."""


@pytest.fixture
def no_shared_key(gemini_key: None, monkeypatch: pytest.MonkeyPatch) -> None:
    """Like production: the server has a key of its own but organizations may not use it."""
    monkeypatch.setenv("SHARE_PLATFORM_AI_KEY", "false")
    get_settings.cache_clear()


async def connect(
    ws: Workspace,
    *,
    name: str = "Our Gemini",
    key: str | None = KEY,
    who: str = ADMIN,
    org_id: str | None = None,
) -> str:
    base = f"/api/v1/organizations/{org_id or ws.org_id}/integrations"
    created = await ws.api.post(who, base, json={"provider": "gemini", "name": name})
    assert created.status_code == 201, created.text
    connection_id = str(created.json()["id"])
    if key is not None:
        saved = await ws.api.put(who, f"{base}/{connection_id}/credential", json={"secret": key})
        assert saved.status_code == 200, saved.text
    return connection_id


async def change(ws: Workspace, connection_id: str, **body: Any) -> None:
    response = await ws.api.patch(ADMIN, f"{ws.base}/integrations/{connection_id}", json=body)
    assert response.status_code == 200, response.text


async def delete(ws: Workspace, connection_id: str) -> None:
    response = await ws.api.delete(ADMIN, f"{ws.base}/integrations/{connection_id}")
    assert response.status_code == 204, response.text


async def work(ws: Workspace, maker: Maker, run_id: str) -> dict[str, Any]:
    """Do what the worker does, with the real model client."""
    await execute_run(uuid.UUID(run_id), uuid.UUID(ws.org_id), maker=maker)
    return await ws.detail(run_id)


async def _no_wait(_seconds: float) -> None:
    """Instead of the pause between attempts."""


def error(response: httpx.Response, status: int) -> tuple[str, str]:
    assert response.status_code == status, response.text
    body = response.json()["error"]
    return str(body["code"]), str(body["message"])


# ---------- connecting and testing ----------


async def test_an_ai_connection_is_an_integration_whose_key_is_never_shown(
    workspace: Workspace,
) -> None:
    connection_id = await connect(workspace)
    shown = await workspace.api.get(DEV, f"{workspace.base}/integrations/{connection_id}")
    body = shown.json()
    assert (body["provider"], body["has_credential"], body["config"]) == ("gemini", True, {})
    assert KEY not in shown.text
    refused = await workspace.api.post(
        DEV, f"{workspace.base}/integrations", json={"provider": "gemini", "name": "Mine"}
    )
    assert refused.status_code == 403


async def test_testing_a_connection_lists_models_with_its_own_key(
    workspace: Workspace, google: Google
) -> None:
    connection_id = await connect(workspace)
    response = await workspace.api.get(DEV, f"{workspace.base}/integrations/{connection_id}/models")
    assert response.status_code == 200, response.text
    assert response.json() == {
        "models": [{"id": "gemini-a", "name": "Gemini A", "recommended": False, "preview": False}]
    }
    assert google.keys == [KEY]
    assert [request.method for request in google.requests] == ["GET"]  # generates no text


async def test_the_model_list_starts_with_what_to_pick_and_leaves_out_other_kinds(
    workspace: Workspace, google: Google
) -> None:
    listed = {
        "models": [
            {"name": f"models/{model}", "supportedGenerationMethods": ["generateContent"]}
            for model in (
                "gemini-3-flash-preview",
                "gemini-3.1-flash-image",
                "gemini-3.5-flash-lite",
            )
        ]
    }
    google.respond = lambda _request: httpx.Response(200, json=listed)
    connection_id = await connect(workspace)
    response = await workspace.api.get(DEV, f"{workspace.base}/integrations/{connection_id}/models")
    found = [(m["id"], m["recommended"], m["preview"]) for m in response.json()["models"]]
    assert found == [
        ("gemini-3.5-flash-lite", True, False),
        ("gemini-3-flash-preview", False, True),
    ]


async def test_an_overloaded_model_is_a_reason_the_run_page_can_act_on(
    workspace: Workspace, google: Google, runtime_maker: Maker, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("app.engine.provider_http.asyncio.sleep", _no_wait)
    google.respond = lambda _request: httpx.Response(503, json={"error": {"message": "PRIVATE"}})
    agent_id = await workspace.create_agent(connection_id=await connect(workspace))
    run = await work(workspace, runtime_maker, await workspace.new_run(agent_id))
    assert (run["status"], run["error_code"]) == ("failed", "model_overloaded")
    assert "overloaded" in run["error"] and "PRIVATE" not in json.dumps(run)


async def test_another_failure_is_not_called_an_overload(
    workspace: Workspace, google: Google, runtime_maker: Maker
) -> None:
    google.respond = lambda _request: httpx.Response(404, json={})
    agent_id = await workspace.create_agent(connection_id=await connect(workspace))
    run = await work(workspace, runtime_maker, await workspace.new_run(agent_id))
    assert (run["status"], run["error_code"]) == ("failed", None)


async def test_only_people_who_see_integrations_can_test_one(
    workspace: Workspace, google: Google
) -> None:
    connection_id = await connect(workspace)
    path = f"/integrations/{connection_id}/models"
    assert (await workspace.api.get(MEMBER, f"{workspace.base}{path}")).status_code == 403
    other = f"/api/v1/organizations/{workspace.other_org_id}{path}"
    assert (await workspace.api.get(STRANGER, other)).status_code == 404
    assert google.requests == []


async def test_what_a_failed_test_says(workspace: Workspace, google: Google) -> None:
    def at(connection_id: str) -> str:
        return f"{workspace.base}/integrations/{connection_id}/models"

    empty = await connect(workspace, name="No key", key=None)
    code, message = error(await workspace.api.get(ADMIN, at(empty)), 422)
    assert code == "ai_connection_failed" and "no key saved" in message

    connection_id = await connect(workspace)
    google.respond = lambda request: httpx.Response(400, json=WRONG_KEY)
    response = await workspace.api.get(ADMIN, at(connection_id))
    code, message = error(response, 422)
    assert code == "ai_connection_failed"
    assert "rejected the key saved for “Our Gemini”" in message
    assert KEY not in response.text

    await change(workspace, connection_id, status="disabled")
    code, message = error(await workspace.api.get(ADMIN, at(connection_id)), 422)
    assert code == "ai_connection_failed" and "disabled" in message

    web = await workspace.api.post(
        ADMIN, f"{workspace.base}/integrations", json={"provider": "http", "name": "Weather"}
    )
    code, _ = error(await workspace.api.get(ADMIN, at(web.json()["id"])), 422)
    assert code == "not_an_ai_connection"


# ---------- choosing one for an agent ----------


async def test_the_connection_is_part_of_the_agent_version(workspace: Workspace) -> None:
    connection_id = await connect(workspace)
    agent_id = await workspace.create_agent(connection_id=connection_id)
    url = f"{workspace.base}/agents/{agent_id}"
    current = (await workspace.api.get(MEMBER, url)).json()["current_version"]
    assert current["uses_connection"] is True
    assert current["connection_id"] == connection_id
    assert current["connection_name"] == "Our Gemini"

    second = await workspace.api.post(DEV, f"{url}/versions", json={"config": agent_config()})
    assert second.status_code == 201, second.text
    assert (second.json()["uses_connection"], second.json()["connection_id"]) == (False, None)
    back = await workspace.api.post(DEV, f"{url}/rollback", json={"version": 1})
    assert back.json()["current_version"]["connection_id"] == connection_id

    copy = await workspace.api.post(DEV, f"{url}/duplicate", json={"name": "Copy"})
    assert copy.status_code == 201, copy.text
    assert copy.json()["current_version"]["connection_id"] == connection_id


async def test_an_agent_can_only_use_a_fitting_connection_of_its_own_organization(
    workspace: Workspace,
) -> None:
    async def refused(connection_id: str) -> str:
        response = await workspace.api.post(
            DEV,
            f"{workspace.base}/agents",
            json={"name": "Helper", "config": agent_config(connection_id=connection_id)},
        )
        return error(response, 422)[0]

    theirs = await connect(workspace, org_id=workspace.other_org_id, who=STRANGER)
    assert await refused(theirs) == "ai_connection_not_found"
    assert await refused(str(uuid.uuid4())) == "ai_connection_not_found"

    web = await workspace.api.post(
        ADMIN, f"{workspace.base}/integrations", json={"provider": "http", "name": "Weather"}
    )
    assert await refused(web.json()["id"]) == "ai_connection_wrong_type"

    ours = await connect(workspace)
    await change(workspace, ours, status="disabled")
    assert await refused(ours) == "ai_connection_disabled"


async def test_a_tool_cannot_use_an_ai_connection(workspace: Workspace) -> None:
    connection_id = await connect(workspace)
    tool = {"tool_key": "http.get", "config": {"integration_id": connection_id}}
    response = await workspace.api.post(
        DEV,
        f"{workspace.base}/agents",
        json={"name": "Helper", "config": agent_config(tools=[tool])},
    )
    assert error(response, 422)[0] == "integration_wrong_type"


def test_the_database_refuses_another_organizations_connection(workspace: Workspace) -> None:
    """Even a bug in the code above could not link them."""
    api = workspace.api
    org, other = workspace.org_id, workspace.other_org_id
    with api.owner.begin() as conn:
        agent = conn.execute(
            text("INSERT INTO agents (org_id, name) VALUES (:o, 'bot') RETURNING id"), {"o": org}
        ).scalar_one()
        theirs = conn.execute(
            text(
                "INSERT INTO integrations (org_id, provider, name) "
                "VALUES (:o, 'gemini', 'x') RETURNING id"
            ),
            {"o": other},
        ).scalar_one()
    insert = (
        "INSERT INTO agent_versions (org_id, agent_id, version, system_instructions, model, "
        "uses_connection, connection_id) VALUES (:o, :a, 1, 'x', 'm', :u, :c)"
    )
    with pytest.raises(IntegrityError):
        api.execute(insert, o=org, a=agent, u=True, c=theirs)
    # Nor a version that names a connection but says it does not use one.
    with pytest.raises(IntegrityError):
        api.execute(insert, o=other, a=agent, u=False, c=theirs)


# ---------- running with it ----------


async def test_a_run_uses_the_organizations_key_and_nobody_elses(
    workspace: Workspace, google: Google, gemini_key: None, runtime_maker: Maker
) -> None:
    connection_id = await connect(workspace)
    agent_id = await workspace.create_agent(connection_id=connection_id)
    run = await work(workspace, runtime_maker, await workspace.new_run(agent_id))
    assert run["status"] == "succeeded" and run["output"]["text"] == "Hello"
    assert google.keys == [KEY]


async def test_without_a_connection_the_platforms_key_is_used_where_that_is_allowed(
    workspace: Workspace, google: Google, gemini_key: None, runtime_maker: Maker
) -> None:
    agent_id = await workspace.create_agent()
    run = await work(workspace, runtime_maker, await workspace.new_run(agent_id))
    assert run["status"] == "succeeded"
    assert google.keys == [PLATFORM_KEY]


async def test_without_a_connection_a_run_is_refused_where_the_key_is_not_shared(
    workspace: Workspace, google: Google, queue: Queue, no_shared_key: None
) -> None:
    agent_id = await workspace.create_agent()  # preparing an agent is still possible
    code, message = error(await workspace.start_run(agent_id), 503)
    assert code == "ai_not_configured" and CONNECT_FIRST in message
    assert queue.calls == [] and google.requests == []


async def test_a_run_already_queued_cannot_use_a_key_that_is_no_longer_shared(
    workspace: Workspace,
    google: Google,
    gemini_key: None,
    runtime_maker: Maker,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    run_id = await workspace.new_run(await workspace.create_agent())
    monkeypatch.setenv("SHARE_PLATFORM_AI_KEY", "false")
    get_settings.cache_clear()
    run = await work(workspace, runtime_maker, run_id)
    assert run["status"] == "failed" and CONNECT_FIRST in run["error"]
    assert google.requests == []


async def _disable(ws: Workspace, connection_id: str) -> None:
    await change(ws, connection_id, status="disabled")


async def _remove_key(ws: Workspace, connection_id: str) -> None:
    response = await ws.api.delete(ADMIN, f"{ws.base}/integrations/{connection_id}/credential")
    assert response.status_code == 204


@pytest.mark.parametrize(
    ("breaks", "says"),
    [(_disable, "is disabled"), (_remove_key, "no key saved"), (delete, "was deleted")],
)
async def test_a_broken_connection_never_falls_back_to_the_platforms_key(
    workspace: Workspace,
    google: Google,
    queue: Queue,
    gemini_key: None,  # the platform's key is there and shared: it must still not be used
    runtime_maker: Maker,
    breaks: Callable[[Workspace, str], Any],
    says: str,
) -> None:
    connection_id = await connect(workspace)
    agent_id = await workspace.create_agent(connection_id=connection_id)
    queued = await workspace.new_run(agent_id)
    await breaks(workspace, connection_id)

    # A new run is refused before it is queued, with the reason.
    code, message = error(await workspace.start_run(agent_id), 409)
    assert code == "ai_connection_unusable" and says in message
    assert len(queue.calls) == 1

    # One that was already queued fails with the same reason.
    run = await work(workspace, runtime_maker, queued)
    assert run["status"] == "failed" and says in run["error"]
    assert google.requests == []


async def test_an_agent_whose_connection_was_deleted_is_not_copied_onto_another_key(
    workspace: Workspace, gemini_key: None
) -> None:
    connection_id = await connect(workspace)
    agent_id = await workspace.create_agent(connection_id=connection_id)
    await delete(workspace, connection_id)
    url = f"{workspace.base}/agents/{agent_id}"
    current = (await workspace.api.get(DEV, url)).json()["current_version"]
    assert current["uses_connection"] is True
    assert (current["connection_id"], current["connection_name"]) == (None, None)
    copy = await workspace.api.post(DEV, f"{url}/duplicate", json={"name": "Copy"})
    assert error(copy, 422)[0] == "ai_connection_not_found"


async def test_a_key_the_provider_refuses_fails_the_run_and_says_so(
    workspace: Workspace, google: Google, gemini_key: None, runtime_maker: Maker
) -> None:
    connection_id = await connect(workspace)
    agent_id = await workspace.create_agent(connection_id=connection_id)
    google.respond = lambda request: httpx.Response(400, json=WRONG_KEY)
    run = await work(workspace, runtime_maker, await workspace.new_run(agent_id))
    assert run["status"] == "failed"
    assert "rejected the key saved for “Our Gemini”" in run["error"]
    assert google.keys == [KEY]


async def test_two_organizations_use_their_own_keys(
    workspace: Workspace, google: Google, runtime_maker: Maker
) -> None:
    ours = await connect(workspace)
    theirs = await connect(workspace, key=OTHER_KEY, org_id=workspace.other_org_id, who=STRANGER)
    other = Workspace(
        api=workspace.api, org_id=workspace.other_org_id, other_org_id=workspace.org_id
    )
    our_agent = await workspace.create_agent(connection_id=ours)
    their_agent = await other.create_agent(who=STRANGER, connection_id=theirs)
    await work(workspace, runtime_maker, await workspace.new_run(our_agent))
    started = await other.start_run(their_agent, who=STRANGER)
    await execute_run(uuid.UUID(started.json()["id"]), uuid.UUID(other.org_id), maker=runtime_maker)
    assert google.keys == [KEY, OTHER_KEY]


async def test_the_key_is_nowhere_in_what_is_stored_or_shown(
    workspace: Workspace,
    google: Google,
    runtime_maker: Maker,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """Even if the provider repeats the key in an error."""
    connection_id = await connect(workspace)
    agent_id = await workspace.create_agent(connection_id=connection_id)
    first = await work(workspace, runtime_maker, await workspace.new_run(agent_id))
    google.respond = lambda request: httpx.Response(500, text=f"failed for {KEY}")
    second = await work(workspace, runtime_maker, await workspace.new_run(agent_id))
    assert first["status"] == "succeeded" and second["status"] == "failed"

    assert KEY not in json.dumps([first, second])
    with workspace.api.owner.connect() as conn:
        for table in ("agent_runs", "run_steps", "run_events", "audit_logs", "agent_versions"):
            rows = conn.execute(text(f"SELECT t::text FROM {table} t")).scalars()  # noqa: S608
            assert not [row for row in rows if KEY in row], table
    printed = capsys.readouterr()
    assert KEY not in printed.out + printed.err


# ---------- can this organization run agents at all? ----------


async def status(ws: Workspace, who: str = MEMBER) -> dict[str, Any]:
    response = await ws.api.get(who, f"{ws.base}/ai-status")
    assert response.status_code == 200, response.text
    return dict(response.json())


async def test_the_status_tells_everyone_whether_agents_can_run(
    workspace: Workspace, no_shared_key: None
) -> None:
    assert await status(workspace) == {"platform_key": False, "connected": False}
    empty = await connect(workspace, name="No key", key=None)
    assert (await status(workspace))["connected"] is False  # no key saved yet
    connection_id = await connect(workspace)
    assert (await status(workspace))["connected"] is True
    await change(workspace, connection_id, status="disabled")
    assert (await status(workspace))["connected"] is False
    await delete(workspace, empty)
    refused = await workspace.api.get(STRANGER, f"{workspace.base}/ai-status")
    assert refused.status_code == 404


async def test_the_status_says_when_the_platforms_key_may_be_used(
    workspace: Workspace, gemini_key: None
) -> None:
    assert await status(workspace) == {"platform_key": True, "connected": False}


# ---------- what it cost ----------


async def test_usage_says_how_many_tokens_have_no_known_price(
    workspace: Workspace,
    gemini_key: None,
    runtime_maker: Maker,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A total that silently leaves out unpriced models would look cheaper than it is."""
    monkeypatch.setenv(
        "MODEL_PRICES",
        '{"priced": {"input_per_mtok": "2", "output_per_mtok": "10"}, '
        '"free": {"input_per_mtok": "0", "output_per_mtok": "0"}}',
    )
    get_settings.cache_clear()
    for model in ("priced", "free", "unknown"):
        agent_id = await workspace.create_agent(name=f"Uses {model}", model=model)
        run_id = await workspace.new_run(agent_id)
        llm = ScriptedLLM(reply("ok", tokens_in=1000, tokens_out=500))
        await execute_run(
            uuid.UUID(run_id), uuid.UUID(workspace.org_id), maker=runtime_maker, llm=llm
        )
    usage = (await workspace.api.get(OWNER, f"{workspace.base}/usage?days=7")).json()
    assert usage["today"]["unpriced_tokens"] == 1500  # only the unknown model
    assert usage["today"]["cost_usd"] == pytest.approx(0.007)
    assert sum(day["unpriced_tokens"] for day in usage["days"]) == 1500
    by_agent = {row["agent_name"]: row["unpriced_tokens"] for row in usage["by_agent"]}
    assert by_agent == {"Uses priced": 0, "Uses free": 0, "Uses unknown": 1500}
