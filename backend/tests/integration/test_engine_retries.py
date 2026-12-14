"""Trying a read-only tool again after a temporary failure (opt-in per tool, at most 3 attempts)."""

import asyncio
import json
import uuid
from collections.abc import Callable
from typing import Any

import pytest
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

import app.tools as registry
from app.engine import graph
from app.engine.executor import execute_run
from app.tools.base import ToolContext, ToolError, TransientToolError
from tests.fakes import ScriptedLLM, call_tools, reply
from tests.integration.engine_helpers import DEV, Queue, Workspace

Maker = async_sessionmaker[AsyncSession]
KEY = "test.flaky"


@pytest.fixture(autouse=True)
def _ai_configured(gemini_key: None, queue: Queue) -> None:
    """Every test here runs with a (fake) key and with Celery replaced by a recorder."""


@pytest.fixture
def waits(monkeypatch: pytest.MonkeyPatch) -> list[tuple[int, float | None]]:
    """Replace the real wait between attempts by a recorder, so the tests are fast."""
    asked: list[tuple[int, float | None]] = []

    def no_wait(failed: int, retry_after: float | None) -> float:
        asked.append((failed, retry_after))
        return 0.0

    monkeypatch.setattr(graph, "retry_delay", no_wait)
    return asked


class Flaky:
    """A tool handler that plays back outcomes and remembers how it was called."""

    def __init__(self, *outcomes: Any) -> None:
        self.outcomes = list(outcomes)
        self.contexts: list[ToolContext] = []
        self.before: Callable[[], Any] | None = None

    async def __call__(self, arguments: dict[str, Any], context: ToolContext) -> dict[str, Any]:
        self.contexts.append(context)
        if self.before is not None:
            await self.before()
        outcome = self.outcomes.pop(0)
        if outcome == "hang":
            await asyncio.sleep(30)
        if isinstance(outcome, Exception):
            raise outcome
        result: dict[str, Any] = outcome
        return result


@pytest.fixture
def flaky(workspace: Workspace, monkeypatch: pytest.MonkeyPatch) -> Callable[..., Flaky]:
    def install(*outcomes: Any) -> Flaky:
        workspace.api.execute(
            "INSERT INTO tools (key, name, description, input_schema, timeout_seconds) "
            "VALUES (:k, :k, 'test tool', CAST('{\"type\": \"object\"}' AS jsonb), 1)",
            k=KEY,
        )
        handler = Flaky(*outcomes)
        monkeypatch.setitem(registry._HANDLERS, KEY, handler)
        return handler

    return install


BUSY = TransientToolError("The server answered 503.")


async def run(
    ws: Workspace, maker: Maker, *, attempts: int | None = None, **config: Any
) -> tuple[dict[str, Any], ScriptedLLM]:
    """Run an agent that calls the flaky tool once, then answers. Returns the run and the model."""
    grant: dict[str, Any] = {"tool_key": KEY}
    if attempts is not None:
        grant["max_attempts"] = attempts
    llm = ScriptedLLM(call_tools(("test_flaky", {})), reply("done"))
    run_id = await ws.new_run(await ws.create_agent(tools=[grant], **config))
    await execute_run(uuid.UUID(run_id), uuid.UUID(ws.org_id), maker=maker, llm=llm)
    return await ws.detail(run_id), llm


def tool_step(detail: dict[str, Any]) -> dict[str, Any]:
    (step,) = [s for s in detail["steps"] if s["step_type"] == "tool_call"]
    return dict(step)


async def test_a_temporary_failure_is_tried_again_inside_one_step(
    workspace: Workspace, runtime_maker: Maker, flaky: Any, waits: list[Any]
) -> None:
    handler = flaky(BUSY, TransientToolError("Slow down.", retry_after=4.0), {"ok": True})
    # One tool call is all this agent may make: the retries must count as one.
    detail, llm = await run(workspace, runtime_maker, attempts=3, limits={"max_tool_calls": 1})
    assert detail["status"] == "succeeded"
    step = tool_step(detail)
    assert (step["status"], step["output"], step["error"]) == ("succeeded", {"ok": True}, None)
    assert step["attempts"] == 3
    assert waits == [(1, None), (2, 4.0)]
    assert len(handler.contexts) == 3
    # The same call each time, and the tool knows when it is its last chance.
    assert len({c.idempotency_key for c in handler.contexts}) == 1
    assert [c.may_retry for c in handler.contexts] == [True, True, False]
    # The model only ever sees how it ended.
    assert "503" not in json.dumps(llm.requests[1]["messages"])


async def test_nothing_is_tried_again_unless_the_agent_was_set_up_for_it(
    workspace: Workspace, runtime_maker: Maker, flaky: Any, waits: list[Any]
) -> None:
    handler = flaky(BUSY, {"ok": True})
    detail, _ = await run(workspace, runtime_maker)
    step = tool_step(detail)
    assert (step["status"], step["error"]) == ("failed", "The server answered 503.")
    assert step["attempts"] == 1
    assert len(handler.contexts) == 1 and handler.contexts[0].may_retry is False
    assert waits == []


async def test_it_gives_up_and_says_how_often_it_tried(
    workspace: Workspace, runtime_maker: Maker, flaky: Any, waits: list[Any]
) -> None:
    handler = flaky(BUSY, BUSY, {"ok": True})
    detail, llm = await run(workspace, runtime_maker, attempts=2)
    step = tool_step(detail)
    assert step["status"] == "failed" and step["attempts"] == 2
    assert step["error"] == "The server answered 503. Tried 2 times."
    assert len(handler.contexts) == 2
    assert "Tried 2 times" in json.dumps(llm.requests[1]["messages"])
    assert detail["status"] == "succeeded"  # the agent was told and carried on


async def test_a_tool_that_takes_too_long_is_tried_again(
    workspace: Workspace, runtime_maker: Maker, flaky: Any, waits: list[Any]
) -> None:
    flaky("hang", {"ok": True})
    detail, _ = await run(workspace, runtime_maker, attempts=2)
    step = tool_step(detail)
    assert step["status"] == "succeeded" and step["attempts"] == 2


@pytest.mark.parametrize(
    ("failure", "message"),
    [
        (ToolError("That host is not allowed."), "That host is not allowed."),
        (RuntimeError("password=hunter2"), "The tool failed unexpectedly."),
    ],
)
async def test_a_failure_that_would_only_repeat_is_not_tried_again(
    workspace: Workspace,
    runtime_maker: Maker,
    flaky: Any,
    waits: list[Any],
    failure: Exception,
    message: str,
) -> None:
    handler = flaky(failure, {"ok": True})
    detail, _ = await run(workspace, runtime_maker, attempts=3)
    step = tool_step(detail)
    assert (step["status"], step["error"], step["attempts"]) == ("failed", message, 1)
    assert len(handler.contexts) == 1


async def test_a_cancelled_run_does_not_try_again(
    workspace: Workspace, runtime_maker: Maker, flaky: Any, waits: list[Any]
) -> None:
    handler = flaky(BUSY, {"ok": True})

    async def cancel() -> None:
        workspace.api.execute(
            "UPDATE agent_runs SET status = 'cancelled' WHERE org_id = :o", o=workspace.org_id
        )

    handler.before = cancel
    detail, llm = await run(workspace, runtime_maker, attempts=3)
    assert detail["status"] == "cancelled"
    assert len(handler.contexts) == 1 and llm.calls == 1
    assert tool_step(detail)["status"] == "failed"


# ---------- setting it ----------


async def save(ws: Workspace, **grant: Any) -> Any:
    from tests.integration.engine_helpers import agent_config

    return await ws.api.post(
        DEV,
        f"{ws.base}/agents",
        json={"name": "Helper", "config": agent_config(tools=[grant])},
    )


async def test_the_setting_is_saved_shown_and_copied(workspace: Workspace) -> None:
    saved = await save(workspace, tool_key="utility.calculate", max_attempts=3)
    assert saved.status_code == 201, saved.text
    assert saved.json()["current_version"]["tools"][0]["max_attempts"] == 3
    copy = await workspace.api.post(
        DEV, f"{workspace.base}/agents/{saved.json()['id']}/duplicate", json={}
    )
    assert copy.status_code == 201, copy.text
    assert copy.json()["current_version"]["tools"][0]["max_attempts"] == 3


async def test_one_attempt_is_the_default(workspace: Workspace) -> None:
    saved = await save(workspace, tool_key="utility.calculate")
    assert saved.json()["current_version"]["tools"][0]["max_attempts"] == 1


@pytest.mark.parametrize("attempts", [0, 4, 1.5, "many"])
async def test_only_one_to_three_attempts_can_be_asked_for(
    workspace: Workspace, attempts: Any
) -> None:
    refused = await save(workspace, tool_key="utility.calculate", max_attempts=attempts)
    assert refused.status_code == 422


@pytest.mark.parametrize(
    "grant",
    [
        {"tool_key": "utility.calculate", "requires_approval": True},
        {"tool_key": "test.sensitive"},
    ],
)
async def test_a_tool_that_needs_approval_cannot_be_given_retries(
    workspace: Workspace, grant: dict[str, Any]
) -> None:
    workspace.api.execute(
        "INSERT INTO tools (key, name, description, input_schema, is_sensitive) "
        "VALUES ('test.sensitive', 't', 't', CAST('{}' AS jsonb), true)"
    )
    refused = await save(workspace, **grant, max_attempts=2)
    assert refused.status_code == 422, refused.text
    assert refused.json()["error"]["code"] == "tool_cannot_retry"


async def test_the_database_refuses_it_too(workspace: Workspace) -> None:
    """Even if the application forgot to check, an approved action could not be repeated."""
    await save(workspace, tool_key="utility.calculate", requires_approval=True)
    with pytest.raises(IntegrityError, match="retry_only_without_approval"):
        workspace.api.execute(
            "UPDATE agent_tools SET max_attempts = 2 WHERE org_id = :o", o=workspace.org_id
        )
