# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (c) 2026 Tilau
# This file is part of TilauScope.

"""A roast's forecast next to what the roast did: stated, never judged (computer, tablet and phone)."""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import Final

from tilaucore.alog_index import _to_grams
from tilaucore.roast_card import SETTLE_S, has_frame, lanes, milestones, turning_point
from tilaucore.roast_colour import agtron_text, roast_agtron
from tilaucore.roast_plan_snapshot import _number, _temperature_c

# A charge further than this from the planned one is another roast than the plan's.
_CHARGE_WEIGHT_TOLERANCE: Final[float] = 0.10

# The milestones of a roast, in order, and the two settings followed over it with their Artisan event type.
MILESTONES: Final[tuple[str, ...]] = ("charge", "turning_point", "dry_end", "first_crack", "drop")
LEVERS: Final[dict[str, int]] = {"heater": 3, "airflow": 0}


def _pos(value) -> float | None:
    number = _number(value)
    return number if number is not None and number > 0.0 else None


def roast_colour(profile: dict) -> tuple[float | None, str]:
    """(Agtron, basis) of the roast: ground, else its estimate from the whole bean."""
    agtron, basis = roast_agtron(_pos(profile.get("ground_color")) or 0.0,
                                 _pos(profile.get("whole_color")) or 0.0,
                                 str(profile.get("color_system") or "Agtron"))
    return (float(agtron), basis) if basis else (None, "")


def same_charge(snapshot: dict, profile: dict) -> bool:
    """Whether the roast holds about the weight its plan was made for; an unknown weight passes."""
    planned_g, charged_g = _pos(snapshot.get("charge_weight_g")), _pos(_to_grams(profile.get("weight"), 0))
    return not (planned_g and charged_g) or abs(charged_g - planned_g) <= planned_g * _CHARGE_WEIGHT_TOLERANCE


@dataclass
class Course:
    """A roast over time, planned or done: seconds from CHARGE, °C, %. What is unknown is absent."""
    marks: dict[str, tuple[float, float]] = field(default_factory=dict)      # milestone: seconds, BT
    curve: list[tuple[float, float]] = field(default_factory=list)
    steps: dict[str, list[tuple[float, float]]] = field(default_factory=dict)
    levels: dict[str, dict[str, float]] = field(default_factory=dict)        # lever: milestone: % on reaching it
    colour: float | None = None
    colour_text: str = ""


def _levels(steps: list[tuple[float, float]], marks: dict[str, tuple[float, float]]) -> dict[str, float]:
    """The setting held on reaching each milestone: what is changed on passing it belongs to what follows.
    At CHARGE, the opening setting, even set a few seconds later."""
    out = {}
    for name, (at, _bt) in marks.items():
        held = [pct for t, pct in steps if (t <= SETTLE_S if name == "charge" else t < at)]
        if held:
            out[name] = held[-1]
    return out


def planned_course(snapshot: dict) -> Course | None:
    """What the plan announced; None when the roast carries no plan."""
    predicted = snapshot.get("predicted") or {}
    planned = predicted.get("milestones") or {}
    out = Course(curve=[(float(t), float(bt)) for t, bt in predicted.get("curve") or ()],
                 colour=_pos(predicted.get("target_color_agtron")))
    for name in MILESTONES:
        at, bt = (_number((planned.get(name) or {}).get(key)) for key in ("time_s", "bt_c"))
        if at is not None and bt is not None:
            out.marks[name] = (at, bt)
    if "drop" not in out.marks:
        return None
    if out.colour is not None:
        out.colour_text = agtron_text(out.colour, "")
    for lever in LEVERS:
        out.steps[lever] = [(float(t), float(pct)) for t, pct in (predicted.get("steps") or {}).get(lever) or ()]
        out.levels[lever] = _levels(out.steps[lever], out.marks)
        if not out.steps[lever]:   # an older forecast holds the settings at the milestones alone
            for name, held in (predicted.get("controls") or {}).items():
                pct = _number(held.get(f"{lever}_pct"))
                if pct is not None:
                    out.levels[lever][name] = pct
    return out


def roast_course(profile: dict) -> Course | None:
    """What the roast did; None without a CHARGE and a DROP."""
    marks = milestones(profile)
    if not has_frame(profile, marks):
        return None
    times, bts = profile["timex"], profile.get("temp2") or []
    mode = str(profile.get("mode") or "C").upper()
    first, last = marks["charge"], marks["drop"]

    def sample(index: int) -> tuple[float, float] | None:
        # the probe writes -1 where it read nothing
        bt = _temperature_c(_pos(bts[index]), mode) if index < len(bts) else None
        return None if bt is None else (float(times[index] - times[first]), bt)

    out = Course(curve=[point for i in range(first, last + 1) if (point := sample(i)) is not None])
    for name, index in (("charge", first), ("turning_point", turning_point(profile, marks)),
                        ("dry_end", marks.get("dry")), ("first_crack", marks.get("fc")), ("drop", last)):
        point = sample(index) if index is not None else None
        if point is not None:
            out.marks[name] = point
    played = {lane.kind: lane.steps for lane in lanes(profile, marks, dict.fromkeys(range(4), ""))}
    for lever, kind in LEVERS.items():
        out.steps[lever] = [(float(t), float(pct)) for t, pct in played.get(kind, [])]
        out.levels[lever] = _levels(out.steps[lever], out.marks)
    out.colour, basis = roast_colour(profile)
    if out.colour is not None:
        out.colour_text = agtron_text(out.colour, basis)
    return out
