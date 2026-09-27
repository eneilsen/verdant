"""Schedule CRUD, run-now, and the live run-queue.

Unlimited schedules live entirely in our DB (never on the controller). Each
schedule owns an ordered list of (zone, duration) pairs; the scheduler engine
fires it on time and runs those zones one at a time through the run-queue.
"""

from __future__ import annotations

from datetime import datetime
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import Session, select

from app.api.schemas import (
    BuiltinImportResult,
    QueueItemRead,
    ScheduleCreate,
    ScheduleRead,
    ScheduleUpdate,
    ScheduleZoneIn,
    ScheduleZoneRead,
)
from app.core.db import get_session
from app.models import Schedule, ScheduleFrequency, ScheduleZone, Zone
from app.rainbird.client import BuiltinProgram, ControllerError
from app.scheduler.engine import get_scheduler
from app.scheduler.rules import compute_next_run, days_to_mask, mask_to_days
from app.services.controller_manager import get_manager
from app.services.settings_service import get_effective
from app.services.usage import estimate_run_gallons

router = APIRouter(prefix="/api/schedules", tags=["schedules"])


def _parse_time(raw: str):
    try:
        return datetime.strptime(raw.strip(), "%H:%M").time()
    except ValueError as err:
        raise HTTPException(status_code=400, detail=f"Invalid time '{raw}', expected HH:MM") from err


def _parse_date(raw: str) -> datetime:
    try:
        return datetime.strptime(raw.strip(), "%Y-%m-%d")
    except ValueError as err:
        raise HTTPException(status_code=400, detail=f"Invalid date '{raw}', expected YYYY-MM-DD") from err


def _tz() -> ZoneInfo:
    try:
        return ZoneInfo(get_effective().timezone)
    except ZoneInfoNotFoundError:
        return ZoneInfo("UTC")


def _validate_frequency_fields(sched: Schedule) -> None:
    if sched.frequency == ScheduleFrequency.DAYS_OF_WEEK and sched.days_mask == 0:
        raise HTTPException(status_code=400, detail="Select at least one day of the week")
    if sched.frequency == ScheduleFrequency.INTERVAL and (
        not sched.interval_days or not sched.anchor_date
    ):
        raise HTTPException(
            status_code=400, detail="Interval schedules need interval_days and anchor_date"
        )


def _zone_by_number(session: Session, number: int) -> Zone:
    zone = session.exec(select(Zone).where(Zone.number == number)).first()
    if zone is None:
        raise HTTPException(status_code=404, detail=f"Zone {number} not found")
    return zone


def _replace_zones(session: Session, schedule_id: int, zones_in: list[ScheduleZoneIn]) -> None:
    for row in session.exec(
        select(ScheduleZone).where(ScheduleZone.schedule_id == schedule_id)
    ).all():
        session.delete(row)
    session.flush()
    for i, z in enumerate(zones_in):
        zone = _zone_by_number(session, z.zone_number)
        session.add(
            ScheduleZone(
                schedule_id=schedule_id,
                zone_id=zone.id,
                duration_minutes=z.duration_minutes,
                order_index=i,
            )
        )


def _to_read(session: Session, sched: Schedule) -> ScheduleRead:
    rows = session.exec(
        select(ScheduleZone, Zone)
        .join(Zone, Zone.id == ScheduleZone.zone_id)
        .where(ScheduleZone.schedule_id == sched.id)
        .order_by(ScheduleZone.order_index)
    ).all()
    zones = [
        ScheduleZoneRead(
            zone_number=zone.number,
            zone_name=zone.name or f"Zone {zone.number}",
            duration_minutes=sz.duration_minutes,
            order_index=sz.order_index,
        )
        for sz, zone in rows
    ]
    gallons = sum(estimate_run_gallons(zone, sz.duration_minutes) for sz, zone in rows)
    next_run = compute_next_run(sched, datetime.now(_tz()))
    return ScheduleRead(
        id=sched.id,
        name=sched.name,
        enabled=sched.enabled,
        start_time=sched.start_time.strftime("%H:%M"),
        frequency=sched.frequency,
        days=mask_to_days(sched.days_mask),
        interval_days=sched.interval_days,
        anchor_date=sched.anchor_date.strftime("%Y-%m-%d") if sched.anchor_date else None,
        seasonal_adjust_pct=sched.seasonal_adjust_pct,
        skip_if_rain=sched.skip_if_rain,
        zones=zones,
        total_minutes=sum(z.duration_minutes for z in zones),
        estimated_gallons=round(gallons, 1) if gallons else None,
        next_run=next_run.isoformat() if next_run else None,
    )


@router.get("", response_model=list[ScheduleRead])
def list_schedules(session: Session = Depends(get_session)) -> list[ScheduleRead]:
    scheds = session.exec(select(Schedule).order_by(Schedule.start_time)).all()
    return [_to_read(session, s) for s in scheds]


@router.get("/queue", response_model=list[QueueItemRead])
def get_queue() -> list[QueueItemRead]:
    return [QueueItemRead(**item) for item in get_scheduler().queue_snapshot()]


@router.post("", response_model=ScheduleRead)
def create_schedule(body: ScheduleCreate, session: Session = Depends(get_session)) -> ScheduleRead:
    if not body.zones:
        raise HTTPException(status_code=400, detail="Schedule needs at least one zone")

    sched = Schedule(
        name=body.name,
        enabled=body.enabled,
        start_time=_parse_time(body.start_time),
        frequency=body.frequency,
        days_mask=days_to_mask(body.days),
        interval_days=body.interval_days,
        anchor_date=_parse_date(body.anchor_date) if body.anchor_date else None,
        seasonal_adjust_pct=body.seasonal_adjust_pct,
        skip_if_rain=body.skip_if_rain,
    )
    _validate_frequency_fields(sched)

    session.add(sched)
    session.commit()
    session.refresh(sched)
    _replace_zones(session, sched.id, body.zones)
    session.commit()
    session.refresh(sched)
    return _to_read(session, sched)


def _map_builtin_frequency(
    p: BuiltinProgram,
) -> tuple[ScheduleFrequency, list[str], int | None, str | None]:
    """Map a controller program's frequency to Verdant's own schedule fields."""
    if p.frequency == "cyclic":
        anchor = datetime.now(_tz()).strftime("%Y-%m-%d")
        return ScheduleFrequency.INTERVAL, [], p.interval_days or 1, anchor
    if p.frequency == "odd":
        return ScheduleFrequency.ODD, [], None, None
    if p.frequency == "even":
        return ScheduleFrequency.EVEN, [], None, None
    return ScheduleFrequency.DAYS_OF_WEEK, p.days_of_week, None, None


@router.post("/import-builtin", response_model=BuiltinImportResult)
async def import_builtin_schedule(session: Session = Depends(get_session)) -> BuiltinImportResult:
    """Copy the controller's own Programs A/B/C into Verdant schedules.

    Imported schedules are created disabled: the controller keeps running its
    on-board programs independently of Verdant, so enabling both at once
    would double-water. A program with multiple start times becomes one
    Verdant schedule per start time (each runs the full zone sequence), since
    Verdant schedules only have a single start time.
    """
    try:
        programs = await get_manager().read_builtin_schedule()
    except ControllerError as err:
        raise HTTPException(status_code=503, detail=str(err)) from err

    known_zones = {z.number for z in session.exec(select(Zone)).all()}
    created: list[ScheduleRead] = []
    skipped: list[str] = []

    for p in programs:
        if not p.configured:
            continue
        zones_in = [
            ScheduleZoneIn(zone_number=zd.zone, duration_minutes=zd.minutes)
            for zd in p.zone_durations
            if zd.zone in known_zones and zd.minutes >= 1
        ]
        frequency, days, interval_days, anchor_date = _map_builtin_frequency(p)
        for start in p.starts:
            suffix = f" ({start})" if len(p.starts) > 1 else ""
            body = ScheduleCreate(
                name=f"{p.name} (imported){suffix}",
                enabled=False,
                start_time=start,
                frequency=frequency,
                days=days,
                interval_days=interval_days,
                anchor_date=anchor_date,
                seasonal_adjust_pct=100,
                skip_if_rain=True,
                zones=zones_in,
            )
            try:
                created.append(create_schedule(body, session))
            except HTTPException as err:
                skipped.append(f"{p.name}{suffix}: {err.detail}")

    return BuiltinImportResult(created=created, skipped=skipped)


@router.patch("/{schedule_id}", response_model=ScheduleRead)
def update_schedule(
    schedule_id: int, body: ScheduleUpdate, session: Session = Depends(get_session)
) -> ScheduleRead:
    sched = session.get(Schedule, schedule_id)
    if sched is None:
        raise HTTPException(status_code=404, detail="Schedule not found")

    data = body.model_dump(exclude_unset=True)
    zones_in = data.pop("zones", None)
    days_in = data.pop("days", None)
    if "start_time" in data:
        data["start_time"] = _parse_time(data["start_time"])
    if "anchor_date" in data:
        data["anchor_date"] = _parse_date(data["anchor_date"]) if data["anchor_date"] else None
    for key, value in data.items():
        setattr(sched, key, value)
    if days_in is not None:
        sched.days_mask = days_to_mask(days_in)

    _validate_frequency_fields(sched)
    session.add(sched)
    session.commit()

    if zones_in is not None:
        _replace_zones(session, sched.id, [ScheduleZoneIn(**z) for z in zones_in])
        session.commit()

    session.refresh(sched)
    return _to_read(session, sched)


@router.delete("/{schedule_id}")
def delete_schedule(schedule_id: int, session: Session = Depends(get_session)) -> dict:
    sched = session.get(Schedule, schedule_id)
    if sched is None:
        raise HTTPException(status_code=404, detail="Schedule not found")
    for row in session.exec(
        select(ScheduleZone).where(ScheduleZone.schedule_id == schedule_id)
    ).all():
        session.delete(row)
    session.delete(sched)
    session.commit()
    return {"ok": True}


@router.post("/{schedule_id}/run_now")
async def run_now(schedule_id: int) -> dict:
    ok = await get_scheduler().run_now(schedule_id)
    if not ok:
        raise HTTPException(status_code=404, detail="Schedule not found")
    return {"ok": True}
