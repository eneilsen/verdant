"""Per-tree/line drip-segment builder for a zone's flow rate.

Lets a drip zone's GPH be built up from named line items (a tree's loop, a
single emitter, etc.) instead of one manually-computed number, so adding a
tree later is just another row rather than redoing the arithmetic.
"""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import Session, select

from app.api.schemas import DripSegmentIn, DripSegmentRead, DripSegmentsResponse
from app.core.db import get_session
from app.models import DripSegment, Zone

router = APIRouter(prefix="/api/zones", tags=["zones"])


def _zone_by_number(session: Session, number: int) -> Zone:
    zone = session.exec(select(Zone).where(Zone.number == number)).first()
    if zone is None:
        raise HTTPException(status_code=404, detail=f"Zone {number} not found")
    return zone


def _to_read(seg: DripSegment) -> DripSegmentRead:
    return DripSegmentRead(
        id=seg.id,
        label=seg.label,
        emitter_gph=seg.emitter_gph,
        emitter_count=seg.emitter_count,
        order_index=seg.order_index,
        subtotal_gph=round(seg.emitter_gph * seg.emitter_count, 2),
    )


def _response(session: Session, zone: Zone) -> DripSegmentsResponse:
    rows = session.exec(
        select(DripSegment)
        .where(DripSegment.zone_id == zone.id)
        .order_by(DripSegment.order_index)
    ).all()
    total = round(sum(r.emitter_gph * r.emitter_count for r in rows), 2)
    return DripSegmentsResponse(segments=[_to_read(r) for r in rows], total_gph=total)


@router.get("/{number}/drip-segments", response_model=DripSegmentsResponse)
def get_drip_segments(number: int, session: Session = Depends(get_session)) -> DripSegmentsResponse:
    zone = _zone_by_number(session, number)
    return _response(session, zone)


@router.put("/{number}/drip-segments", response_model=DripSegmentsResponse)
def set_drip_segments(
    number: int, segments: list[DripSegmentIn], session: Session = Depends(get_session)
) -> DripSegmentsResponse:
    """Replace all of a zone's drip segments and recompute its total GPH.

    An empty list clears the segments and leaves `zone_total_gph` alone (the
    user can still set a single manual number in that case).
    """
    zone = _zone_by_number(session, number)

    for row in session.exec(select(DripSegment).where(DripSegment.zone_id == zone.id)).all():
        session.delete(row)
    session.flush()

    for i, s in enumerate(segments):
        session.add(
            DripSegment(
                zone_id=zone.id,
                label=s.label,
                emitter_gph=s.emitter_gph,
                emitter_count=s.emitter_count,
                order_index=i,
            )
        )

    if segments:
        zone.zone_total_gph = round(sum(s.emitter_gph * s.emitter_count for s in segments), 2)
        session.add(zone)

    session.commit()
    session.refresh(zone)
    return _response(session, zone)
