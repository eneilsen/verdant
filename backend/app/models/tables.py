"""Verdant's persistent data model.

Tables:
  User          — an authenticated account (Google / Apple).
  Zone          — one irrigation zone (station 1..N on the controller).
  Schedule      — a user-defined watering schedule (unlimited count).
  ScheduleZone  — which zones a schedule runs, in order, and for how long.
  RunEvent      — a log of every actual run (manual or scheduled). Powers
                  analytics and the utility-bill calibration.
  UtilityBill   — metered water usage for a period, for calibration.

Design choices:
  * Zones mirror the controller's fixed station numbers (`number`, 1-based).
  * Schedules live here, never on the controller — that's how we get unlimited
    schedules. The scheduler turns a Schedule into timed manual runs.
  * Days-of-week is a 7-bit mask (Mon=bit0 .. Sun=bit6) to stay SQLite-friendly.
  * RunEvent stores both requested and actual duration; the controller can be
    stopped early (rain, manual override, queue preemption), so actuals matter.
"""

from __future__ import annotations

from datetime import datetime, time, timezone
from enum import Enum

from sqlmodel import Field, SQLModel

from app.core.irrigation_defaults import ZoneType


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


# --------------------------------------------------------------------------- #
# Enums
# --------------------------------------------------------------------------- #
class ScheduleFrequency(str, Enum):
    DAYS_OF_WEEK = "days_of_week"   # runs on the days set in days_mask
    INTERVAL = "interval"          # every N days from anchor_date
    ODD = "odd"                    # odd calendar days
    EVEN = "even"                  # even calendar days


class RunSource(str, Enum):
    MANUAL = "manual"
    SCHEDULED = "scheduled"
    IMPORTED = "imported"          # historical run inferred from old A/B/C programs


class RunStatus(str, Enum):
    RUNNING = "running"
    COMPLETED = "completed"
    ABORTED = "aborted"            # stopped early (rain, manual, preemption)
    SKIPPED = "skipped"            # never ran (rain delay, disabled)


# --------------------------------------------------------------------------- #
# Tables
# --------------------------------------------------------------------------- #
class User(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    email: str = Field(index=True, unique=True)
    provider: str = Field(description="google | apple")
    subject: str = Field(index=True, description="OIDC 'sub' claim")
    name: str | None = None
    created_at: datetime = Field(default_factory=_utcnow)


class Zone(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    number: int = Field(index=True, unique=True, description="Controller station # (1-based)")
    name: str = Field(default="")
    zone_type: ZoneType = Field(default=ZoneType.UNKNOWN)
    enabled: bool = True

    # Usage config. If flow_gpm_override is set, it wins; otherwise flow is
    # derived from head_count/per_head_gpm (spray/rotor) or zone_total_gph (drip).
    head_count: int | None = None
    per_head_gpm: float | None = None
    zone_total_gph: float | None = None
    flow_gpm_override: float | None = None

    # Multiplier applied to estimated gallons, fit from utility-bill calibration.
    calibration_factor: float = 1.0

    notes: str = ""


class DripSegment(SQLModel, table=True):
    """One line item in a drip zone's flow build-up: N emitters at a given
    rate — e.g. "Peach tree loop: 6 openings @ 0.8 GPH" or "New apple tree:
    1 emitter @ 2 GPH". A zone's `zone_total_gph` is the sum of its segments'
    (emitter_gph * emitter_count) whenever any segments exist, recomputed on
    every write — this is what lets a user add one row per tree and never
    have to redo the arithmetic by hand when the orchard grows.
    """

    id: int | None = Field(default=None, primary_key=True)
    zone_id: int = Field(foreign_key="zone.id", index=True)
    label: str = Field(default="", description="e.g. a tree name or line description")
    emitter_gph: float = Field(description="Flow per emitter/opening, gallons/hour")
    emitter_count: int = Field(default=1, ge=1)
    order_index: int = Field(default=0)


class Schedule(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    name: str
    enabled: bool = True

    start_time: time = Field(description="Local wall-clock start")
    frequency: ScheduleFrequency = Field(default=ScheduleFrequency.DAYS_OF_WEEK)
    days_mask: int = Field(default=0, description="7-bit: Mon=1..Sun=64 (freq=days_of_week)")
    interval_days: int | None = Field(default=None, description="freq=interval")
    anchor_date: datetime | None = Field(default=None, description="freq=interval anchor")

    seasonal_adjust_pct: int = Field(default=100, description="Scales all durations")
    skip_if_rain: bool = Field(default=True, description="Honor rain sensor / delay")

    created_at: datetime = Field(default_factory=_utcnow)


class ScheduleZone(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    schedule_id: int = Field(foreign_key="schedule.id", index=True)
    zone_id: int = Field(foreign_key="zone.id", index=True)
    duration_minutes: int
    order_index: int = Field(default=0, description="Run order within the schedule")


class RunEvent(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    zone_id: int = Field(foreign_key="zone.id", index=True)
    schedule_id: int | None = Field(default=None, foreign_key="schedule.id", index=True)
    source: RunSource = Field(default=RunSource.MANUAL)
    status: RunStatus = Field(default=RunStatus.RUNNING)

    requested_minutes: int
    started_at: datetime = Field(default_factory=_utcnow, index=True)
    ended_at: datetime | None = None
    actual_seconds: int | None = None

    # Snapshot of the estimate at run time (flow_gpm * actual minutes * calibration).
    gallons_estimate: float | None = None


class AppSetting(SQLModel, table=True):
    """Single-row (id=1) runtime configuration, editable from the UI.

    Any field left NULL falls back to the corresponding environment/.env value
    (see services/settings_service.py). This lets the Settings page override
    connection + preferences without hand-editing .env.
    """

    id: int | None = Field(default=1, primary_key=True)
    controller_host: str | None = None
    controller_password: str | None = None   # write-only via API; never returned
    demo_mode: bool | None = None
    timezone: str | None = None
    usage_tracking_enabled: bool | None = None


class UtilityBill(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    period_start: datetime = Field(index=True)
    period_end: datetime = Field(index=True)
    gallons: float = Field(description="Total metered water for the period")
    cost: float | None = None
    notes: str = ""
    created_at: datetime = Field(default_factory=_utcnow)
