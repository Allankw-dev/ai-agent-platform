import asyncio
import uuid

from celery import Task

from app.engine.executor import CouldNotStart, execute_run, resume_run
from app.workers.celery_app import celery_app

# A worker that could not even claim its run (the database was down) tries again later: from 15 s,
# doubling, at most every 5 minutes, for about a day. Nothing had happened, so trying is harmless.
START_RETRIES = 300


def start_retry_delay(retries: int) -> int:
    return int(min(15 * 2**retries, 300))


@celery_app.task(name="system.ping")
def ping() -> str:
    """Smoke-test task proving the worker can receive and run jobs."""
    return "pong"


# The hard limit sits above the platform's longest per-agent timeout (AGENT_TIMEOUT_CEILING_SECONDS,
# 300 by default) plus slack for loading and closing the run. The engine enforces each agent's own,
# shorter timeout itself.
@celery_app.task(
    name="agents.execute_run",
    bind=True,
    max_retries=START_RETRIES,
    time_limit=420,
    soft_time_limit=390,
)
def execute_run_task(self: Task, run_id: str, org_id: str) -> None:
    """Run one queued agent run. Redelivery is safe: a run that is not queued is never rerun, and
    one delivered while its worker has died is taken over instead (see engine/recovery.py)."""
    try:
        asyncio.run(execute_run(uuid.UUID(run_id), uuid.UUID(org_id)))
    except CouldNotStart as exc:
        raise self.retry(exc=exc, countdown=start_retry_delay(self.request.retries)) from exc


@celery_app.task(name="agents.recover_stale_runs", time_limit=120, soft_time_limit=100)
def recover_stale_runs_task() -> dict[str, int]:
    """Take over runs whose worker has died (run every few seconds by the scheduler, see
    celery_app.beat_schedule). Safe to repeat or overlap: each run is decided under a row lock,
    so only one caller can ever take any one run."""
    return asyncio.run(_recover_stale_runs())


async def _recover_stale_runs() -> dict[str, int]:
    from app.db.session import standalone_sessionmaker
    from app.engine.recovery import recover_stale_runs
    from app.services.runs import celery_dispatcher

    async with standalone_sessionmaker() as maker:
        return await recover_stale_runs(maker, dispatch=celery_dispatcher)


@celery_app.task(name="schedules.fire_due", time_limit=120, soft_time_limit=100)
def fire_due_schedules_task() -> dict[str, int]:
    """Run whatever schedules have fallen due (every few seconds, see celery_app.beat_schedule).

    Safe to repeat or overlap, and safe if two schedulers run at once: one run per moment is
    guaranteed by the database, not by there being only one caller (see engine/scheduler.py).
    """
    return asyncio.run(_fire_due_schedules())


async def _fire_due_schedules() -> dict[str, int]:
    from app.db.session import standalone_sessionmaker
    from app.engine.scheduler import fire_due_schedules
    from app.services.runs import celery_dispatcher

    async with standalone_sessionmaker() as maker:
        return (await fire_due_schedules(maker, celery_dispatcher)).as_dict()


@celery_app.task(name="retention.purge_expired", time_limit=300, soft_time_limit=270)
def purge_expired_task() -> dict[str, int]:
    """Remove records past their keeping time (every hour, see celery_app.beat_schedule). Safe to
    repeat or overlap: each run removes only what is old enough, and nothing twice."""
    return asyncio.run(_purge_expired())


async def _purge_expired() -> dict[str, int]:
    from app.db.session import standalone_sessionmaker
    from app.services.retention import purge_expired

    async with standalone_sessionmaker() as maker, maker() as session:
        purged = await purge_expired(session)
    return {"audit_entries": purged.audit_entries, "deleted_accounts": purged.deleted_accounts}


@celery_app.task(
    name="agents.resume_run",
    bind=True,
    max_retries=START_RETRIES,
    time_limit=420,
    soft_time_limit=390,
)
def resume_run_task(self: Task, run_id: str, org_id: str) -> None:
    """Continue a run that was waiting for a person's decision.

    Safe to repeat: only one call can claim the run, and the rest do nothing.
    """
    try:
        asyncio.run(resume_run(uuid.UUID(run_id), uuid.UUID(org_id)))
    except CouldNotStart as exc:
        raise self.retry(exc=exc, countdown=start_retry_delay(self.request.retries)) from exc
