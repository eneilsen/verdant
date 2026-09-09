"""In-memory fake controller for demo / development without hardware.

Mimics the subset of RainbirdClient the ControllerManager uses, so the whole
app works end-to-end (start a zone, watch it count down, stop it) before the
real ESP-TM2 is wired up. Enable with DEMO_MODE=true.
"""

from __future__ import annotations

import time

from app.rainbird.client import ControllerInfo, ControllerStatus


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
