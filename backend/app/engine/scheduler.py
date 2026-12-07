"""What happens when a schedule falls due (Phase 6C).

`fire_due_schedules` runs every few seconds (a Celery beat task). It asks which schedules are due,
then handles each one inside its own organization's context.

**One run per moment, however many schedulers there are or when they crash.** Three things hold:

1. The run is created with an idempotency key made of the schedule and the exact moment
   (`schedule:<id>:<moment>`), so asking for the same moment twice returns the same run. This is the
   anchor: it does not depend on any lock.
2. What happened at each moment is recorded with a database uniqueness on (schedule, moment), so a
   second recording of the same moment is refused.
3. The schedule is moved on with a compare-and-set on the moment it was due, so only one of two
   racing schedulers moves it. A row lock (skipping rows others hold) keeps them from doing the
   same work at the same time, but correctness does not rest on it.

A crash between creating the run and recording it is therefore harmless: the next pass finds the
schedule still due, asks for the same moment again, gets the same run back, and records it.

**What counts as missed.** A moment is on time if it is at most `GRACE` old when picked up. Older
ones were missed (the scheduler was not running): each is recorded as `missed` and not run, unless
the schedule's catch-up policy is `run_once`, in which case the most recent one is run. Nothing
that cannot start is dropped silently: it is recorded as `skipped` with the reason (the emergency
stop, a quota, a paused deployment) or `failed`.
"""

import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

import structlog
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.api.context import ScheduleContext
from app.core import cron
from app.core.errors import ApiError
from app.db.tenancy import use_tenant
from app.models.enums import CatchUpPolicy, FireOutcome, RunTrigger
from app.repositories import schedules as schedule_repo
from app.schemas.run import RunCreate
from app.services import deployments as deployment_service
from app.services import runs as run_service

log = structlog.get_logger()

# A moment picked up later than this was missed. Kept below the shortest allowed interval between
# runs (a platform setting, at least 60 seconds) so at most one moment can be on time.
GRACE = timedelta(seconds=45)
# At most this many missed moments are looked at, and this many are recorded one by one; the
# schedule's `missed_total` counts every one that was looked at.
SCAN_LIMIT = 1000
MAX_RECORDED_MISSED = 100
BATCH = 100


@dataclass
class FireStats:
    examined: int = 0
    started: int = 0
    missed: int = 0
    skipped: int = 0
    failed: int = 0

    def as_dict(self) -> dict[str, int]:
        return {
            "examined": self.examined,
            "started": self.started,
            "missed": self.missed,
            "skipped": self.skipped,
            "failed": self.failed,
        }


async def fire_due_schedules(
    maker: async_sessionmaker[AsyncSession],
    dispatch: run_service.Dispatcher,
    *,
    now: datetime | None = None,
    limit: int = BATCH,
) -> FireStats:
    """Handle every schedule that is due. Safe to run again at once, and from several processes."""
    now = now or datetime.now(UTC)
    stats = FireStats()
    async with maker() as session:
        due = await schedule_repo.due(session, now, limit)
    for org_id, schedule_id in due:
        try:
            await _fire_one(maker, dispatch, org_id, schedule_id, now, stats)
        except Exception:
            # One schedule going wrong must not stop the others; it is picked up again next pass.
            log.exception("schedule_pass_failed", schedule_id=str(schedule_id))
    return stats


async def _fire_one(
    maker: async_sessionmaker[AsyncSession],
    dispatch: run_service.Dispatcher,
    org_id: uuid.UUID,
    schedule_id: uuid.UUID,
    now: datetime,
    stats: FireStats,
) -> None:
    async with maker() as session:
        await use_tenant(session, org_id=org_id)
        # Skip a schedule another scheduler is working on right now.
        schedule = await schedule_repo.get(
            session, org_id, schedule_id, lock=True, skip_locked=True
        )
        if (
            schedule is None
            or not schedule.enabled
            or schedule.next_fire_at is None
            or schedule.next_fire_at > now
        ):
            await session.rollback()
            return
        stats.examined += 1
        due_at = schedule.next_fire_at
        expression, zone = schedule.cron, schedule.timezone
        message, policy = schedule.message, schedule.catch_up
        deployment_id = schedule.deployment_id

        # Which moments are due: those older than the grace period were missed, those within it
        # are on time. `due_at` itself is the first of them.
        # "On time" is at most GRACE old, so the line between the two sits just before that age.
        edge = now - GRACE - timedelta(microseconds=1)
        late, _more = cron.between(
            expression, zone, due_at - timedelta(seconds=1), edge, SCAN_LIMIT
        )
        on_time, _ = cron.between(expression, zone, edge, now, 5)
        fire_at: datetime | None = on_time[-1] if on_time else None
        missed = late
        if fire_at is None and late and policy is CatchUpPolicy.RUN_ONCE:
            fire_at, missed = late[-1], late[:-1]

        outcome, reason, text, run_id = None, None, None, None
        if fire_at is not None:
            try:
                target = await deployment_service.resolve_run_target(session, org_id, deployment_id)
                run, _created = await run_service.create_run(
                    session,
                    ScheduleContext(org_id=org_id, schedule_id=schedule_id),
                    target.agent_id,
                    RunCreate(message=message),
                    f"schedule:{schedule_id}:{fire_at.isoformat()}",
                    dispatch,
                    deployment=target,
                    trigger=RunTrigger.SCHEDULE,
                    trigger_ref=schedule_id,
                )
                outcome, run_id = FireOutcome.STARTED, run.id
            except ApiError as exc:
                # Nothing could start (stopped, over quota, paused...). Say why; do not retry it.
                await session.rollback()
                outcome, reason, text = FireOutcome.SKIPPED, exc.code, exc.message
            except Exception:
                await session.rollback()
                log.exception("schedule_run_failed", schedule_id=str(schedule_id))
                outcome, reason = FireOutcome.FAILED, "internal_error"
                text = "Something went wrong starting the run."

        # Everything below is recorded in a fresh transaction (create_run committed its own).
        for moment in missed[-MAX_RECORDED_MISSED:]:
            if await schedule_repo.record_fire(
                session,
                org_id,
                schedule_id,
                moment,
                FireOutcome.MISSED,
                reason="scheduler_unavailable",
                message="The scheduler was not running at this time.",
            ):
                stats.missed += 1
        if fire_at is not None and outcome is not None:
            if await schedule_repo.record_fire(
                session,
                org_id,
                schedule_id,
                fire_at,
                outcome,
                reason=reason,
                message=text,
                run_id=run_id,
            ):
                stats.started += outcome is FireOutcome.STARTED
                stats.skipped += outcome is FireOutcome.SKIPPED
                stats.failed += outcome is FireOutcome.FAILED

        handled = [*missed, *([fire_at] if fire_at else [])]
        await schedule_repo.advance(
            session,
            org_id,
            schedule_id,
            expected_next=due_at,
            new_next=cron.next_after(expression, zone, now),
            last_fire_at=max(handled) if handled else due_at,
            missed=len(missed),
        )
        await session.commit()
