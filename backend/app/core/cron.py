"""Cron schedules in a time zone (Phase 6C).

Five fields (minute hour day-of-month month day-of-week), evaluated in an IANA time zone by the
`cronsim` library, which follows the classic cron rules around daylight saving time:

- A job at a **fixed time of day** whose time does not exist that day (the clocks jump forward) runs
  at the first valid moment after the gap. One whose time happens **twice** (the clocks go back)
  runs **once**, at the first of the two.
- A job whose hour is a wildcard (for example every hour at :15) runs on **every real hour**: it
  skips an hour that does not exist and runs in both copies of a repeated one.

All moments in and out of this module are timezone-aware UTC datetimes; the zone only decides which
moments a schedule means.
"""

from collections.abc import Iterator
from datetime import UTC, datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from cronsim import CronSim, CronSimError

MAX_EXPRESSION_LENGTH = 100


class CronError(ValueError):
    """The expression or the time zone is not usable. The message is safe to show to a person."""


def normalize(expression: str) -> str:
    return " ".join(expression.split())


def zone(name: str) -> ZoneInfo:
    try:
        return ZoneInfo(name)
    except (ZoneInfoNotFoundError, ValueError, OSError) as exc:
        raise CronError(f"Unknown time zone “{name}”. Use a name such as Africa/Nairobi.") from exc


def _utc(moment: datetime) -> datetime:
    return moment.astimezone(UTC)


def _moments(expression: str, tz: str, after: datetime) -> Iterator[datetime]:
    """Every moment of the schedule strictly after `after`, in order, as UTC."""
    if after.tzinfo is None:
        raise ValueError("`after` needs a time zone")
    local_zone = zone(tz)
    try:
        iterator = CronSim(normalize(expression), after.astimezone(local_zone))
        for moment in iterator:
            yield _utc(moment)
    except CronSimError as exc:
        raise CronError(f"Not a valid cron expression: {exc}.") from exc


def validate(expression: str, tz: str) -> str:
    """Check the expression and zone; return the expression with its spaces normalized."""
    cleaned = normalize(expression)
    if not cleaned or len(cleaned) > MAX_EXPRESSION_LENGTH:
        raise CronError("Write a cron expression with five fields, for example 0 9 * * MON-FRI.")
    if len(cleaned.split(" ")) != 5:
        raise CronError(
            "A cron expression has five fields: minute, hour, day of month, month, day of week."
        )
    # Evaluating it is the check: it finds a first moment, or it says why it cannot.
    next_after(cleaned, tz, datetime.now(UTC))
    return cleaned


def next_after(expression: str, tz: str, after: datetime) -> datetime:
    """The first moment of the schedule strictly after `after`."""
    for moment in _moments(expression, tz, after):
        return moment
    raise CronError("This schedule never runs.")  # pragma: no cover - cronsim iterates forever


def upcoming(expression: str, tz: str, after: datetime, count: int) -> list[datetime]:
    """The next `count` moments after `after`."""
    found: list[datetime] = []
    for moment in _moments(expression, tz, after):
        found.append(moment)
        if len(found) >= count:
            break
    return found


def between(
    expression: str, tz: str, after: datetime, until: datetime, limit: int
) -> tuple[list[datetime], bool]:
    """Moments in (after, until], earliest first, at most `limit`, and whether more were cut off."""
    found: list[datetime] = []
    for moment in _moments(expression, tz, after):
        if moment > until:
            return found, False
        if len(found) >= limit:
            return found, True
        found.append(moment)
    return found, False  # pragma: no cover - cronsim iterates forever


def smallest_gap_seconds(expression: str, tz: str, after: datetime, scan: int = 100) -> float:
    """The shortest time between two consecutive moments among the next `scan` of them."""
    moments = upcoming(expression, tz, after, scan + 1)
    gaps = [(b - a).total_seconds() for a, b in zip(moments, moments[1:], strict=False)]
    return min(gaps) if gaps else float("inf")
