"""When a failed tool call may be tried again, and how long to wait first."""

import uuid

import pytest

from app.engine.retries import allowed_attempts, retry_delay
from app.tools.base import ToolDefinition


def tool(
    *, max_attempts: int = 3, sensitive: bool = False, approval: bool = False
) -> ToolDefinition:
    return ToolDefinition(
        id=uuid.uuid4(),
        key="http.get",
        description="d",
        input_schema={},
        is_sensitive=sensitive,
        timeout_seconds=5,
        requires_approval=approval,
        max_attempts=max_attempts,
    )


def test_a_read_only_tool_gets_the_attempts_it_was_given() -> None:
    assert allowed_attempts(tool(max_attempts=3)) == 3
    assert allowed_attempts(tool(max_attempts=1)) == 1


def test_a_tool_that_needs_a_person_is_never_tried_again_whatever_it_was_given() -> None:
    assert allowed_attempts(tool(sensitive=True)) == 1
    assert allowed_attempts(tool(approval=True)) == 1


def test_attempts_have_a_fixed_ceiling() -> None:
    assert allowed_attempts(tool(max_attempts=50)) == 3


@pytest.mark.parametrize(("failed", "low", "high"), [(1, 0.5, 1.0), (2, 1.0, 2.0)])
def test_the_wait_doubles_and_varies(failed: int, low: float, high: float) -> None:
    waits = {retry_delay(failed, None) for _ in range(200)}
    assert all(low <= wait <= high for wait in waits)
    assert len(waits) > 1  # so many runs that failed together do not all come back together


def test_the_wait_is_never_shorter_than_the_server_asked_for() -> None:
    assert retry_delay(1, 7.0) >= 7.0
    assert retry_delay(2, 0.0) >= 1.0
