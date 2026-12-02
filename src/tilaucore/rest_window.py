# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (c) 2026 Tilau
# This file is part of TilauScope.

"""When a roasted coffee is ready to brew, shared by the desktop and the tablet.

The rest calendar of both apps (desktop roast_timeline, tablet BeanCave › Planning) and the
Brew Advisor read a roast's rest here, so none can disagree: the degassing bands, the window
of one roast, its freezing advice and the packing of the calendar's lines. Words stay with
each surface; this module gives the numbers and the state they mean.
"""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum

from tilaucore.roast_plan import ROAST_DESTINATION_KEYS


# ── Degassing bands ─────────────────────────────────────────────────────────
# [S4] of brew_advisor: bands are roast-coupled on both ends (dark ready/stales
# sooner, light ready/holds later). Day values stay coarse — the science gives ranges.
@dataclass(frozen=True)
class DegassingBand:
    key: str            # identity + THEME colour key for the timeline
    min_agtron: float   # inclusive lower bound (bands listed lightest-first)
    ready_day: int      # first brew-ready day (degassing stabilised)
    peak_day: int       # best day to drink (centre of the sensory peak)
    peak_end_day: int   # last day of the peak window before oxidative staling


# peak_day is anchored on the sensory literature [S4]: most specialty coffees
# peak 7-10 days off roast; darker roasts peak earlier, lighter later.
DEGASSING_BANDS: tuple[DegassingBand, ...] = (
    DegassingBand("VERY_LIGHT_ROAST", 90, 7, 14, 30),   # Agtron >= 90
    DegassingBand("LIGHT_ROAST",      70, 5, 11, 25),   # 70-90
    DegassingBand("MED_ROAST",        45, 3,  8, 18),   # 45-70
    DegassingBand("DARK_ROAST",        0, 2,  5, 14),   # < 45
)
# Pressure brewing (espresso/moka) tolerates residual CO2 poorly → rest longer.
PRESSURE_REST_SHIFT_DAYS: int = 3
# Oxidative tail after the peak window: still drinkable but past its best;
# staling is gradual, not a cliff, so the grace band before "stale" stays generous.
NEAR_PEAK_TAIL_DAYS: int = 14


def degassing_band(agtron: float) -> DegassingBand:
    """Return the degassing band for an Agtron value. Unknown colour (<=0)
    falls back to the neutral medium band, never the darkest."""
    if agtron <= 0:
        return next(b for b in DEGASSING_BANDS if b.key == "MED_ROAST")
    for b in DEGASSING_BANDS:
        if agtron >= b.min_agtron:
            return b
    return DEGASSING_BANDS[-1]


# ── Rest status (single interpretation of the degassing bands) ─────────────
# The bands above give the numbers; this gives their reading. Every surface
# that talks about freshness must go through here so none can disagree.
class RestStatus(Enum):
    FRESH = "fresh"          # still degassing, extraction unstable
    OPTIMAL = "optimal"      # inside the peak window
    NEAR_PEAK = "near_peak"  # past peak but still good (oxidative tail)
    STALE = "stale"          # clearly oxidised, irreversibly flat


@dataclass(frozen=True)
class RestWindow:
    status: RestStatus
    ready_day: int       # effective (family-shifted) first brew-ready day
    peak_day: int        # effective best day to drink
    peak_end_day: int    # effective last day of the peak window
    tail_end_day: int    # last near-peak day before "clearly stale"
    days_off: int


def rest_window(agtron: float, days_off: int, pressure: bool = False) -> RestWindow:
    """Classify how rested a roast is, from its colour and age. *pressure* (espresso,
    moka) opens and closes the window PRESSURE_REST_SHIFT_DAYS later ([S4]).
    days_off < 0 (unknown) is treated as FRESH so callers can simply skip it."""
    band = degassing_band(agtron)
    shift = PRESSURE_REST_SHIFT_DAYS if pressure else 0
    ready = band.ready_day + shift
    peak = band.peak_day + shift
    peak_end = band.peak_end_day + shift
    tail_end = peak_end + NEAR_PEAK_TAIL_DAYS
    if days_off < 0 or days_off < ready:
        status = RestStatus.FRESH
    elif days_off <= peak_end:
        status = RestStatus.OPTIMAL
    elif days_off <= tail_end:
        status = RestStatus.NEAR_PEAK
    else:
        status = RestStatus.STALE
    return RestWindow(status, ready, peak, peak_end, tail_end, days_off)


# ── Freezing advice ─────────────────────────────────────────────────────────
# The windows hold for an opened bag at room temperature; frozen coffee ages far
# more slowly (SCA Freshness Handbook, Penn State 2019), so the moment to freeze
# what will not be drunk is before the window closes.
FREEZE_HINT_DAYS: int = 7   # the advice opens this many days before the window ends


class FreezeAdvice(Enum):
    NEXT_TIME = "next_time"  # stale: too late, freeze earlier next time
    NOW = "now"              # past the ❄ mark: freeze what is left
    BEFORE = "before"        # the window closes within FREEZE_HINT_DAYS


def freeze_advice(days_off: int, peak_end: int, tail_end: int) -> FreezeAdvice | None:
    """The freezing advice for a roast *days_off* days old, or None when none applies.
    With BEFORE, the days left are peak_end - days_off (0 = the window closes today)."""
    if days_off > tail_end:
        return FreezeAdvice.NEXT_TIME
    if days_off > peak_end:
        return FreezeAdvice.NOW
    if 0 <= peak_end - days_off <= FREEZE_HINT_DAYS:
        return FreezeAdvice.BEFORE
    return None


# ── The calendar's lines ────────────────────────────────────────────────────
def pack_lanes(spans: list[tuple[int, int]], gap: int = 4) -> tuple[list[int], int]:
    """Assign each (x_start, x_end) span to the first lane it fits in. Returns one
    lane index per span, in the caller's order, and the number of lanes used.

    Greedy interval packing is only correct on spans ordered by their start, and
    callers may deliver rows in any order — so the order is established here
    rather than trusted from the caller."""
    lane_ends: list[int] = []
    lanes = [0] * len(spans)
    for i in sorted(range(len(spans)), key=lambda k: spans[k][0]):
        x_start, x_end = spans[i]
        for lane, end in enumerate(lane_ends):
            if x_start >= end + gap:
                lanes[i], lane_ends[lane] = lane, max(end, x_end)
                break
        else:
            lanes[i] = len(lane_ends)
            lane_ends.append(x_end)
    return lanes, len(lane_ends)


# ── What the roast is for ───────────────────────────────────────────────────
def destination_of(recorded: str, coffee: str) -> tuple[str, str]:
    """(destination, where it comes from): the one the roast recorded, else its coffee's
    ('coffee', an approximation: the coffee may have changed since), else ('', '')."""
    for value, source in ((recorded, "roast"), (coffee, "coffee")):
        key = str(value or "").strip().lower()
        if key in ROAST_DESTINATION_KEYS:
            return key, source
    return "", ""


def brew_methods(destination: str) -> tuple[str, ...]:
    """The ways a roast is brewed, each with its own rest window: one for filter or espresso,
    both for omni and for a roast whose destination is not known (Tilau, 2026-12-02)."""
    if destination in ("filter", "espresso"):
        return (destination,)
    return ("filter", "espresso")


def plannable(shared: bool) -> bool:
    """A roast the calendar shows: one roasted here, on the tablet or the computer. A roast
    another roaster shared (the community library) is a background curve, never brewed from
    this cave (Tilau, 2026-12-02)."""
    return not shared
