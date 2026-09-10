"""Request/response schemas for the REST API."""

from __future__ import annotations

from pydantic import BaseModel, Field

from app.core.irrigation_defaults import ZoneType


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
