"""In-memory fake controller for demo / development without hardware.

Mimics the subset of RainbirdClient the ControllerManager uses, so the whole
app works end-to-end (start a zone, watch it count down, stop it) before the
real ESP-TM2 is wired up. Enable with DEMO_MODE=true.
"""

from __future__ import annotations

import time

from app.rainbird.client import (
    BuiltinProgram,
    BuiltinZoneDuration,
    ControllerInfo,
    ControllerStatus,
)


class FakeController:
    def __init__(self, zones: int = 12) -> None:
        self._zones = list(range(1, zones + 1))
        self._active: int | None = None
        self._end_monotonic = 0.0
        self._rain_delay = 0
        self._info = ControllerInfo(
            model_name="ESP-TM2 (demo)",
            model_code="ESP_TM2",
            max_zones=zones,
            max_programs=3,
            supports_water_budget=True,
        )

    async def connect(self) -> ControllerInfo:
        return self._info

    async def close(self) -> None:
        pass

    @property
    def info(self) -> ControllerInfo:
        return self._info

    def _reconcile(self) -> None:
        if self._active is not None and time.monotonic() >= self._end_monotonic:
            self._active = None

    async def available_zones(self) -> list[int]:
        return list(self._zones)

    async def status(self) -> ControllerStatus:
        self._reconcile()
        remaining = (
            max(0, int(self._end_monotonic - time.monotonic()))
            if self._active is not None
            else 0
        )
        return ControllerStatus(
            is_irrigating=self._active is not None,
            active_zone=self._active,
            remaining_seconds=remaining,
            rain_sensor_active=False,
            rain_delay_days=self._rain_delay,
            seasonal_adjust=100,
        )

    async def running_zones(self) -> list[int]:
        self._reconcile()
        return [self._active] if self._active is not None else []

    async def start_zone(self, zone: int, minutes: int) -> None:
        self._active = zone
        self._end_monotonic = time.monotonic() + minutes * 60

    async def stop_all(self) -> None:
        self._active = None

    async def set_rain_delay(self, days: int) -> None:
        self._rain_delay = max(0, days)

    async def read_builtin_schedule(self) -> list[BuiltinProgram]:
        """Sample on-board schedule so the demo has something to show."""
        return [
            BuiltinProgram(
                program=0,
                name="Program A",
                configured=True,
                frequency="custom",
                days_of_week=["mon", "wed", "fri"],
                interval_days=None,
                starts=["06:00"],
                zone_durations=[
                    BuiltinZoneDuration(zone=1, minutes=10),
                    BuiltinZoneDuration(zone=2, minutes=10),
                    BuiltinZoneDuration(zone=3, minutes=15),
                ],
                total_minutes=35,
            ),
            BuiltinProgram(
                program=1,
                name="Program B",
                configured=True,
                frequency="cyclic",
                days_of_week=[],
                interval_days=3,
                starts=["18:30"],
                zone_durations=[BuiltinZoneDuration(zone=9, minutes=60)],
                total_minutes=60,
            ),
            BuiltinProgram(
                program=2,
                name="Program C",
                configured=False,
                frequency="custom",
                days_of_week=[],
                interval_days=None,
                starts=[],
                zone_durations=[],
                total_minutes=0,
            ),
        ]
