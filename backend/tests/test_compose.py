"""The Compose file, checked for the mistakes that only show up when someone starts the stack."""

from pathlib import Path

import pytest
import yaml  # type: ignore[import-untyped]

COMPOSE = Path(__file__).resolve().parents[2] / "docker-compose.yml"

pytestmark = pytest.mark.skipif(
    not COMPOSE.exists(), reason="the Compose file is not inside the backend container"
)


def services() -> dict[str, dict[str, object]]:
    return dict(yaml.safe_load(COMPOSE.read_text())["services"])


def test_the_scheduler_runs_celery_beat_with_a_writable_schedule_file() -> None:
    scheduler = services()["scheduler"]
    command = str(scheduler["command"])
    assert "celery" in command and "beat" in command
    assert "--schedule /tmp/" in command  # the container's working directory is not writable


def test_jaeger_is_opt_in_pinned_and_reachable_only_from_this_machine() -> None:
    jaeger = services()["jaeger"]
    assert jaeger["profiles"] == ["observability"]  # not started unless asked for
    image = str(jaeger["image"])
    assert ":" in image and not image.endswith(":latest")
    ports = [str(p) for p in jaeger["ports"]]  # type: ignore[attr-defined]
    assert ports and all(p.startswith("127.0.0.1:") for p in ports)
    assert any(p.endswith(":4318") for p in ports)  # where OTLP over HTTP arrives
