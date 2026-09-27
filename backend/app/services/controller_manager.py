"""Owns the single controller connection and mediates all access to it.

Responsibilities:
  * Connect (lazily, tolerant of a missing/unreachable controller so the app
    still boots for configuration).
  * Serve a consolidated live status for the UI.
  * Manual start/stop, enforcing the controller's one-zone-at-a-time rule at the
    app level (stop the current run before starting a new one).
  * Log every actual run as a RunEvent and reconcile it to COMPLETED/ABORTED by
    polling the controller.

Phase 2's scheduler will drive start/stop through this same manager so run
logging and the one-zone rule stay in one place.
"""

from __future__ import annotations

import logging
from datetime import datetime, timezone

from sqlmodel import Session, select

from app.core.config import Settings
from app.core.db import engine
from app.models import RunEvent, RunSource, RunStatus, Zone
from app.rainbird.client import (
    ControllerAuthError,
    ControllerError,
    ControllerInfo,
    ControllerStatus,
    RainbirdClient,
)
from app.services.settings_service import get_effective
from app.services.usage import estimate_run_gallons_raw

_LOGGER = logging.getLogger(__name__)


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class ControllerManager:
    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._client: RainbirdClient | None = None
        self._info: ControllerInfo | None = None
        self._last_status: ControllerStatus | None = None
        self._last_error: str | None = None

    @property
    def is_configured(self) -> bool:
        cfg = get_effective()
        return cfg.demo_mode or bool(cfg.controller_host and cfg.controller_password)

    @property
    def is_connected(self) -> bool:
        return self._client is not None and self._info is not None

    async def connect(self) -> None:
        """Attempt to connect. Never raises — records error instead."""
        cfg = get_effective()
        if cfg.demo_mode:
            from app.rainbird.fake import FakeController

            client = FakeController()
            self._info = await client.connect()
            self._client = client  # type: ignore[assignment]  # duck-typed
            self._last_error = None
            _LOGGER.info("Controller connected: %s (DEMO MODE)", self._info.model_name)
            return
        if not (cfg.controller_host and cfg.controller_password):
            self._client = None
            self._info = None
            self._last_error = "Controller host/password not configured"
            return
        client = RainbirdClient(cfg.controller_host, cfg.controller_password)
        try:
            self._info = await client.connect()
            self._client = client
            self._last_error = None
            _LOGGER.info("Controller connected: %s", self._info.model_name)
        except ControllerError as err:
            self._last_error = str(err)
            self._client = None
            self._info = None
            _LOGGER.warning("Controller connect failed: %s", err)

    async def close(self) -> None:
        if self._client is not None:
            await self._client.close()
        self._client = None

    async def reconnect(self) -> None:
        """Drop the current connection and reconnect with the latest config."""
        await self.close()
        self._info = None
        self._last_status = None
        await self.connect()

    async def test_connection(self, host: str, password: str) -> dict:
        """Try given credentials without disturbing the live connection."""
        client = RainbirdClient(host, password)
        try:
            info = await client.connect()
            zones = await client.available_zones()
            return {
                "ok": True,
                "model": info.model_name,
                "max_zones": info.max_zones,
                "programs": info.max_programs,
                "zones": zones,
            }
        except ControllerAuthError:
            return {"ok": False, "error": "Password rejected by the controller (403)."}
        except ControllerError as err:
            return {"ok": False, "error": str(err)}
        finally:
            await client.close()

    async def _require_client(self) -> RainbirdClient:
        if self._client is None:
            await self.connect()
        if self._client is None:
            raise ControllerError(self._last_error or "Controller unavailable")
        return self._client

    # -- status -------------------------------------------------------------

    async def refresh_status(self) -> ControllerStatus | None:
        try:
            client = await self._require_client()
            self._last_status = await client.status()
            self._last_error = None
        except ControllerError as err:
            self._last_error = str(err)
            self._last_status = None
        return self._last_status

    def status_snapshot(self) -> dict:
        """Cheap, non-blocking view for the API (uses last poll)."""
        s = self._last_status
        remaining = s.remaining_seconds if s else 0
        # This firmware doesn't report remaining time; derive it from our own
        # run log so the UI can show a real countdown for runs we started.
        if s and s.is_irrigating and s.active_zone and remaining == 0:
            remaining = self._derive_remaining_seconds(s.active_zone)
        return {
            "configured": self.is_configured,
            "connected": self.is_connected,
            "demo_mode": get_effective().demo_mode,
            "error": self._last_error,
            "model": self._info.model_name if self._info else None,
            "max_zones": self._info.max_zones if self._info else None,
            "is_irrigating": s.is_irrigating if s else False,
            "active_zone": s.active_zone if s else None,
            "remaining_seconds": remaining,
            "rain_sensor_active": s.rain_sensor_active if s else False,
            "rain_delay_days": s.rain_delay_days if s else 0,
        }

    def _derive_remaining_seconds(self, active_zone_number: int) -> int:
        """Remaining seconds for the active zone, from the open RunEvent."""
        with Session(engine) as session:
            zone = session.exec(
                select(Zone).where(Zone.number == active_zone_number)
            ).first()
            zone_id = zone.id if zone else active_zone_number
            run = session.exec(
                select(RunEvent)
                .where(RunEvent.zone_id == zone_id)
                .where(RunEvent.status == RunStatus.RUNNING)
                .order_by(RunEvent.started_at.desc())
            ).first()
        if run is None:
            return 0
        started = run.started_at
        if started.tzinfo is None:
            started = started.replace(tzinfo=timezone.utc)
        elapsed = (_utcnow() - started).total_seconds()
        return max(0, int(run.requested_minutes * 60 - elapsed))

    # -- control ------------------------------------------------------------

    async def start_zone(
        self, zone_number: int, minutes: int, source: RunSource = RunSource.MANUAL,
        schedule_id: int | None = None,
    ) -> RunEvent:
        client = await self._require_client()

        # Enforce one-zone-at-a-time: stop anything running and close its log.
        await self._stop_and_close(client, reason=RunStatus.ABORTED)

        await client.start_zone(zone_number, minutes)

        with Session(engine) as session:
            zone = session.exec(select(Zone).where(Zone.number == zone_number)).first()
            run = RunEvent(
                zone_id=zone.id if zone else zone_number,
                schedule_id=schedule_id,
                source=source,
                status=RunStatus.RUNNING,
                requested_minutes=minutes,
                started_at=_utcnow(),
            )
            session.add(run)
            session.commit()
            session.refresh(run)
        await self.refresh_status()
        return run

    async def stop_all(self) -> None:
        client = await self._require_client()
        await self._stop_and_close(client, reason=RunStatus.ABORTED)
        await self.refresh_status()

    async def _stop_and_close(self, client: RainbirdClient, reason: RunStatus) -> None:
        await client.stop_all()
        self._close_open_runs(reason)

    # -- run-history reconciliation ----------------------------------------

    def _close_open_runs(self, status: RunStatus) -> None:
        """Close any RUNNING RunEvents, computing actuals + gallons."""
        now = _utcnow()
        with Session(engine) as session:
            open_runs = session.exec(
                select(RunEvent).where(RunEvent.status == RunStatus.RUNNING)
            ).all()
            for run in open_runs:
                started = run.started_at
                if started.tzinfo is None:
                    started = started.replace(tzinfo=timezone.utc)
                actual_s = max(0, int((now - started).total_seconds()))
                ran_full = actual_s >= run.requested_minutes * 60 - 5
                run.actual_seconds = actual_s
                run.ended_at = now
                run.status = RunStatus.COMPLETED if ran_full else status
                zone = session.get(Zone, run.zone_id)
                if zone is not None:
                    # Store the RAW estimate -- calibration is applied at
                    # aggregation time (see services/analytics.py), so a
                    # future recalibration reinterprets this run too.
                    run.gallons_estimate = estimate_run_gallons_raw(zone, actual_s / 60.0)
                session.add(run)
            session.commit()

    async def read_builtin_schedule(self):
        """Read the controller's own Program A/B/C schedule (local, read-only)."""
        client = await self._require_client()
        return await client.read_builtin_schedule()

    async def poll_once(self) -> None:
        """Called on the poll loop: refresh status and auto-close finished runs."""
        status = await self.refresh_status()
        if status is not None and not status.is_irrigating:
            # Controller idle but we may still have a RUNNING log -> close it.
            self._close_open_runs(RunStatus.COMPLETED)


# Module-level singleton, created in the app lifespan.
_manager: ControllerManager | None = None


def get_manager() -> ControllerManager:
    if _manager is None:
        raise RuntimeError("ControllerManager not initialized")
    return _manager


def init_manager(settings: Settings) -> ControllerManager:
    global _manager
    _manager = ControllerManager(settings)
    return _manager
