"""Water-usage estimation and utility-bill calibration.

Flow resolution precedence for a zone:
    1. flow_gpm_override         (user typed an exact figure)
    2. zone_total_gph / 60       (drip zones)
    3. head_count * per_head_gpm (spray / rotor / bubbler)
    4. type default              (irrigation_defaults)

Estimated gallons for a run then = flow_gpm * minutes * calibration_factor.

Calibration: given a utility bill's metered gallons for a period and the sum of
our *estimated* (pre-calibration) gallons across all irrigation in that period,
we fit a single correction factor k = metered / estimated. Applied globally by
default; can be distributed per-zone proportionally when only one meter exists.
"""

from __future__ import annotations

from dataclasses import dataclass

from app.core.irrigation_defaults import ZoneType, default_flow_gpm, estimate_gallons
from app.models import Zone


def resolve_flow_gpm(zone: Zone) -> float:
    """Best available flow rate (GPM) for a zone, honoring user overrides."""
    if zone.flow_gpm_override is not None:
        return zone.flow_gpm_override
    # Drip is always rated by total GPH; never fall back to spray-head math.
    if zone.zone_type == ZoneType.DRIP:
        if zone.zone_total_gph is not None:
            return zone.zone_total_gph / 60.0
        return default_flow_gpm(ZoneType.DRIP)
    if zone.head_count is not None and zone.per_head_gpm is not None:
        return zone.head_count * zone.per_head_gpm
    return default_flow_gpm(zone.zone_type, zone.head_count)


def estimate_run_gallons_raw(zone: Zone, minutes: float) -> float:
    """Uncalibrated model estimate -- this is what gets STORED per RunEvent.

    Calibration is applied at read/aggregation time (see `effective_gallons`)
    rather than baked in here, so recalibrating against a new utility bill
    retroactively improves historical numbers too: the same systematic model
    error would have been present in the past, under the same physical setup.
    """
    return estimate_gallons(resolve_flow_gpm(zone), minutes)


def effective_gallons(raw_gallons: float, zone: Zone) -> float:
    """Reinterpret a previously-stored raw estimate under the zone's
    *current* calibration factor."""
    return raw_gallons * (zone.calibration_factor or 1.0)


def estimate_run_gallons(zone: Zone, minutes: float) -> float:
    """Calibrated estimate for a run -- for forward-looking previews (e.g. a
    schedule's projected usage). Historical runs should store the raw
    estimate and calibrate at read time instead; see `estimate_run_gallons_raw`.
    """
    return effective_gallons(estimate_run_gallons_raw(zone, minutes), zone)


@dataclass(frozen=True)
class CalibrationResult:
    metered_gallons: float
    estimated_gallons: float      # pre-calibration estimate over the period
    factor: float                 # metered / estimated
    sample_runs: int


def fit_calibration_factor(
    metered_gallons: float, estimated_gallons: float, sample_runs: int
) -> CalibrationResult:
    """Compute the global correction factor from one bill period.

    Guards against a zero/near-zero estimate (no logged runs) which would blow
    up the factor; in that case returns factor 1.0 and lets the caller warn.
    """
    if estimated_gallons <= 1e-6:
        factor = 1.0
    else:
        factor = metered_gallons / estimated_gallons
    return CalibrationResult(
        metered_gallons=metered_gallons,
        estimated_gallons=estimated_gallons,
        factor=factor,
        sample_runs=sample_runs,
    )
