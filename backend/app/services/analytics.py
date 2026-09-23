"""Aggregation queries for the water-usage dashboard.

`RunEvent.gallons_estimate` stores the RAW (uncalibrated) model estimate.
Every aggregation here re-applies each zone's *current* calibration_factor
at read time (via usage.effective_gallons), so recalibrating against a new
utility bill instantly reinterprets all historical numbers -- no backfill.
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import date, datetime, timezone
from zoneinfo import ZoneInfo

from sqlmodel import Session, select

from app.models import RunEvent, RunStatus, Zone
from app.services.usage import effective_gallons

# Only runs that actually finished (fully or cut short) represent real water
# used. RUNNING isn't finalized yet; SKIPPED (rain) used none.
_COUNTED_STATUSES = (RunStatus.COMPLETED, RunStatus.ABORTED)


@dataclass(frozen=True)
class ZoneUsage:
    zone_id: int
    zone_number: int
    zone_name: str
    gallons: float
    minutes: float
    run_count: int


@dataclass(frozen=True)
class DayUsage:
    day: date
    gallons: float


@dataclass(frozen=True)
class UsageSummary:
    start: datetime
    end: datetime
    total_gallons: float
    by_zone: list[ZoneUsage]
    by_day: list[DayUsage]


def _aware_utc(dt: datetime) -> datetime:
    """Some rows may have lost their tzinfo through SQLite round-trips."""
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


def _counted_runs(session: Session, start: datetime, end: datetime):
    return session.exec(
        select(RunEvent, Zone)
        .join(Zone, Zone.id == RunEvent.zone_id)
        .where(RunEvent.status.in_(_COUNTED_STATUSES))
        .where(RunEvent.started_at >= start)
        .where(RunEvent.started_at < end)
        .where(RunEvent.gallons_estimate.is_not(None))
    ).all()


def usage_summary(session: Session, start: datetime, end: datetime, tz: ZoneInfo) -> UsageSummary:
    rows = _counted_runs(session, start, end)

    by_zone: dict[int, ZoneUsage] = {}
    by_day: dict[date, float] = {}
    total = 0.0

    for run, zone in rows:
        gal = effective_gallons(run.gallons_estimate or 0.0, zone)
        minutes = (run.actual_seconds or 0) / 60.0
        total += gal

        existing = by_zone.get(zone.id)
        if existing is None:
            by_zone[zone.id] = ZoneUsage(
                zone_id=zone.id,
                zone_number=zone.number,
                zone_name=zone.name or f"Zone {zone.number}",
                gallons=gal,
                minutes=minutes,
                run_count=1,
            )
        else:
            by_zone[zone.id] = ZoneUsage(
                zone_id=existing.zone_id,
                zone_number=existing.zone_number,
                zone_name=existing.zone_name,
                gallons=existing.gallons + gal,
                minutes=existing.minutes + minutes,
                run_count=existing.run_count + 1,
            )

        day = _aware_utc(run.started_at).astimezone(tz).date()
        by_day[day] = by_day.get(day, 0.0) + gal

    zones_sorted = sorted(by_zone.values(), key=lambda z: z.gallons, reverse=True)
    days_sorted = [DayUsage(day=d, gallons=round(g, 2)) for d, g in sorted(by_day.items())]

    return UsageSummary(
        start=start,
        end=end,
        total_gallons=round(total, 1),
        by_zone=[
            ZoneUsage(
                zone_id=z.zone_id, zone_number=z.zone_number, zone_name=z.zone_name,
                gallons=round(z.gallons, 1), minutes=round(z.minutes, 1), run_count=z.run_count,
            )
            for z in zones_sorted
        ],
        by_day=days_sorted,
    )


def raw_estimate_total(session: Session, start: datetime, end: datetime) -> tuple[float, int]:
    """Sum of RAW (uncalibrated) gallons_estimate over a period.

    This is the input a utility-bill calibration fit needs -- summing the
    stored value directly is correct precisely because it's stored raw, so
    it isn't contaminated by whatever calibration factor happened to be in
    effect when each run was logged.
    """
    rows = session.exec(
        select(RunEvent)
        .where(RunEvent.status.in_(_COUNTED_STATUSES))
        .where(RunEvent.started_at >= start)
        .where(RunEvent.started_at < end)
        .where(RunEvent.gallons_estimate.is_not(None))
    ).all()
    total = sum(r.gallons_estimate or 0.0 for r in rows)
    return round(total, 2), len(rows)
