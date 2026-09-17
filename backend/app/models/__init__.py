"""Model exports. Importing this module registers all tables on the metadata."""

from app.models.tables import (
    AppSetting,
    DripSegment,
    RunEvent,
    RunSource,
    RunStatus,
    Schedule,
    ScheduleFrequency,
    ScheduleZone,
    User,
    UtilityBill,
    Zone,
)

__all__ = [
    "AppSetting",
    "DripSegment",
    "RunEvent",
    "RunSource",
    "RunStatus",
    "Schedule",
    "ScheduleFrequency",
    "ScheduleZone",
    "User",
    "UtilityBill",
    "Zone",
]
