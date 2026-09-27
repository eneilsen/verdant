"""Manual zone control."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException
from sqlmodel import Session, select

from app.api.schemas import (
    BuiltinProgramRead,
    BuiltinScheduleRead,
    BuiltinZoneDurationRead,
    StartZoneRequest,
)
from app.core.db import engine
from app.models import Zone
from app.rainbird.client import ControllerError
from app.scheduler.engine import get_scheduler
from app.services.controller_manager import get_manager

router = APIRouter(prefix="/api/control", tags=["control"])


@router.post("/start")
async def start_zone(req: StartZoneRequest) -> dict:
    """Manually run one zone. Stops any current run first (one zone at a time)."""
    try:
        run = await get_manager().start_zone(req.zone_number, req.minutes)
    except ControllerError as err:
        raise HTTPException(status_code=503, detail=str(err)) from err
    return {"ok": True, "run_id": run.id, "zone": req.zone_number, "minutes": req.minutes}


@router.post("/stop")
async def stop_all() -> dict:
    """Stop whatever is running AND clear any pending scheduled zones.

    A user hitting Stop means "stop watering", not "stop this zone, then
    proceed to the next one on the schedule" — so this also drains the
    scheduler's run-queue.
    """
    try:
        await get_scheduler().stop_all()
    except ControllerError as err:
        raise HTTPException(status_code=503, detail=str(err)) from err
    return {"ok": True}


@router.get("/builtin-schedule", response_model=BuiltinScheduleRead)
async def read_builtin_schedule() -> BuiltinScheduleRead:
    """Read the Program A/B/C schedule stored on the controller itself.

    Local-only (no Rain Bird cloud account needed) -- but a heavy, multi-step
    read, so this is only fetched on demand, never polled.
    """
    try:
        programs = await get_manager().read_builtin_schedule()
    except ControllerError as err:
        raise HTTPException(status_code=503, detail=str(err)) from err

    with Session(engine) as session:
        zone_names = {z.number: z.name for z in session.exec(select(Zone)).all()}

    return BuiltinScheduleRead(
        programs=[
            BuiltinProgramRead(
                program=p.program,
                name=p.name,
                configured=p.configured,
                frequency=p.frequency,
                days_of_week=p.days_of_week,
                interval_days=p.interval_days,
                starts=p.starts,
                zone_durations=[
                    BuiltinZoneDurationRead(
                        zone=zd.zone,
                        zone_name=zone_names.get(zd.zone, f"Zone {zd.zone}"),
                        minutes=zd.minutes,
                    )
                    for zd in p.zone_durations
                ],
                total_minutes=p.total_minutes,
            )
            for p in programs
        ],
        rain_delay_days=get_manager().status_snapshot()["rain_delay_days"],
    )
