"""Irrigation domain defaults and water-usage math.

All numbers here are *defaults* meant to be overridden per-zone by the user. They
encode common residential-design rules of thumb so a fresh install produces sane
estimates before the user has calibrated anything against a real water bill.

Sources of the rules of thumb (typical residential design):
  - Pop-up spray heads: many heads per zone, moderate flow each.
  - Gear-drive rotors: fewer heads per zone, higher flow each.
  - Drip (garden / orchard): rated by emitter flow in gallons-per-HOUR, not GPM.

Flow numbers vary widely with nozzle, pressure, and spacing, so treat these as a
starting point. The utility-bill calibration step (see services/usage.py) is what
makes the estimates trustworthy.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class ZoneType(str, Enum):
    """How a zone is watered. Drives default head count and flow math."""

    SPRAY = "spray"          # fixed pop-up spray heads
    ROTOR = "rotor"          # gear-drive / impact rotors
    DRIP = "drip"            # drip line / emitters (garden, orchard, beds)
    BUBBLER = "bubbler"      # bubblers (trees, large shrubs)
    UNKNOWN = "unknown"


@dataclass(frozen=True)
class ZoneTypeDefaults:
    """Per-zone-type starting values.

    For SPRAY/ROTOR/BUBBLER, flow is computed from head_count * per_head_gpm.
    For DRIP, per-head flow is meaningless; use zone_total_gph directly.
    """

    label: str
    default_head_count: int
    per_head_gpm: float | None       # gallons per MINUTE per head (spray/rotor/bubbler)
    default_zone_total_gph: float | None  # gallons per HOUR for the whole zone (drip)
    note: str


# Industry-standard-ish defaults. Conservative, mid-range values.
ZONE_TYPE_DEFAULTS: dict[ZoneType, ZoneTypeDefaults] = {
    ZoneType.SPRAY: ZoneTypeDefaults(
        label="Pop-up spray",
        default_head_count=8,
        per_head_gpm=2.0,
        default_zone_total_gph=None,
        note="Fixed spray heads. ~2 GPM/head is a mid-range nozzle at ~30 psi.",
    ),
    ZoneType.ROTOR: ZoneTypeDefaults(
        label="Rotor",
        default_head_count=5,
        per_head_gpm=2.5,
        default_zone_total_gph=None,
        note="Gear-drive rotors. Fewer heads, higher flow than spray.",
    ),
    ZoneType.DRIP: ZoneTypeDefaults(
        label="Drip (garden / orchard)",
        default_head_count=0,            # emitters counted differently; use total GPH
        per_head_gpm=None,
        default_zone_total_gph=60.0,     # e.g. ~30 emitters @ ~2 GPH, ballpark
        note="Drip is rated in gallons/HOUR. Prefer measuring total zone GPH.",
    ),
    ZoneType.BUBBLER: ZoneTypeDefaults(
        label="Bubbler",
        default_head_count=4,
        per_head_gpm=1.0,
        default_zone_total_gph=None,
        note="Bubblers around trees/shrubs.",
    ),
    ZoneType.UNKNOWN: ZoneTypeDefaults(
        label="Unknown",
        default_head_count=6,
        per_head_gpm=1.5,
        default_zone_total_gph=None,
        note="Generic fallback until the zone is configured.",
    ),
}


def default_flow_gpm(zone_type: ZoneType, head_count: int | None = None) -> float:
    """Best-guess flow rate in gallons-per-minute for a zone.

    Uses the zone-type defaults, honoring an explicit head_count when the type is
    head-based. Drip zones convert their total GPH to GPM.
    """
    d = ZONE_TYPE_DEFAULTS[zone_type]
    if zone_type == ZoneType.DRIP:
        gph = d.default_zone_total_gph or 0.0
        return gph / 60.0
    heads = head_count if head_count is not None else d.default_head_count
    return heads * (d.per_head_gpm or 0.0)


def estimate_gallons(flow_gpm: float, runtime_minutes: float) -> float:
    """Gallons used for a single run. The whole model in one line."""
    return max(0.0, flow_gpm) * max(0.0, runtime_minutes)
