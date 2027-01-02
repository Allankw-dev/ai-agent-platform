from celery import Celery, signals

from app.core.config import get_settings
from app.core.observability import SERVICE_SCHEDULER, SERVICE_WORKER, setup_worker

settings = get_settings()


@signals.celeryd_init.connect
@signals.worker_process_init.connect
def _observe_worker(**_: object) -> None:
    """Start error reporting and traces in this worker process (once per process; a pool of
    forked workers sets up each child). A no-op unless they are configured."""
    setup_worker(get_settings(), service=SERVICE_WORKER)


@signals.beat_init.connect
def _observe_scheduler(**_: object) -> None:
    setup_worker(get_settings(), service=SERVICE_SCHEDULER)


celery_app = Celery(
    "agent_platform",
    broker=settings.redis_url,
    backend=settings.redis_url,
    include=["app.workers.tasks"],
)

celery_app.conf.update(
    task_serializer="json",
    result_serializer="json",
    accept_content=["json"],
    timezone="UTC",
    enable_utc=True,
    task_acks_late=True,
    task_reject_on_worker_lost=True,
    broker_connection_retry_on_startup=True,
    # The scheduler (`celery beat`, the `scheduler` service) looks for runs whose worker died.
    beat_schedule={
        "recover-stale-runs": {
            "task": "agents.recover_stale_runs",
            "schedule": float(settings.run_recovery_interval_seconds),
        },
        # Starts the runs of schedules that have fallen due.
        "fire-due-schedules": {
            "task": "schedules.fire_due",
            "schedule": float(settings.schedule_tick_seconds),
        },
        # Removes a deleted organization's log after 12 months, and deleted-account markers after
        # 30 days. Hourly, not daily: a free server sleeps when idle and may never stay up a day.
        "purge-expired-records": {
            "task": "retention.purge_expired",
            "schedule": 3600.0,
        },
    },
)
