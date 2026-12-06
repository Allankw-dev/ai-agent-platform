"""What happens when a schedule falls due (Phase 6C).

These drive the real scheduler against the real database as the restricted application role, with
the clock passed in so every moment is exact. What matters most: one run per moment however often
or however many times the scheduler runs, nothing silently lost, and a schedule that goes wrong
never stops the others.
"""

import asyncio
import uuid
from datetime import UTC, datetime, timedelta
from typing import Any

import pytest
from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core import cron
from app.engine import scheduler
from app.engine.scheduler import GRACE, FireStats, fire_due_schedules
from app.services import runs as run_service
from tests.integration.engine_helpers import ADMIN, DEV, OWNER, STRANGER, Queue, Workspace
from tests.integration.test_deployments import deploy, new_version
from tests.integration.test_schedules import make, make_deployment

Maker = async_sessionmaker[AsyncSession]

# A Monday, 09:00 UTC.
D = datetime(2026, 12, 7, 9, 0, tzinfo=UTC)
DAY = timedelta(days=1)


@pytest.fixture(autouse=True)
def _ai_configured(gemini_key: None, queue: Queue) -> None:
    """A (fake) model key and a recorder instead of Celery for every test here."""


def set_next(ws: Workspace, schedule_id: str, when: datetime) -> None:
    with ws.api.owner.begin() as conn:
        conn.execute(
            text("UPDATE schedules SET next_fire_at = :t WHERE id = :s"),
            {"t": when, "s": schedule_id},
        )


def rows(ws: Workspace, sql: str, **params: object) -> list[Any]:
    with ws.api.owner.connect() as conn:
        return list(conn.execute(text(sql), params).all())


def fires(ws: Workspace, schedule_id: str) -> list[tuple[datetime, str, str | None]]:
    return [
        (r[0], r[1], r[2])
        for r in rows(
            ws,
            "SELECT scheduled_for, outcome, reason FROM schedule_fires WHERE schedule_id = :s "
            "ORDER BY scheduled_for",
            s=schedule_id,
        )
    ]


def scheduled_runs(ws: Workspace) -> list[Any]:
    return rows(
        ws,
        "SELECT id, trigger, created_by_id, trigger_ref, deployment_id, agent_version_id, "
        "idempotency_key, input->>'message' FROM agent_runs WHERE trigger = 'schedule' "
        "ORDER BY created_at",
    )


def state(ws: Workspace, schedule_id: str) -> Any:
    return rows(
        ws,
        "SELECT next_fire_at, last_fire_at, missed_total FROM schedules WHERE id = :s",
        s=schedule_id,
    )[0]


async def tick(maker: Maker, queue: Queue, now: datetime) -> FireStats:
    return await fire_due_schedules(maker, queue.dispatch, now=now)


FAR = D + 400 * DAY


async def daily(ws: Workspace, deployment: dict[str, Any], **kw: Any) -> dict[str, Any]:
    """A daily 09:00 UTC schedule, parked far in the future so that only what a test sets runs.

    A new schedule's first moment depends on the real clock; tests must not.
    """
    schedule = await make(ws, deployment["id"], cron="0 9 * * *", timezone="UTC", **kw)
    if schedule["enabled"]:
        set_next(ws, schedule["id"], FAR)
    return schedule


# ---------- the ordinary case ----------


async def test_a_due_schedule_starts_one_run_and_moves_on(
    workspace: Workspace, runtime_maker: Maker, queue: Queue
) -> None:
    deployment = await make_deployment(workspace)
    schedule = await daily(workspace, deployment, message="Summarize yesterday.")
    set_next(workspace, schedule["id"], D)

    stats = await tick(runtime_maker, queue, D + timedelta(seconds=5))

    assert (stats.examined, stats.started, stats.missed, stats.skipped, stats.failed) == (
        1,
        1,
        0,
        0,
        0,
    )
    (run,) = scheduled_runs(workspace)
    assert run[2] is None  # no person started it
    assert str(run[3]) == schedule["id"] and str(run[4]) == deployment["id"]
    assert str(run[5]) == deployment["version_id"]
    assert run[6] == f"schedule:{schedule['id']}:{D.isoformat()}"
    assert run[7] == "Summarize yesterday."
    assert queue.calls == [(run[0], uuid.UUID(workspace.org_id))]
    assert fires(workspace, schedule["id"]) == [(D, "started", None)]
    next_fire, last_fire, missed_total = state(workspace, schedule["id"])
    assert (next_fire, last_fire, missed_total) == (D + DAY, D, 0)

    read = (await workspace.api.get(OWNER, f"{workspace.base}/schedules/{schedule['id']}")).json()
    assert read["last_fire"]["outcome"] == "started" and read["last_fire_at"].startswith(
        "2026-12-07"
    )
    history = (
        await workspace.api.get(OWNER, f"{workspace.base}/schedules/{schedule['id']}/fires")
    ).json()
    assert [f["outcome"] for f in history["items"]] == ["started"]
    assert history["items"][0]["run_id"] == str(run[0])
    actor = rows(
        workspace,
        "SELECT actor_user_id, details->>'schedule_id', details->>'trigger' FROM audit_logs "
        "WHERE action = 'run.created' AND resource_id = :r",
        r=str(run[0]),
    )[0]
    assert actor[0] is None and actor[1] == schedule["id"] and actor[2] == "schedule"


async def test_the_run_uses_whatever_version_the_deployment_runs_when_the_moment_comes(
    workspace: Workspace, runtime_maker: Maker, queue: Queue
) -> None:
    agent_id = await workspace.create_agent()
    deployment = await deploy(workspace, agent_id, slug="moving")
    schedule = await daily(workspace, deployment)
    v2 = await new_version(workspace, agent_id, "Version two.")
    published = await workspace.api.post(
        DEV,
        f"{workspace.base}/deployments/{deployment['id']}/releases",
        json={"version_id": v2["id"]},
    )
    assert published.status_code == 201
    set_next(workspace, schedule["id"], D)

    await tick(runtime_maker, queue, D + timedelta(seconds=1))
    assert str(scheduled_runs(workspace)[0][5]) == v2["id"]


async def test_nothing_happens_before_the_moment_or_while_switched_off(
    workspace: Workspace, runtime_maker: Maker, queue: Queue
) -> None:
    deployment = await make_deployment(workspace)
    waiting = await daily(workspace, deployment)
    off = await daily(workspace, deployment, name="Off", enabled=False)
    set_next(workspace, waiting["id"], D)

    early = await tick(runtime_maker, queue, D - timedelta(seconds=1))
    assert early.examined == 0 and scheduled_runs(workspace) == [] and queue.calls == []
    assert off["next_fire_at"] is None and fires(workspace, off["id"]) == []


# ---------- exactly one run per moment ----------


async def test_running_the_scheduler_again_changes_nothing(
    workspace: Workspace, runtime_maker: Maker, queue: Queue
) -> None:
    deployment = await make_deployment(workspace)
    schedule = await daily(workspace, deployment)
    set_next(workspace, schedule["id"], D)
    now = D + timedelta(seconds=5)

    first = await tick(runtime_maker, queue, now)
    second = await tick(runtime_maker, queue, now)
    third = await tick(runtime_maker, queue, now + timedelta(hours=1))

    assert first.started == 1 and second.examined == 0 and third.examined == 0
    assert len(scheduled_runs(workspace)) == 1 and len(queue.calls) == 1
    assert len(fires(workspace, schedule["id"])) == 1


async def test_a_crash_between_starting_the_run_and_recording_it_does_not_start_another(
    workspace: Workspace, runtime_maker: Maker, queue: Queue
) -> None:
    deployment = await make_deployment(workspace)
    schedule = await daily(workspace, deployment)
    set_next(workspace, schedule["id"], D)
    now = D + timedelta(seconds=5)
    await tick(runtime_maker, queue, now)

    # As if the process had died right after the run was created: no record, schedule still due.
    with workspace.api.owner.begin() as conn:
        conn.execute(
            text("DELETE FROM schedule_fires WHERE schedule_id = :s"), {"s": schedule["id"]}
        )
    set_next(workspace, schedule["id"], D)

    again = await tick(runtime_maker, queue, now)

    assert again.examined == 1
    assert len(scheduled_runs(workspace)) == 1  # the same moment asked for the same run
    assert len(queue.calls) == 1  # and it was not handed to a worker twice
    assert fires(workspace, schedule["id"]) == [(D, "started", None)]
    assert state(workspace, schedule["id"])[0] == D + DAY


async def test_schedulers_running_at_the_same_time_start_each_run_once(
    workspace: Workspace, runtime_maker: Maker, queue: Queue
) -> None:
    deployment = await make_deployment(workspace)
    ids = []
    for n in range(4):
        schedule = await daily(workspace, deployment, name=f"Job {n}")
        set_next(workspace, schedule["id"], D)
        ids.append(schedule["id"])
    now = D + timedelta(seconds=5)

    results = await asyncio.gather(*(tick(runtime_maker, queue, now) for _ in range(3)))

    assert sum(r.started for r in results) == 4
    assert len(scheduled_runs(workspace)) == 4 and len(queue.calls) == 4
    for schedule_id in ids:
        assert fires(workspace, schedule_id) == [(D, "started", None)]
        assert state(workspace, schedule_id)[0] == D + DAY


# ---------- late, and missed ----------


async def test_a_moment_is_on_time_until_the_grace_period_has_passed(
    workspace: Workspace, runtime_maker: Maker, queue: Queue
) -> None:
    deployment = await make_deployment(workspace)
    just_in_time = await daily(workspace, deployment, name="In time")
    too_late = await daily(workspace, deployment, name="Too late")
    set_next(workspace, just_in_time["id"], D)
    await tick(runtime_maker, queue, D + GRACE)
    assert fires(workspace, just_in_time["id"]) == [(D, "started", None)]

    set_next(workspace, too_late["id"], D)
    stats = await tick(runtime_maker, queue, D + GRACE + timedelta(seconds=1))

    assert stats.missed == 1 and stats.started == 0
    assert fires(workspace, too_late["id"]) == [(D, "missed", "scheduler_unavailable")]
    assert state(workspace, too_late["id"]) == (D + DAY, D, 1)
    assert len(scheduled_runs(workspace)) == 1  # only the in-time one ran


async def test_after_downtime_missed_moments_are_recorded_and_not_run(
    workspace: Workspace, runtime_maker: Maker, queue: Queue
) -> None:
    deployment = await make_deployment(workspace)
    schedule = await daily(workspace, deployment)
    set_next(workspace, schedule["id"], D)

    # Down for three days; back at 09:00:10 on the fourth day.
    stats = await tick(runtime_maker, queue, D + 3 * DAY + timedelta(seconds=10))

    assert (stats.missed, stats.started) == (3, 1)
    assert fires(workspace, schedule["id"]) == [
        (D, "missed", "scheduler_unavailable"),
        (D + DAY, "missed", "scheduler_unavailable"),
        (D + 2 * DAY, "missed", "scheduler_unavailable"),
        (D + 3 * DAY, "started", None),  # the moment that is on time still runs
    ]
    assert len(scheduled_runs(workspace)) == 1 and len(queue.calls) == 1  # no burst
    assert state(workspace, schedule["id"]) == (D + 4 * DAY, D + 3 * DAY, 3)


async def test_after_downtime_with_nothing_on_time_the_default_runs_nothing(
    workspace: Workspace, runtime_maker: Maker, queue: Queue
) -> None:
    deployment = await make_deployment(workspace)
    schedule = await daily(workspace, deployment)
    set_next(workspace, schedule["id"], D)

    stats = await tick(runtime_maker, queue, D + 2 * DAY + timedelta(hours=12))

    assert (stats.missed, stats.started) == (3, 0)
    assert {outcome for _, outcome, _ in fires(workspace, schedule["id"])} == {"missed"}
    assert scheduled_runs(workspace) == []
    assert state(workspace, schedule["id"]) == (D + 3 * DAY, D + 2 * DAY, 3)


async def test_run_once_catches_up_with_a_single_run_for_the_latest_missed_moment(
    workspace: Workspace, runtime_maker: Maker, queue: Queue
) -> None:
    deployment = await make_deployment(workspace)
    schedule = await daily(workspace, deployment, catch_up="run_once")
    set_next(workspace, schedule["id"], D)

    stats = await tick(runtime_maker, queue, D + 2 * DAY + timedelta(hours=12))

    assert (stats.missed, stats.started) == (2, 1)
    assert fires(workspace, schedule["id"]) == [
        (D, "missed", "scheduler_unavailable"),
        (D + DAY, "missed", "scheduler_unavailable"),
        (D + 2 * DAY, "started", None),
    ]
    (run,) = scheduled_runs(workspace)
    assert run[6] == f"schedule:{schedule['id']}:{(D + 2 * DAY).isoformat()}"
    assert state(workspace, schedule["id"]) == (D + 3 * DAY, D + 2 * DAY, 2)


async def test_a_long_outage_records_only_the_latest_misses_one_by_one_but_counts_all(
    workspace: Workspace, runtime_maker: Maker, queue: Queue
) -> None:
    deployment = await make_deployment(workspace)
    schedule = await make(workspace, deployment["id"], cron="*/5 * * * *", timezone="UTC")
    set_next(workspace, schedule["id"], D)
    now = D + 2 * DAY + timedelta(seconds=3)
    expected_missed = len(
        cron.between("*/5 * * * *", "UTC", D - timedelta(seconds=1), now - GRACE, 1000)[0]
    )

    stats = await tick(runtime_maker, queue, now)

    assert expected_missed == 576 and stats.started == 1
    listed = fires(workspace, schedule["id"])
    assert len([f for f in listed if f[1] == "missed"]) == scheduler.MAX_RECORDED_MISSED
    assert listed[-1] == (D + 2 * DAY, "started", None)
    # The ones listed are the most recent; the count covers them all.
    missed_listed = [f[0] for f in listed if f[1] == "missed"]
    assert missed_listed[-1] == D + 2 * DAY - timedelta(minutes=5)
    assert state(workspace, schedule["id"])[2] == 576


# ---------- when a run cannot start ----------


async def test_every_reason_a_run_cannot_start_is_recorded_and_not_retried(
    workspace: Workspace, runtime_maker: Maker, queue: Queue
) -> None:
    agent_id = await workspace.create_agent()
    deployment = await deploy(workspace, agent_id, slug="busy")
    schedule = await daily(workspace, deployment)
    base = f"{workspace.base}"

    async def due(moment: datetime) -> FireStats:
        set_next(workspace, schedule["id"], moment)
        return await tick(runtime_maker, queue, moment + timedelta(seconds=5))

    # 1. The organization's emergency stop.
    await workspace.api.post(ADMIN, f"{base}/run-controls/stop")
    assert (await due(D)).skipped == 1
    await workspace.api.post(ADMIN, f"{base}/run-controls/resume")
    # 2. A paused deployment.
    await workspace.api.post(DEV, f"{base}/deployments/{deployment['id']}/pause")
    assert (await due(D + DAY)).skipped == 1
    await workspace.api.post(DEV, f"{base}/deployments/{deployment['id']}/resume")
    # 3. A disabled agent.
    await workspace.api.patch(OWNER, f"{base}/agents/{agent_id}", json={"status": "disabled"})
    assert (await due(D + 2 * DAY)).skipped == 1
    await workspace.api.patch(OWNER, f"{base}/agents/{agent_id}", json={"status": "active"})
    # 4. The organization's concurrency limit.
    limits = await workspace.api.put(
        OWNER, f"{base}/limits", json={"max_concurrent_runs": 1, "daily_token_quota": 2_000_000_000}
    )
    assert limits.status_code == 200, limits.text
    assert (await workspace.start_run(agent_id)).status_code == 201  # takes the only place
    assert (await due(D + 3 * DAY)).skipped == 1
    await workspace.api.delete(OWNER, f"{base}/limits")
    # 5. And once nothing is in the way it runs.
    assert (await due(D + 4 * DAY)).started == 1

    history = fires(workspace, schedule["id"])
    assert history == [
        (D, "skipped", "org_runs_stopped"),
        (D + DAY, "skipped", "deployment_paused"),
        (D + 2 * DAY, "skipped", "agent_not_runnable"),
        (D + 3 * DAY, "skipped", "concurrency_limit_reached"),
        (D + 4 * DAY, "started", None),
    ]
    messages = [
        r[0]
        for r in rows(workspace, "SELECT message FROM schedule_fires WHERE outcome = 'skipped'")
    ]
    assert all(messages)  # each says why in words
    # Each moment was dealt with once and the schedule moved on every time.
    assert (
        len(scheduled_runs(workspace)) == 1 and state(workspace, schedule["id"])[0] == D + 5 * DAY
    )


async def test_an_unexpected_failure_is_recorded_without_its_details_and_does_not_stop_others(
    workspace: Workspace, runtime_maker: Maker, queue: Queue, monkeypatch: pytest.MonkeyPatch
) -> None:
    deployment = await make_deployment(workspace)
    breaks = await daily(workspace, deployment, name="Breaks", message="please fail")
    fine = await daily(workspace, deployment, name="Fine", message="all good")
    for schedule in (breaks, fine):
        set_next(workspace, schedule["id"], D)
    real = run_service.create_run

    async def flaky(
        session: AsyncSession, ctx: Any, agent_id: Any, body: Any, *args: Any, **kw: Any
    ) -> Any:
        if body.message == "please fail":
            raise RuntimeError("database password is hunter2")
        return await real(session, ctx, agent_id, body, *args, **kw)

    monkeypatch.setattr(run_service, "create_run", flaky)

    stats = await tick(runtime_maker, queue, D + timedelta(seconds=5))

    assert (stats.failed, stats.started) == (1, 1)
    assert fires(workspace, breaks["id"]) == [(D, "failed", "internal_error")]
    assert fires(workspace, fine["id"]) == [(D, "started", None)]
    stored = rows(workspace, "SELECT message FROM schedule_fires WHERE outcome = 'failed'")[0][0]
    assert stored == "Something went wrong starting the run." and "hunter2" not in stored
    assert state(workspace, breaks["id"])[0] == D + DAY  # not retried every few seconds


# ---------- many organizations ----------


async def test_due_schedules_are_found_across_organizations_and_run_in_their_own(
    workspace: Workspace, runtime_maker: Maker, queue: Queue
) -> None:
    mine = await daily(workspace, await make_deployment(workspace))
    other = Workspace(workspace.api, workspace.other_org_id, workspace.org_id)
    their_agent = await other.create_agent(who=STRANGER)
    their_deployment = await deploy(other, their_agent, slug="theirs", who=STRANGER)
    theirs = await make(
        other, their_deployment["id"], who=STRANGER, cron="0 9 * * *", timezone="UTC"
    )
    for ws, schedule in ((workspace, mine), (other, theirs)):
        set_next(ws, schedule["id"], D)

    stats = await tick(runtime_maker, queue, D + timedelta(seconds=5))

    assert stats.started == 2
    for ws in (workspace, other):
        (run,) = rows(
            ws,
            "SELECT org_id FROM agent_runs WHERE trigger = 'schedule' AND org_id = :o",
            o=ws.org_id,
        )
        assert str(run[0]) == ws.org_id
    assert {org for _, org in queue.calls} == {uuid.UUID(workspace.org_id), uuid.UUID(other.org_id)}


async def test_a_schedule_deleted_or_switched_off_after_it_became_due_is_left_alone(
    workspace: Workspace, runtime_maker: Maker, queue: Queue
) -> None:
    deployment = await make_deployment(workspace)
    deleted = await daily(workspace, deployment, name="Deleted")
    off = await daily(workspace, deployment, name="Off")
    for schedule in (deleted, off):
        set_next(workspace, schedule["id"], D)
    await workspace.api.delete(DEV, f"{workspace.base}/schedules/{deleted['id']}")
    await workspace.api.post(DEV, f"{workspace.base}/schedules/{off['id']}/disable")

    stats = await tick(runtime_maker, queue, D + timedelta(seconds=5))

    assert stats.examined == 0 and scheduled_runs(workspace) == []


# ---------- time zones ----------


async def test_a_schedule_follows_new_york_across_the_spring_clock_change(
    workspace: Workspace, runtime_maker: Maker, queue: Queue
) -> None:
    deployment = await make_deployment(workspace)
    schedule = await make(
        workspace, deployment["id"], cron="30 2 * * *", timezone="America/New_York"
    )
    eve = datetime(2026, 3, 7, 7, 30, tzinfo=UTC)  # 02:30 EST
    set_next(workspace, schedule["id"], eve)

    await tick(runtime_maker, queue, eve + timedelta(seconds=5))
    # 02:30 does not exist on the 8th: the next moment is 03:00 EDT, which is 07:00 UTC.
    assert state(workspace, schedule["id"])[0] == datetime(2026, 3, 8, 7, 0, tzinfo=UTC)

    await tick(runtime_maker, queue, datetime(2026, 3, 8, 7, 0, 5, tzinfo=UTC))
    assert state(workspace, schedule["id"])[0] == datetime(
        2026, 3, 9, 6, 30, tzinfo=UTC
    )  # 02:30 EDT
    assert [o for _, o, _ in fires(workspace, schedule["id"])] == ["started", "started"]
    assert len(scheduled_runs(workspace)) == 2
