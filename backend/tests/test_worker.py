import uuid
from typing import Any

import pytest
from celery import Task

from app.core.config import get_settings
from app.engine.executor import CouldNotStart
from app.workers import tasks
from app.workers.celery_app import celery_app
from app.workers.tasks import ping, start_retry_delay


def test_ping_task_returns_pong() -> None:
    assert ping() == "pong"


def test_the_scheduler_looks_for_lost_runs_on_a_schedule() -> None:
    entry = celery_app.conf.beat_schedule["recover-stale-runs"]
    assert entry["task"] == "agents.recover_stale_runs"
    assert entry["schedule"] == float(get_settings().run_recovery_interval_seconds)
    assert "agents.recover_stale_runs" in celery_app.tasks  # and the task really exists


def test_the_recovery_settings_have_sensible_defaults() -> None:
    settings = get_settings()
    assert settings.run_heartbeat_seconds == 15
    assert settings.run_stale_seconds == 60
    assert settings.run_recovery_interval_seconds == 30
    assert settings.run_max_attempts == 3
    # A run must never look dead merely because one beat was late.
    assert settings.run_stale_seconds >= 3 * settings.run_heartbeat_seconds


def test_the_scheduler_starts_due_schedules_every_few_seconds() -> None:
    entry = celery_app.conf.beat_schedule["fire-due-schedules"]
    assert entry["task"] == "schedules.fire_due"
    assert entry["schedule"] == float(get_settings().schedule_tick_seconds)
    assert "schedules.fire_due" in celery_app.tasks  # and the task really exists


def test_the_schedule_settings_have_sensible_defaults() -> None:
    settings = get_settings()
    assert settings.schedule_tick_seconds == 15
    assert settings.schedule_min_interval_seconds == 300
    assert settings.max_schedules_per_org == 50


class Retried(Exception):
    pass


@pytest.mark.parametrize(
    ("task", "engine_call"),
    [(tasks.execute_run_task, "execute_run"), (tasks.resume_run_task, "resume_run")],
)
def test_a_run_that_could_not_be_started_is_tried_again_later(
    monkeypatch: pytest.MonkeyPatch, task: Task, engine_call: str
) -> None:
    async def cannot_start(*_: Any) -> None:
        raise CouldNotStart

    asked: dict[str, Any] = {}

    def retry(**kw: Any) -> Retried:
        asked.update(kw)
        return Retried()

    monkeypatch.setattr(tasks, engine_call, cannot_start)
    monkeypatch.setattr(task, "retry", retry)
    with pytest.raises(Retried):
        task(str(uuid.uuid4()), str(uuid.uuid4()))
    assert isinstance(asked["exc"], CouldNotStart)
    assert asked["countdown"] == 15
    # Enough tries to outlast a long database outage, then it gives up.
    assert task.max_retries == 300


def test_tries_to_start_a_run_back_off_to_five_minutes() -> None:
    assert [start_retry_delay(n) for n in range(7)] == [15, 30, 60, 120, 240, 300, 300]


def test_old_records_are_removed_every_hour() -> None:
    entry = celery_app.conf.beat_schedule["purge-expired-records"]
    assert entry["task"] == "retention.purge_expired"
    assert entry["schedule"] == 3600.0
    assert "retention.purge_expired" in celery_app.tasks
