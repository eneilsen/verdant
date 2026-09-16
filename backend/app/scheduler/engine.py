"""The scheduler: fires schedules on time, runs their zones one at a time.

Two cooperating asyncio tasks:
  * `_tick_loop`   — wakes up periodically, checks every enabled Schedule
                     against `rules.schedule_should_fire_today` + start_time,
                     and on a match enqueues its zones (in order).
  * `_consumer_loop` — pulls one queued zone at a time and runs it to
                     completion before starting the next. This is *the*
                     mechanism that gives us unlimited schedules on hardware
                     that only runs one zone at a time: Verdant owns the
                     queue: the controller just does what it's told.

A manual start (via ControllerManager.start_zone, called directly by the
control API) preempts whatever is running. The consumer notices — its wait
loop simply watches for the active zone to change — and moves on to the next
queued item, so a manual override never gets stuck waiting for a zone it
didn't start.
"""

from __future__ import annotations

import asyncio
import contextlib
import logging
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from sqlmodel import Session, select

from app.core.db import engine as db_engine
from app.models import RunEvent, RunSource, RunStatus, Schedule, ScheduleZone, Zone
from app.rainbird.client import ControllerError
from app.scheduler.rules import compute_next_run, schedule_should_fire_today, scale_minutes
from app.services.controller_manager import ControllerManager
from app.services.settings_service import get_effective

_LOGGER = logging.getLogger(__name__)

TICK_SECONDS = 20
CONSUMER_POLL_SECONDS = 5
# If the app was down when a schedule should have fired, don't fire it hours
# late once it comes back — skip today's run instead.
_LATE_FIRE_GRACE = timedelta(minutes=10)


@dataclass(frozen=True)
class QueueItem:
    schedule_id: int
    schedule_name: str
    zone_number: int
    zone_name: str
    minutes: int


class SchedulerEngine:
    def __init__(self, manager: ControllerManager) -> None:
        self._manager = manager
        self._queue: asyncio.Queue[QueueItem] = asyncio.Queue()
        self._pending: list[QueueItem] = []  # mirror of _queue, for snapshots
        self._current: QueueItem | None = None
        self._last_fired: dict[int, date] = {}
        self._tick_task: asyncio.Task | None = None
        self._consumer_task: asyncio.Task | None = None

    async def start(self) -> None:
        self._tick_task = asyncio.create_task(self._tick_loop(), name="verdant-sched-tick")
        self._consumer_task = asyncio.create_task(
            self._consumer_loop(), name="verdant-sched-consumer"
        )

    async def stop(self) -> None:
        for task in (self._tick_task, self._consumer_task):
            if task is not None:
                task.cancel()
        for task in (self._tick_task, self._consumer_task):
            if task is not None:
                with contextlib.suppress(asyncio.CancelledError):
                    await task

    def _tz(self) -> ZoneInfo:
        try:
            return ZoneInfo(get_effective().timezone)
        except ZoneInfoNotFoundError:
            return ZoneInfo("UTC")

    # -- firing schedules on time --------------------------------------------

    async def _tick_loop(self) -> None:
        while True:
            try:
                await self._check_schedules()
            except Exception:
                _LOGGER.exception("scheduler tick failed")
            await asyncio.sleep(TICK_SECONDS)

    async def _check_schedules(self) -> None:
        now_local = datetime.now(self._tz())
        with Session(db_engine) as session:
            schedules = session.exec(select(Schedule).where(Schedule.enabled == True)).all()  # noqa: E712

        for sched in schedules:
            if self._last_fired.get(sched.id) == now_local.date():
                continue
            if not schedule_should_fire_today(sched, now_local.date()):
                continue
            start_dt = datetime.combine(now_local.date(), sched.start_time, tzinfo=self._tz())
            if now_local < start_dt:
                continue
            self._last_fired[sched.id] = now_local.date()
            if now_local - start_dt > _LATE_FIRE_GRACE:
                _LOGGER.warning("Schedule %s missed its window; skipping today", sched.id)
                continue
            await self._fire(sched)

    async def _fire(self, schedule: Schedule, *, ignore_rain: bool = False) -> None:
        """Enqueue a schedule's zones now (or log them SKIPPED if raining)."""
        skip_rain = False
        if not ignore_rain and schedule.skip_if_rain:
            skip_rain = await self._is_rain_active()

        with Session(db_engine) as session:
            sched = session.get(Schedule, schedule.id)
            if sched is None or not sched.enabled:
                return
            rows = session.exec(
                select(ScheduleZone, Zone)
                .join(Zone, Zone.id == ScheduleZone.zone_id)
                .where(ScheduleZone.schedule_id == sched.id)
                .order_by(ScheduleZone.order_index)
            ).all()
            for sz, zone in rows:
                minutes = scale_minutes(sz.duration_minutes, sched.seasonal_adjust_pct)
                if minutes <= 0:
                    continue
                if skip_rain:
                    now = datetime.now(timezone.utc)
                    session.add(
                        RunEvent(
                            zone_id=zone.id,
                            schedule_id=sched.id,
                            source=RunSource.SCHEDULED,
                            status=RunStatus.SKIPPED,
                            requested_minutes=minutes,
                            started_at=now,
                            ended_at=now,
                            gallons_estimate=0.0,
                        )
                    )
                    continue
                self._enqueue(
                    QueueItem(sched.id, sched.name, zone.number, zone.name or f"Zone {zone.number}", minutes)
                )
            session.commit()
        if skip_rain:
            _LOGGER.info("Schedule %s skipped: rain sensor/delay active", schedule.id)

    async def _is_rain_active(self) -> bool:
        status = await self._manager.refresh_status()
        return bool(status and (status.rain_sensor_active or status.rain_delay_days > 0))

    # -- the run queue --------------------------------------------------------

    def _enqueue(self, item: QueueItem) -> None:
        self._pending.append(item)
        self._queue.put_nowait(item)

    def clear_queue(self) -> None:
        self._pending.clear()
        while True:
            try:
                self._queue.get_nowait()
            except asyncio.QueueEmpty:
                break

    async def stop_all(self) -> None:
        """Clear anything queued and stop whatever is running right now."""
        self.clear_queue()
        await self._manager.stop_all()

    async def _consumer_loop(self) -> None:
        while True:
            item = await self._queue.get()
            if self._pending and self._pending[0] == item:
                self._pending.pop(0)
            self._current = item
            try:
                await self._run_item(item)
            except Exception:
                _LOGGER.exception("scheduled run failed: %r", item)
            finally:
                self._current = None

    async def _run_item(self, item: QueueItem) -> None:
        try:
            await self._manager.start_zone(
                item.zone_number, item.minutes,
                source=RunSource.SCHEDULED, schedule_id=item.schedule_id,
            )
        except ControllerError as err:
            _LOGGER.warning("Could not start scheduled zone %s: %s", item.zone_number, err)
            return

        loop = asyncio.get_event_loop()
        # Failsafe deadline in case device state gets stuck "irrigating" — the
        # normal exit is the zone naturally finishing (device auto-stops it).
        deadline = loop.time() + item.minutes * 60 + 60
        while loop.time() < deadline:
            await asyncio.sleep(CONSUMER_POLL_SECONDS)
            status = await self._manager.refresh_status()
            if status is None:
                continue
            if not status.is_irrigating or status.active_zone != item.zone_number:
                return  # finished naturally, or preempted by a manual/other run
        await self._manager.stop_all()

    # -- public control / introspection --------------------------------------

    async def run_now(self, schedule_id: int, *, ignore_rain: bool = False) -> bool:
        with Session(db_engine) as session:
            sched = session.get(Schedule, schedule_id)
        if sched is None:
            return False
        await self._fire(sched, ignore_rain=ignore_rain)
        return True

    def queue_snapshot(self) -> list[dict]:
        out: list[dict] = []
        if self._current is not None:
            out.append({**self._current.__dict__, "status": "running"})
        out.extend({**item.__dict__, "status": "queued"} for item in self._pending)
        return out


# Module-level singleton, created in the app lifespan (mirrors controller_manager).
_scheduler: SchedulerEngine | None = None


def get_scheduler() -> SchedulerEngine:
    if _scheduler is None:
        raise RuntimeError("SchedulerEngine not initialized")
    return _scheduler


def init_scheduler(manager: ControllerManager) -> SchedulerEngine:
    global _scheduler
    _scheduler = SchedulerEngine(manager)
    return _scheduler
