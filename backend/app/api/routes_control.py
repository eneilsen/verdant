"""Manual zone control."""

from __future__ import annotations

from fastapi import APIRouter, HTTPException

from app.api.schemas import StartZoneRequest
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
