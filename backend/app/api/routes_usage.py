"""Water-usage dashboard: aggregated estimates + utility-bill calibration.

Calibration is intentionally global, not per-zone: a home water meter
measures total household usage, so there's no way to know from one number
which zone's estimate was "more wrong". Fitting a single correction factor
from (metered / raw-estimated) and applying it to every zone is the only
statistically honest thing to do with a single meter.
"""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, Depends, HTTPException
from sqlmodel import Session, select

from app.api.schemas import (
    CalibrationResultRead,
    DayUsageRead,
    UsageSummaryRead,
    UtilityBillCreate,
    UtilityBillRead,
    ZoneUsageRead,
)
from app.core.db import get_session
from app.models import UtilityBill, Zone
from app.services import analytics
from app.services.settings_service import get_effective
from app.services.usage import fit_calibration_factor

router = APIRouter(prefix="/api/usage", tags=["usage"])


def _tz() -> ZoneInfo:
    try:
        return ZoneInfo(get_effective().timezone)
    except ZoneInfoNotFoundError:
        return ZoneInfo("UTC")


def _parse_local_midnight(raw: str) -> datetime:
    """Local midnight for a "YYYY-MM-DD" string, converted to UTC."""
    try:
        d = datetime.strptime(raw.strip(), "%Y-%m-%d")
    except ValueError as err:
        raise HTTPException(
            status_code=400, detail=f"Invalid date '{raw}', expected YYYY-MM-DD"
        ) from err
    return d.replace(tzinfo=_tz()).astimezone(timezone.utc)


@router.get("/summary", response_model=UsageSummaryRead)
def get_summary(days: int = 30, session: Session = Depends(get_session)) -> UsageSummaryRead:
    days = max(1, min(days, 365))
    end = datetime.now(timezone.utc)
    start = end - timedelta(days=days)
    s = analytics.usage_summary(session, start, end, _tz())
    return UsageSummaryRead(
        start=s.start.isoformat(),
        end=s.end.isoformat(),
        total_gallons=s.total_gallons,
        by_zone=[
            ZoneUsageRead(
                zone_number=z.zone_number, zone_name=z.zone_name,
                gallons=z.gallons, minutes=z.minutes, run_count=z.run_count,
            )
            for z in s.by_zone
        ],
        by_day=[DayUsageRead(day=d.day.isoformat(), gallons=d.gallons) for d in s.by_day],
    )


def _bill_to_read(session: Session, bill: UtilityBill) -> UtilityBillRead:
    raw_total, _ = analytics.raw_estimate_total(session, bill.period_start, bill.period_end)
    # period_end is stored as the EXCLUSIVE boundary (one day past what the
    # user typed); shift back for display.
    display_end = bill.period_end - timedelta(days=1)
    tz = _tz()
    return UtilityBillRead(
        id=bill.id,
        period_start=bill.period_start.astimezone(tz).strftime("%Y-%m-%d"),
        period_end=display_end.astimezone(tz).strftime("%Y-%m-%d"),
        gallons=bill.gallons,
        cost=bill.cost,
        notes=bill.notes,
        estimated_gallons=round(raw_total, 1) if raw_total else None,
    )


@router.get("/bills", response_model=list[UtilityBillRead])
def list_bills(session: Session = Depends(get_session)) -> list[UtilityBillRead]:
    bills = session.exec(select(UtilityBill).order_by(UtilityBill.period_start.desc())).all()
    return [_bill_to_read(session, b) for b in bills]


@router.post("/bills", response_model=UtilityBillRead)
def create_bill(
    body: UtilityBillCreate, session: Session = Depends(get_session)
) -> UtilityBillRead:
    start = _parse_local_midnight(body.period_start)
    end_exclusive = _parse_local_midnight(body.period_end) + timedelta(days=1)
    if end_exclusive <= start:
        raise HTTPException(status_code=400, detail="period_end must be on/after period_start")
    bill = UtilityBill(
        period_start=start, period_end=end_exclusive,
        gallons=body.gallons, cost=body.cost, notes=body.notes,
    )
    session.add(bill)
    session.commit()
    session.refresh(bill)
    return _bill_to_read(session, bill)


@router.delete("/bills/{bill_id}")
def delete_bill(bill_id: int, session: Session = Depends(get_session)) -> dict:
    bill = session.get(UtilityBill, bill_id)
    if bill is None:
        raise HTTPException(status_code=404, detail="Bill not found")
    session.delete(bill)
    session.commit()
    return {"ok": True}


@router.post("/bills/{bill_id}/calibrate", response_model=CalibrationResultRead)
def calibrate(bill_id: int, session: Session = Depends(get_session)) -> CalibrationResultRead:
    bill = session.get(UtilityBill, bill_id)
    if bill is None:
        raise HTTPException(status_code=404, detail="Bill not found")

    raw_total, sample_runs = analytics.raw_estimate_total(
        session, bill.period_start, bill.period_end
    )
    if sample_runs == 0:
        raise HTTPException(
            status_code=400, detail="No logged runs in this bill's period to calibrate from"
        )

    result = fit_calibration_factor(bill.gallons, raw_total, sample_runs)

    zones = session.exec(select(Zone)).all()
    for zone in zones:
        zone.calibration_factor = round(result.factor, 4)
        session.add(zone)
    session.commit()

    return CalibrationResultRead(
        bill_id=bill.id,
        metered_gallons=result.metered_gallons,
        estimated_gallons=result.estimated_gallons,
        factor=round(result.factor, 4),
        sample_runs=result.sample_runs,
        zones_updated=len(zones),
    )
