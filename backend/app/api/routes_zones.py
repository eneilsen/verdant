"""Zone listing, configuration, and one-time sync from the controller."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import Session, select

from app.api.schemas import ZoneReadout, ZoneUpdate
from app.core.db import get_session
from app.core.irrigation_defaults import ZONE_TYPE_DEFAULTS, ZoneType
from app.models import Zone
from app.rainbird.client import ControllerError
from app.services.controller_manager import get_manager
from app.services.usage import resolve_flow_gpm

router = APIRouter(prefix="/api/zones", tags=["zones"])


def _to_readout(zone: Zone) -> ZoneReadout:
    return ZoneReadout(
        id=zone.id,
        number=zone.number,
        name=zone.name or f"Zone {zone.number}",
        zone_type=zone.zone_type,
        enabled=zone.enabled,
        head_count=zone.head_count,
        per_head_gpm=zone.per_head_gpm,
        zone_total_gph=zone.zone_total_gph,
        flow_gpm_override=zone.flow_gpm_override,
        resolved_flow_gpm=round(resolve_flow_gpm(zone), 2),
        calibration_factor=zone.calibration_factor,
        notes=zone.notes,
    )


@router.get("", response_model=list[ZoneReadout])
def list_zones(session: Session = Depends(get_session)) -> list[ZoneReadout]:
    zones = session.exec(select(Zone).order_by(Zone.number)).all()
    return [_to_readout(z) for z in zones]


@router.post("/sync", response_model=list[ZoneReadout])
async def sync_zones(session: Session = Depends(get_session)) -> list[ZoneReadout]:
    """Create Zone rows for every station the controller reports.

    Existing zones are left untouched (config preserved); only missing ones are
    added with type defaults.
    """
    manager = get_manager()
    try:
        client = await manager._require_client()
        available = await client.available_zones()
    except ControllerError as err:
        raise HTTPException(status_code=503, detail=str(err)) from err

    existing = {z.number for z in session.exec(select(Zone)).all()}
    for n in available:
        if n not in existing:
            d = ZONE_TYPE_DEFAULTS[ZoneType.UNKNOWN]
            session.add(
                Zone(
                    number=n,
                    name=f"Zone {n}",
                    zone_type=ZoneType.UNKNOWN,
                    head_count=d.default_head_count,
                    per_head_gpm=d.per_head_gpm,
                )
            )
    session.commit()
    zones = session.exec(select(Zone).order_by(Zone.number)).all()
    return [_to_readout(z) for z in zones]


@router.patch("/{number}", response_model=ZoneReadout)
def update_zone(
    number: int, update: ZoneUpdate, session: Session = Depends(get_session)
) -> ZoneReadout:
    zone = session.exec(select(Zone).where(Zone.number == number)).first()
    if zone is None:
        raise HTTPException(status_code=404, detail=f"Zone {number} not found")

    data = update.model_dump(exclude_unset=True)
    for key, value in data.items():
        setattr(zone, key, value)

    # When switching to a head-based type with no explicit values, seed defaults.
    if "zone_type" in data and zone.zone_type != ZoneType.DRIP:
        d = ZONE_TYPE_DEFAULTS[zone.zone_type]
        if zone.head_count is None:
            zone.head_count = d.default_head_count
        if zone.per_head_gpm is None:
            zone.per_head_gpm = d.per_head_gpm

    session.add(zone)
    session.commit()
    session.refresh(zone)
    return _to_readout(zone)
