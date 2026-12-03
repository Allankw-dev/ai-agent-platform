"""The organization's emergency stop (Phase 5E).

Stopping cancels every open run in the same transaction that marks the organization stopped, under
the lock that run creation also takes. These tests drive the real API, engine and database,
including a stop racing real concurrent run creation.
"""

import asyncio
import uuid
from typing import Any

import pytest

from app.engine.executor import execute_run
from tests.fakes import ScriptedLLM, call_tools, reply
from tests.integration.approval_helpers import (
    CALC,
    CLOCK,
    Maker,
    decide,
    one_sum,
    resume,
    start,
    tool_steps,
    waiting,
)
from tests.integration.engine_helpers import (
    ADMIN,
    DEV,
    MEMBER,
    OWNER,
    STRANGER,
    Queue,
    Workspace,
)
from tests.integration.test_run_events import events_of, types_of


@pytest.fixture(autouse=True)
def _ai_configured(gemini_key: None, queue: Queue) -> None:
    """A (fake) model key and a recorder instead of Celery for every test here."""


def controls(ws: Workspace) -> str:
    return f"{ws.base}/run-controls"


async def stop(ws: Workspace, who: str = ADMIN) -> Any:
    return await ws.api.post(who, f"{controls(ws)}/stop")


async def resume_runs(ws: Workspace, who: str = ADMIN) -> Any:
    return await ws.api.post(who, f"{controls(ws)}/resume")


def code_of(response: Any) -> str:
    return str(response.json()["error"]["code"])


def audit_count(ws: Workspace, action: str) -> int:
    return int(
        ws.api.scalar(
            "SELECT count(*) FROM audit_logs WHERE org_id = :org AND action = :action",
            org=ws.org_id,
            action=action,
        )
    )


def open_runs(ws: Workspace) -> int:
    return int(
        ws.api.scalar(
            "SELECT count(*) FROM agent_runs WHERE org_id = :org "
            "AND status IN ('queued', 'running', 'awaiting_approval')",
            org=ws.org_id,
        )
    )


# ---------- who may use it ----------


async def test_everyone_can_see_the_state_but_only_owners_and_admins_can_change_it(
    workspace: Workspace,
) -> None:
    for who in (OWNER, ADMIN, DEV, MEMBER):
        response = await workspace.api.get(who, controls(workspace))
        assert response.status_code == 200, who
        assert response.json() == {
            "stopped": False,
            "stopped_at": None,
            "stopped_by_id": None,
            "stopped_by_name": None,
        }

    for who in (DEV, MEMBER):
        assert (await stop(workspace, who)).status_code == 403, who
        assert (await resume_runs(workspace, who)).status_code == 403, who
    assert (await workspace.api.get(STRANGER, controls(workspace))).status_code == 404
    assert (await stop(workspace, STRANGER)).status_code == 404

    assert (await stop(workspace, OWNER)).status_code == 200
    assert (await resume_runs(workspace, OWNER)).status_code == 200
    assert (await stop(workspace, ADMIN)).status_code == 200
    state = (await workspace.api.get(MEMBER, controls(workspace))).json()
    assert state["stopped"] is True and state["stopped_at"] is not None
    assert state["stopped_by_id"] == str(workspace.api.user_id(ADMIN))
    assert state["stopped_by_name"] == ADMIN  # no display name yet, so the email shows


# ---------- stopping ----------


async def test_stopping_cancels_every_open_run_and_leaves_finished_ones_alone(
    workspace: Workspace, runtime_maker: Maker, queue: Queue
) -> None:
    done_agent = await workspace.create_agent(name="Done", tools=[])
    done = await workspace.new_run(done_agent)
    await execute_run(
        uuid.UUID(done),
        uuid.UUID(workspace.org_id),
        maker=runtime_maker,
        llm=ScriptedLLM(reply("ok")),
    )

    agent_id = await workspace.create_agent(name="Open", tools=[CALC])
    queued = [await workspace.new_run(agent_id, f"queued {i}") for i in range(2)]
    paused = await workspace.new_run(agent_id, "needs approval")
    await execute_run(
        uuid.UUID(paused), uuid.UUID(workspace.org_id), maker=runtime_maker, llm=one_sum()
    )
    # The two queued runs were also handed to the (fake) queue; nobody has executed them.
    assert (await workspace.detail(paused))["status"] == "awaiting_approval"
    approval = await waiting(workspace, paused)

    response = await stop(workspace)
    assert response.status_code == 200, response.text
    body = response.json()
    assert body["stopped"] is True and body["cancelled_runs"] == 3

    for run_id in (*queued, paused):
        run = await workspace.detail(run_id)
        assert run["status"] == "cancelled" and run["finished_at"] is not None, run_id
    assert (await workspace.detail(done))["status"] == "succeeded"

    # The person is no longer asked to decide something that can never run.
    seen = (await workspace.api.get(OWNER, f"{workspace.base}/approvals/{approval['id']}")).json()
    assert seen["status"] == "cancelled"
    (step,) = tool_steps(await workspace.detail(paused))
    assert step["status"] != "awaiting_approval"
    assert "stopped" in step["error"].lower()

    # Cancelling is the last thing that happens to each run, after its approval is settled.
    events = await events_of(workspace, paused)
    assert types_of(events)[-2:] == ["approval.decided", "run.cancelled"]
    assert events[-2]["data"]["decision"] == "cancelled"
    assert types_of(events).count("run.cancelled") == 1
    assert types_of(await events_of(workspace, queued[0])) == ["run.queued", "run.cancelled"]

    assert open_runs(workspace) == 0
    assert audit_count(workspace, "org.runs_stopped") == 1
    assert audit_count(workspace, "run.cancelled") == 3
    details = workspace.api.scalar(
        "SELECT details->>'cancelled_runs' FROM audit_logs WHERE action = 'org.runs_stopped' "
        "AND org_id = :org",
        org=workspace.org_id,
    )
    assert details == "3"


async def test_stopping_twice_changes_nothing_the_second_time(workspace: Workspace) -> None:
    agent_id = await workspace.create_agent()
    await workspace.new_run(agent_id)

    first = (await stop(workspace)).json()
    second = (await stop(workspace, OWNER)).json()

    assert first["cancelled_runs"] == 1 and second["cancelled_runs"] == 0
    assert second["stopped"] is True
    assert second["stopped_at"] == first["stopped_at"]  # the original stop stays on record
    assert second["stopped_by_id"] == first["stopped_by_id"]
    assert audit_count(workspace, "org.runs_stopped") == 1


async def test_the_stop_only_affects_its_own_organization(workspace: Workspace) -> None:
    other = Workspace(workspace.api, workspace.other_org_id, workspace.org_id)
    other_agent = await other.create_agent(who=STRANGER)
    started = await other.start_run(other_agent, who=STRANGER)
    assert started.status_code == 201, started.text
    other_run = str(started.json()["id"])

    await stop(workspace)

    assert (await other.detail(other_run, who=STRANGER))["status"] == "queued"
    assert (await other.start_run(other_agent, who=STRANGER)).status_code == 201
    state = (await workspace.api.get(STRANGER, controls(other))).json()
    assert state["stopped"] is False


# ---------- while stopped ----------


async def test_a_stopped_organization_refuses_new_runs_and_creates_nothing(
    workspace: Workspace, queue: Queue
) -> None:
    agent_id = await workspace.create_agent()
    first = await workspace.start_run(agent_id, headers={"Idempotency-Key": "same"})
    assert first.status_code == 201
    await stop(workspace)
    handed_off = len(queue.calls)
    runs_before = int(workspace.api.scalar("SELECT count(*) FROM agent_runs"))

    refused = await workspace.start_run(agent_id, "again", who=OWNER)
    assert refused.status_code == 409
    assert code_of(refused) == "org_runs_stopped"
    assert "resume" in refused.json()["error"]["message"].lower()
    assert int(workspace.api.scalar("SELECT count(*) FROM agent_runs")) == runs_before
    assert len(queue.calls) == handed_off  # nothing was handed to a worker

    # A retry of the request that did start a run still answers with that (cancelled) run.
    again = await workspace.start_run(agent_id, headers={"Idempotency-Key": "same"})
    assert again.status_code == 200
    assert again.json()["id"] == first.json()["id"] and again.json()["status"] == "cancelled"


async def test_resuming_lets_runs_start_again_but_does_not_bring_cancelled_ones_back(
    workspace: Workspace,
) -> None:
    agent_id = await workspace.create_agent()
    cancelled = await workspace.new_run(agent_id)
    await stop(workspace)

    resumed = await resume_runs(workspace, OWNER)
    assert resumed.status_code == 200
    assert resumed.json() == {
        "stopped": False,
        "stopped_at": None,
        "stopped_by_id": None,
        "stopped_by_name": None,
    }
    assert (await workspace.detail(cancelled))["status"] == "cancelled"
    assert (await workspace.start_run(agent_id)).status_code == 201

    again = await resume_runs(workspace)  # resuming a running organization is harmless
    assert again.status_code == 200
    assert audit_count(workspace, "org.runs_resumed") == 1
    assert audit_count(workspace, "org.runs_stopped") == 1


async def test_resetting_the_limits_does_not_switch_the_stop_off(workspace: Workspace) -> None:
    limits = f"{workspace.base}/limits"
    body = {"max_concurrent_runs": 3, "daily_token_quota": 100_000}
    assert (await workspace.api.put(OWNER, limits, json=body)).status_code == 200
    await stop(workspace)

    assert (await workspace.api.delete(OWNER, limits)).status_code == 204
    assert (await workspace.api.get(OWNER, controls(workspace))).json()["stopped"] is True
    agent_id = await workspace.create_agent()
    assert code_of(await workspace.start_run(agent_id)) == "org_runs_stopped"

    # Saving limits while stopped does not resume either.
    assert (await workspace.api.put(OWNER, limits, json=body)).status_code == 200
    assert (await workspace.api.get(OWNER, controls(workspace))).json()["stopped"] is True


# ---------- workers and people reaching a stopped organization ----------


async def test_a_queued_task_that_reaches_a_worker_after_the_stop_does_nothing(
    workspace: Workspace, runtime_maker: Maker
) -> None:
    agent_id = await workspace.create_agent()
    run_id = await workspace.new_run(agent_id)
    await stop(workspace)

    llm = ScriptedLLM()  # fails the test if the model is called at all
    await execute_run(uuid.UUID(run_id), uuid.UUID(workspace.org_id), maker=runtime_maker, llm=llm)

    assert llm.calls == 0
    assert (await workspace.detail(run_id))["status"] == "cancelled"
    assert types_of(await events_of(workspace, run_id)) == ["run.queued", "run.cancelled"]


async def test_approving_after_the_stop_is_refused_and_nothing_resumes(
    workspace: Workspace, runtime_maker: Maker, queue: Queue
) -> None:
    run_id = await start(workspace, runtime_maker, one_sum())
    approval = await waiting(workspace, run_id)
    await stop(workspace)

    for action in ("approve", "reject"):
        late = await decide(workspace, approval["id"], action)
        assert late.status_code == 409, action
        assert code_of(late) == "approval_cancelled"
    assert queue.resumes == []

    # Even a resume task that was already on its way finds nothing to continue.
    llm = ScriptedLLM()
    await resume(workspace, runtime_maker, llm, run_id)
    assert llm.calls == 0
    assert (await workspace.detail(run_id))["status"] == "cancelled"
    assert tool_steps(await workspace.detail(run_id))[0]["status"] != "succeeded"


async def test_an_approved_but_not_yet_resumed_run_is_stopped_too(
    workspace: Workspace, runtime_maker: Maker, queue: Queue
) -> None:
    run_id = await start(workspace, runtime_maker, one_sum())
    approval = await waiting(workspace, run_id)
    assert (await decide(workspace, approval["id"])).status_code == 200  # decided, not resumed
    assert len(queue.resumes) == 1

    assert (await stop(workspace)).json()["cancelled_runs"] == 1

    llm = ScriptedLLM()
    await resume(workspace, runtime_maker, llm, run_id)  # the queued resume task arrives
    assert llm.calls == 0
    run = await workspace.detail(run_id)
    assert run["status"] == "cancelled"
    assert all(step["status"] != "succeeded" for step in tool_steps(run))  # the action never ran


# ---------- a run that is executing ----------


async def test_a_running_run_does_not_start_the_rest_of_its_tool_calls(
    workspace: Workspace, runtime_maker: Maker
) -> None:
    agent_id = await workspace.create_agent(tools=[CLOCK])
    run_id = await workspace.new_run(agent_id)

    async def stop_then_ask_for_two_tools() -> Any:
        stopped = await stop(workspace)
        assert stopped.json()["cancelled_runs"] == 1  # the run is running right now
        return call_tools(
            ("utility_current_time", {"timezone": "UTC"}),
            ("utility_current_time", {"timezone": "Africa/Nairobi"}),
        )

    llm = ScriptedLLM(stop_then_ask_for_two_tools)
    await execute_run(uuid.UUID(run_id), uuid.UUID(workspace.org_id), maker=runtime_maker, llm=llm)

    run = await workspace.detail(run_id)
    assert run["status"] == "cancelled" and run["error"] is None
    assert tool_steps(run) == []  # neither tool call was started
    assert llm.calls == 1
    assert all(step["status"] != "running" for step in run["steps"])
    # The model call that was in flight still closes its own step after the cancellation, and
    # nothing else follows: no new step starts and the run is not finished again.
    types = types_of(await events_of(workspace, run_id))
    assert types.count("run.cancelled") == 1
    after = types[types.index("run.cancelled") + 1 :]
    assert after == ["step.finished"]


# ---------- racing run creation ----------


async def test_no_run_slips_through_a_stop_that_races_run_creation(workspace: Workspace) -> None:
    agent_id = await workspace.create_agent()
    for round_number in range(4):
        starts = [workspace.start_run(agent_id, f"round {round_number} run {i}") for i in range(10)]
        results = await asyncio.gather(*starts, stop(workspace), return_exceptions=True)

        *attempts, stopped = results
        assert not isinstance(stopped, BaseException)
        assert stopped.status_code == 200, stopped.text
        started = [r for r in attempts if not isinstance(r, BaseException)]
        assert len(started) == len(attempts), attempts  # none of the requests raised
        for response in started:
            # Created before the stop (and then cancelled by it), or refused after it. Never a 500.
            assert response.status_code in (201, 409), response.text
            if response.status_code == 409:
                assert code_of(response) == "org_runs_stopped"

        # The stop's own transaction and every creation are ordered by one lock, so once it has
        # finished there is nothing open and nothing can open.
        assert open_runs(workspace) == 0
        assert (await workspace.start_run(agent_id)).status_code == 409
        for response in started:
            if response.status_code == 201:
                run = await workspace.detail(response.json()["id"])
                assert run["status"] == "cancelled"
        assert (await resume_runs(workspace)).status_code == 200
