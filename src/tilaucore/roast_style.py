# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (c) 2026 Tilau
# This file is part of TilauScope.

"""A roast style: one roaster's hand, replayed by the plan (wiki/RoastStyle-Spec.md).

Every value lives in the roaster's own `roast_styles` (roasters.json). A lever step is a fraction
of its phase, never a BT: probes read differently, and the steps follow the real milestones.
"""

from __future__ import annotations

from collections.abc import Callable
from typing import Any, Final

from tilaucore.bean_qualifiers import QT_TRANSLATE_NOOP
from tilaucore.roasters import machine_value

HEATER_KEY: Final = "Heater (%) (Dry|Mai|Dev)"
AIR_KEY: Final = "Airflow (%) (Dry|Mai|Dev)"
DROP_MARGIN_C: Final = 3.0   # the last development step comes this much before drop, as in the plan's own ramp


def style_status(style: str, context: Any, weight_g: float, level: str) -> tuple[dict | None, str]:
    """(the style's values, 'used'), or (None, why not): 'machine', 'levers', 'weight', 'level'."""
    spec = (getattr(context, "roast_styles", None) or {}).get(style)
    if spec is None:
        return None, "machine"
    if not (context.has_heater_control and context.has_airflow_control):
        return None, "levers"
    if round(weight_g) > spec["weight_max_g"]:   # a scale's tenths do not refuse the batch
        return None, "weight"
    if level not in spec["levels"]:
        return None, "level"
    return _for_level(spec, level), "used"


def opening_air(context: Any, style: str = "") -> int:
    """The air % a roast opens on, from START to CHARGE: the style's own, else the machine's.
    `style` is one the roast really follows ('' for the usual hand)."""
    spec = (getattr(context, "roast_styles", None) or {}).get(style)
    return int(spec["start"]["air"] if spec is not None else machine_value(context, "plan_alarms")["start_air_pct"])


def _for_level(spec: dict, level: str) -> dict:
    """The style's values with the burner kept at the level's own minimum: a longer development needs more of it."""
    low = spec["burner_min_by_level"].get(level)
    if low is None:
        return spec
    steps = {phase: [{**step, "heater": max(step["heater"], low)} if "heater" in step else step for step in phase_steps]
             for phase, phase_steps in spec["steps"].items()}
    return {**spec, "steps": steps}


def style_end(spec: dict | None, level: str) -> dict | None:
    """The style's own short finish (development, rise above first crack), None where the level keeps
    the plan's: a darker level reached in the short one would come out lighter than asked."""
    end = spec["short_end"] if spec is not None else None
    return end if end is not None and level in end["levels"] else None


def recorded_style(profile: dict) -> str:
    """The style a roast was made with, '' for none: in the desktop's plan snapshot, or at the top
    of the file (tablet). Such a roast is another hand's: it never teaches the plan."""
    snapshot = profile.get("tilau_roast_plan_snapshot")
    style = snapshot.get("style") if isinstance(snapshot, dict) else None
    return str(style or profile.get("tilau_roast_style") or "")


def first_crack_only(history: dict | None) -> dict | None:
    """Of the coffee's past roasts a style keeps the first crack: the rest is another hand's."""
    if history is None:
        return None
    kept = {key: value for key, value in history.items()
            if key.startswith(("fc_bt_", "fc_regression")) or key in ("graph", "crashes", "flicks")}
    return {**kept, "notes": [], "actions": []}


def _airs(spec: dict, extractor: bool) -> dict[str, list[tuple[float, float]]]:
    """The air steps per phase as (fraction, %), less the extractor's share; the air never comes back down."""
    less = float(spec["air_reduction_with_extractor_pct"]) if extractor else 0.0
    held = float(spec["start"]["air"])
    out: dict[str, list[tuple[float, float]]] = {}
    for phase in ("mai", "dev"):
        out[phase] = []
        for step in spec["steps"][phase]:
            if "airflow" in step:
                held = max(held, float(step["airflow"]) - less)
                out[phase].append((float(step["f"]), held))
    return out


def style_levers(spec: dict, *, tp_c: float, dry_c: float, fc_c: float, drop_c: float, extractor: bool,
                 to_native: Callable[[float], float]) -> dict[str, Any]:
    """The plan's lever entries for these anchors (°C): the per-phase columns and the three ramps."""
    steps, start, airs = spec["steps"], spec["start"], _airs(spec, extractor)

    def at(low: float, high: float, fraction: float) -> float:
        return round(to_native(low + (high - low) * fraction), 1)

    heater = [{"heater": int(step["heater"]), "bt": at(low, high, step["f"])}
              for phase, low, high in (("dry", tp_c, dry_c), ("mai", dry_c, fc_c))
              for step in steps[phase] if "heater" in step]
    air = [{"bt": at(dry_c, fc_c, fraction), "airflow": int(pct)} for fraction, pct in airs["mai"]]
    dev_end = max(fc_c + 1.0, drop_c - DROP_MARGIN_C)
    dev_airs = dict(airs["dev"])
    dev = []
    for step in steps["dev"]:
        entry: dict[str, Any] = {"bt": at(fc_c, dev_end, step["f"]), "_f": step["f"]}
        if "heater" in step:
            entry["heater"] = int(step["heater"])
        if "airflow" in step:
            entry["airflow"] = int(dev_airs[float(step["f"])])
        dev.append(entry)
    # The columns hold the value each phase opens on; development, the one it ends on.
    first_mai = next(step["heater"] for step in steps["mai"] if "heater" in step)
    return {
        HEATER_KEY: f"{start['burner']}% | {first_mai}% | {heater[-1]['heater']}%",
        AIR_KEY: f"{start['air']}% | {air[0]['airflow']}% | {dev[-1]['airflow']}%",
        "Heater Ramp": heater, "Air Ramp": air, "Dev Ramp": dev,
    }


# ── The choice as every screen shows it ──────────────────────────────────────

_DE_X: Final = 0.53   # where a sketch puts dry end and first crack, on a 0-1 roast
_FC_X: Final = 0.92
_TP_X: Final = 0.12
# The plan's usual hand, drawn and not computed: the burner carries the roast up to first crack.
_USUAL_SKETCH: Final = {"burner": [[0, 65], [0.62, 60], [0.75, 55], [0.83, 50], [0.9, 45]],
                        "air": [[0, 35], [0.42, 40], [0.48, 45], [0.95, 50]]}
# <b> is written in the burner's colour, <i> in the air's.
_ABOUT: Final = {
    "": QT_TRANSLATE_NOOP("tilauscope_roast_setup", "<b>Burner</b> leads up to first crack"),
    "modern": QT_TRANSLATE_NOOP("tilauscope_roast_setup", "Strong start, then <i>air</i> takes over"),
}
_NAMES: Final = {"modern": QT_TRANSLATE_NOOP("tilauscope_roast_setup", "Modern style")}


def _sketch(spec: dict) -> dict[str, list[list[float]]]:
    """A style's levers as [place in the roast 0-1, %] steps."""
    burner, air = [[0.0, spec["start"]["burner"]]], [[0.0, spec["start"]["air"]]]
    for phase, low, high in (("dry", _TP_X, _DE_X), ("mai", _DE_X, _FC_X), ("dev", _FC_X, 1.0)):
        for step in spec["steps"][phase]:
            x = round(low + (high - low) * step["f"], 3)
            if "heater" in step:
                burner.append([x, step["heater"]])
            if "airflow" in step:
                air.append([x, step["airflow"]])
    return {"burner": burner, "air": air}


def style_choices(context: Any, weight_g: float, level: str, translate: Callable[[tuple[str, str]], str],
                  level_name: Callable[[str], str] = str) -> list[dict]:
    """What the plan screens offer: the usual hand, then the machine's styles. Empty when it has none.

    `reason` says why a style is not for this batch ('' when it is), `back` the same once it was chosen.
    A weight or level not given yet refuses nothing.
    """
    styles = getattr(context, "roast_styles", None) or {}
    if not styles or not (context.has_heater_control and context.has_airflow_control):
        return []
    choices = [{"key": "", "name": translate(QT_TRANSLATE_NOOP("tilauscope_roast_setup", "Usual")),
                "about": translate(_ABOUT[""]), "reason": "", "back": "", "sketch": _USUAL_SKETCH}]
    for key, spec in styles.items():
        name = translate(_NAMES[key]) if key in _NAMES else spec["name"]
        status = style_status(key, context, weight_g, level or spec["levels"][0])[1]
        reason = back = ""
        if status == "weight":
            reason = translate(QT_TRANSLATE_NOOP("tilauscope_roast_setup", "Up to {0} g")).format(spec["weight_max_g"])
            back = translate(QT_TRANSLATE_NOOP(
                "tilauscope_roast_setup", "Back to Usual. {0} is for batches up to {1} g.")).format(name, spec["weight_max_g"])
        elif status == "level":
            darkest = level_name(spec["levels"][-1])
            reason = translate(QT_TRANSLATE_NOOP("tilauscope_roast_setup", "Up to {0}")).format(darkest)
            back = translate(QT_TRANSLATE_NOOP(
                "tilauscope_roast_setup", "Back to Usual. {0} is for levels up to {1}.")).format(name, darkest)
        choices.append({"key": key, "name": name, "about": translate(_ABOUT[key]) if key in _ABOUT else "",
                        "reason": reason, "back": back, "sketch": _sketch(spec)})
    return choices


def style_note(translate: Callable[[tuple[str, str]], str]) -> str:
    """Said under a plan made with a style."""
    return translate(QT_TRANSLATE_NOOP("tilauscope_roast_setup", "This roast will not change your usual plans."))
