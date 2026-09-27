"""Request/response schemas for the REST API."""

from __future__ import annotations

from pydantic import BaseModel, Field

from app.core.irrigation_defaults import ZoneType
from app.models import ScheduleFrequency


class ZoneUpdate(BaseModel):
    """Editable zone fields. All optional (PATCH-style)."""

    name: str | None = None
    zone_type: ZoneType | None = None
    enabled: bool | None = None
    head_count: int | None = Field(default=None, ge=0)
    per_head_gpm: float | None = Field(default=None, ge=0)
    zone_total_gph: float | None = Field(default=None, ge=0)
    flow_gpm_override: float | None = Field(default=None, ge=0)
    notes: str | None = None


class StartZoneRequest(BaseModel):
    zone_number: int = Field(ge=1)
    minutes: int = Field(ge=1, le=600)


class SettingsRead(BaseModel):
    controller_host: str | None
    controller_password_set: bool
    demo_mode: bool
    timezone: str
    usage_tracking_enabled: bool


class SettingsUpdate(BaseModel):
    controller_host: str | None = None
    controller_password: str | None = None
    demo_mode: bool | None = None
    timezone: str | None = None
    usage_tracking_enabled: bool | None = None


class TestConnectionRequest(BaseModel):
    """Test creds. If host/password omitted, tests the currently saved ones."""

    host: str | None = None
    password: str | None = None


class DiscoverRequest(BaseModel):
    """If password is omitted, the currently saved one is used to fingerprint
    candidates. If subnet is omitted, it's guessed from the server's own
    LAN-facing interface (assumes a /24)."""

    password: str | None = None
    subnet: str | None = Field(default=None, description="e.g. 192.168.1.0/24")


class DiscoveredControllerRead(BaseModel):
    host: str
    password_ok: bool
    confidence: str = "unlikely"  # "connected" | "confirmed" | "unlikely"
    model_name: str | None = None
    max_zones: int | None = None
    error: str | None = None


class DiscoverResponse(BaseModel):
    subnet: str
    candidates: list[DiscoveredControllerRead]


class ScheduleZoneIn(BaseModel):
    zone_number: int = Field(ge=1)
    duration_minutes: int = Field(ge=1, le=360)


class ScheduleZoneRead(BaseModel):
    zone_number: int
    zone_name: str
    duration_minutes: int
    order_index: int


class ScheduleCreate(BaseModel):
    name: str
    enabled: bool = True
    start_time: str = Field(description="Local 24h time, HH:MM")
    frequency: ScheduleFrequency = ScheduleFrequency.DAYS_OF_WEEK
    days: list[str] = Field(
        default_factory=list, description="e.g. ['mon','wed','fri']; frequency=days_of_week"
    )
    interval_days: int | None = Field(default=None, ge=1, le=60)
    anchor_date: str | None = Field(default=None, description="YYYY-MM-DD; frequency=interval")
    seasonal_adjust_pct: int = Field(default=100, ge=10, le=200)
    skip_if_rain: bool = True
    zones: list[ScheduleZoneIn]


class ScheduleUpdate(BaseModel):
    name: str | None = None
    enabled: bool | None = None
    start_time: str | None = None
    frequency: ScheduleFrequency | None = None
    days: list[str] | None = None
    interval_days: int | None = None
    anchor_date: str | None = None
    seasonal_adjust_pct: int | None = Field(default=None, ge=10, le=200)
    skip_if_rain: bool | None = None
    zones: list[ScheduleZoneIn] | None = None


class ScheduleRead(BaseModel):
    id: int
    name: str
    enabled: bool
    start_time: str
    frequency: ScheduleFrequency
    days: list[str]
    interval_days: int | None
    anchor_date: str | None
    seasonal_adjust_pct: int
    skip_if_rain: bool
    zones: list[ScheduleZoneRead]
    total_minutes: int
    estimated_gallons: float | None
    next_run: str | None


class BuiltinImportResult(BaseModel):
    created: list[ScheduleRead]
    skipped: list[str]


class ZoneUsageRead(BaseModel):
    zone_number: int
    zone_name: str
    gallons: float
    minutes: float
    run_count: int


class DayUsageRead(BaseModel):
    day: str
    gallons: float


class UsageSummaryRead(BaseModel):
    start: str
    end: str
    total_gallons: float
    by_zone: list[ZoneUsageRead]
    by_day: list[DayUsageRead]


class UtilityBillCreate(BaseModel):
    period_start: str = Field(description="YYYY-MM-DD, inclusive")
    period_end: str = Field(description="YYYY-MM-DD, inclusive")
    gallons: float = Field(gt=0)
    cost: float | None = None
    notes: str = ""


class UtilityBillRead(BaseModel):
    id: int
    period_start: str
    period_end: str
    gallons: float
    cost: float | None
    notes: str
    estimated_gallons: float | None = None


class CalibrationResultRead(BaseModel):
    bill_id: int
    metered_gallons: float
    estimated_gallons: float
    factor: float
    sample_runs: int
    zones_updated: int


class LogEntryRead(BaseModel):
    seq: int
    time: str
    level: str
    logger: str
    message: str


class LogsResponse(BaseModel):
    entries: list[LogEntryRead]


class QueueItemRead(BaseModel):
    schedule_id: int
    schedule_name: str
    zone_number: int
    zone_name: str
    minutes: int
    status: str


class DripSegmentIn(BaseModel):
    label: str = ""
    emitter_gph: float = Field(gt=0)
    emitter_count: int = Field(ge=1, default=1)


class DripSegmentRead(DripSegmentIn):
    id: int
    order_index: int
    subtotal_gph: float


class DripSegmentsResponse(BaseModel):
    segments: list[DripSegmentRead]
    total_gph: float


class BuiltinZoneDurationRead(BaseModel):
    zone: int
    zone_name: str
    minutes: int


class BuiltinProgramRead(BaseModel):
    program: int
    name: str
    configured: bool
    frequency: str
    days_of_week: list[str]
    interval_days: int | None
    starts: list[str]
    zone_durations: list[BuiltinZoneDurationRead]
    total_minutes: int


class BuiltinScheduleRead(BaseModel):
    programs: list[BuiltinProgramRead]
    rain_delay_days: int


class ZoneReadout(BaseModel):
    """Zone plus its resolved flow rate, for the UI."""

    id: int | None
    number: int
    name: str
    zone_type: ZoneType
    enabled: bool
    head_count: int | None
    per_head_gpm: float | None
    zone_total_gph: float | None
    flow_gpm_override: float | None
    resolved_flow_gpm: float
    calibration_factor: float
    notes: str
