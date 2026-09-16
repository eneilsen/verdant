"""Pure functions for schedule frequency/timing. No I/O, easy to test.

Day-of-week bit convention (matches Schedule.days_mask docs): Mon=bit0 (1)
.. Sun=bit6 (64), i.e. bit = 1 << date.weekday() (Python's Monday=0).
"""

from __future__ import annotations

from datetime import date, datetime, timedelta

from app.models import Schedule, ScheduleFrequency

DAYS_ORDER = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"]

# How far ahead to search for a schedule's next run before giving up.
_NEXT_RUN_SEARCH_DAYS = 15


def days_to_mask(days: list[str]) -> int:
    mask = 0
    for d in days:
        key = d.strip().lower()[:3]
        if key in DAYS_ORDER:
            mask |= 1 << DAYS_ORDER.index(key)
    return mask


def mask_to_days(mask: int) -> list[str]:
    return [DAYS_ORDER[i] for i in range(7) if mask & (1 << i)]


def schedule_should_fire_today(schedule: Schedule, today: date) -> bool:
    """Whether `schedule`'s frequency rule matches the given calendar date."""
    if schedule.frequency == ScheduleFrequency.DAYS_OF_WEEK:
        return bool(schedule.days_mask & (1 << today.weekday()))
    if schedule.frequency == ScheduleFrequency.ODD:
        return today.day % 2 == 1
    if schedule.frequency == ScheduleFrequency.EVEN:
        return today.day % 2 == 0
    if schedule.frequency == ScheduleFrequency.INTERVAL:
        if not schedule.anchor_date or not schedule.interval_days:
            return False
        delta = (today - schedule.anchor_date.date()).days
        return delta >= 0 and delta % schedule.interval_days == 0
    return False


def scale_minutes(duration_minutes: int, seasonal_adjust_pct: int) -> int:
    """Apply a schedule's seasonal-adjust % to a zone's base duration.

    Never scales a positive duration down to 0 — a schedule that's "on" for a
    zone should still water it, just briefly, at very low adjust percentages.
    """
    if duration_minutes <= 0:
        return 0
    scaled = round(duration_minutes * seasonal_adjust_pct / 100)
    return max(1, scaled)


def compute_next_run(schedule: Schedule, now_local: datetime) -> datetime | None:
    """Next datetime (in now_local's tz) this schedule will fire, or None."""
    for offset in range(_NEXT_RUN_SEARCH_DAYS):
        day = now_local.date() + timedelta(days=offset)
        if not schedule_should_fire_today(schedule, day):
            continue
        candidate = datetime.combine(day, schedule.start_time, tzinfo=now_local.tzinfo)
        if candidate > now_local:
            return candidate
    return None
