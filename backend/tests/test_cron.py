"""Cron schedules in a time zone, including the daylight saving edge cases (Phase 6C)."""

from datetime import UTC, datetime, timedelta

import pytest

from app.core import cron
from app.core.cron import CronError


def utc(year: int, month: int, day: int, hour: int = 0, minute: int = 0) -> datetime:
    return datetime(year, month, day, hour, minute, tzinfo=UTC)


def at(moments: list[datetime]) -> list[str]:
    return [m.strftime("%Y-%m-%d %H:%MZ") for m in moments]


# ---------- ordinary schedules ----------


def test_a_daily_schedule_in_a_zone_without_daylight_saving() -> None:
    # 09:00 in Nairobi (UTC+3) is 06:00 UTC, every day.
    moments = cron.upcoming("0 9 * * *", "Africa/Nairobi", utc(2026, 12, 5, 0, 0), 3)
    assert at(moments) == ["2026-12-05 06:00Z", "2026-12-06 06:00Z", "2026-12-07 06:00Z"]


def test_the_next_moment_is_strictly_after_the_given_one() -> None:
    five = utc(2026, 12, 5, 12, 5)
    assert cron.next_after("*/5 * * * *", "UTC", five) == utc(2026, 12, 5, 12, 10)
    assert cron.next_after("*/5 * * * *", "UTC", five + timedelta(seconds=30)) == utc(
        2026, 12, 5, 12, 10
    )
    assert cron.next_after("*/5 * * * *", "UTC", five - timedelta(seconds=1)) == five


def test_weekdays_only() -> None:
    # 2026-12-05 is a Saturday.
    moments = cron.upcoming("0 9 * * MON-FRI", "UTC", utc(2026, 12, 5, 0, 0), 3)
    assert at(moments) == ["2026-12-07 09:00Z", "2026-12-08 09:00Z", "2026-12-09 09:00Z"]


def test_extra_spaces_are_ignored() -> None:
    assert cron.validate("  0   9  * *   * ", "UTC") == "0 9 * * *"


def test_between_returns_the_moments_in_the_window_and_says_when_it_cut_off() -> None:
    start, end = utc(2026, 12, 5, 12, 0), utc(2026, 12, 5, 13, 0)
    moments, more = cron.between("*/15 * * * *", "UTC", start, end, limit=10)
    assert at(moments) == [
        "2026-12-05 12:15Z",
        "2026-12-05 12:30Z",
        "2026-12-05 12:45Z",
        "2026-12-05 13:00Z",
    ]
    assert more is False  # the end of the window is included
    cut, more = cron.between("*/15 * * * *", "UTC", start, end, limit=2)
    assert at(cut) == ["2026-12-05 12:15Z", "2026-12-05 12:30Z"] and more is True


def test_the_smallest_gap_between_moments() -> None:
    now = utc(2026, 12, 5)
    assert cron.smallest_gap_seconds("*/5 * * * *", "UTC", now) == 300
    assert cron.smallest_gap_seconds("0 9 * * *", "UTC", now) == 86_400
    # Irregular: 09:00 and 09:02 every day, so the closest pair is two minutes apart.
    assert cron.smallest_gap_seconds("0,2 9 * * *", "UTC", now) == 120


# ---------- daylight saving time (New York: 2026-03-08 and 2026-11-01) ----------


def test_a_daily_job_in_the_spring_gap_runs_at_the_first_valid_moment_after_it() -> None:
    # 02:30 does not exist on 2026-03-08 (02:00 jumps to 03:00).
    moments = cron.upcoming("30 2 * * *", "America/New_York", utc(2026, 3, 7, 0, 0), 3)
    assert at(moments) == [
        "2026-03-07 07:30Z",  # 02:30 EST
        "2026-03-08 07:00Z",  # 03:00 EDT: the first valid moment after the gap
        "2026-03-09 06:30Z",  # 02:30 EDT
    ]


def test_a_daily_job_in_the_repeated_fall_hour_runs_once() -> None:
    # 01:30 happens twice on 2026-11-01.
    moments = cron.upcoming("30 1 * * *", "America/New_York", utc(2026, 10, 31, 12, 0), 3)
    assert at(moments) == [
        "2026-11-01 05:30Z",  # 01:30 EDT, the first of the two
        "2026-11-02 06:30Z",  # 01:30 EST the next day
        "2026-11-03 06:30Z",
    ]


def test_an_hourly_job_runs_every_real_hour_across_the_fall_change() -> None:
    moments = cron.upcoming("15 * * * *", "America/New_York", utc(2026, 11, 1, 3, 0), 5)
    # 23:15 EDT, 00:15 EDT, 01:15 EDT, 01:15 EST (the repeated hour counts twice), 02:15 EST.
    assert at(moments) == [
        "2026-11-01 03:15Z",
        "2026-11-01 04:15Z",
        "2026-11-01 05:15Z",
        "2026-11-01 06:15Z",
        "2026-11-01 07:15Z",
    ]


def test_an_hourly_job_skips_the_hour_that_does_not_exist_in_spring() -> None:
    moments = cron.upcoming("15 * * * *", "America/New_York", utc(2026, 3, 8, 5, 0), 4)
    # 00:15 EST, 01:15 EST, then 03:15 EDT (02:15 does not exist), 04:15 EDT.
    assert at(moments) == [
        "2026-03-08 05:15Z",
        "2026-03-08 06:15Z",
        "2026-03-08 07:15Z",
        "2026-03-08 08:15Z",
    ]


def test_the_same_local_time_is_a_different_utc_time_before_and_after_the_change() -> None:
    before = cron.next_after("0 9 * * *", "America/New_York", utc(2026, 3, 6, 0, 0))
    after = cron.next_after("0 9 * * *", "America/New_York", utc(2026, 3, 9, 0, 0))
    assert before.hour == 14 and after.hour == 13  # 09:00 EST then 09:00 EDT


# ---------- refusing what cannot be a schedule ----------


@pytest.mark.parametrize(
    "expression",
    ["", "* * * *", "* * * * * *", "61 * * * *", "* 25 * * *", "0 0 30 2 *", "@daily", "hello"],
)
def test_bad_expressions_are_refused_with_a_message(expression: str) -> None:
    with pytest.raises(CronError) as caught:
        cron.validate(expression, "UTC")
    assert str(caught.value)


def test_an_overlong_expression_is_refused() -> None:
    with pytest.raises(CronError):
        cron.validate("0 0 * * " + "1," * 100 + "1", "UTC")


@pytest.mark.parametrize("name", ["", "Mars/Olympus", "not a zone", "../../etc/passwd"])
def test_unknown_time_zones_are_refused(name: str) -> None:
    with pytest.raises(CronError, match="time zone"):
        cron.validate("0 9 * * *", name)


def test_moments_need_a_timezone_aware_start() -> None:
    with pytest.raises(ValueError):
        cron.next_after("0 9 * * *", "UTC", datetime(2026, 12, 5))
