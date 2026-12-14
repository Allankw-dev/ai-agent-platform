"""Trying a tool call again after a temporary failure.

Off unless an agent's tool is set up for it, and only for tools that need no approval: those are
read-only, so a repeat changes nothing. An action a person approved runs at most once, whatever
happens (the database refuses such a setting as well).
"""

import random

from app.tools.base import ToolDefinition

MAX_ATTEMPTS = 3
FIRST_WAIT_SECONDS = 1.0


def allowed_attempts(tool: ToolDefinition) -> int:
    """How often one call of this tool may be attempted in all."""
    if tool.needs_approval:
        return 1
    return min(max(tool.max_attempts, 1), MAX_ATTEMPTS)


def retry_delay(failed: int, retry_after: float | None) -> float:
    """Seconds to wait after `failed` failed attempts.

    The wait doubles each time and varies at random, so runs that failed together do not all come
    back at the same moment. It is never shorter than the other side asked for.
    """
    longest = FIRST_WAIT_SECONDS * 2 ** (failed - 1)
    return max(random.uniform(longest / 2, longest), retry_after or 0.0)  # noqa: S311
