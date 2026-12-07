# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (c) 2026 Tilau
# This file is part of TilauScope.

"""BeanCave › Planning: the desktop's rest calendar (⋯ → Planning), on the tablet.

Each roast of this cave, the tablet's and the computer's, with the days its rest window opens,
peaks and closes for what it was roasted for: filter, espresso, or both for omni. All of it is
read by the shared core (tilaucore.rest_window) as the desktop reads it. A roast another roaster
shared is left out. The page only draws.
"""

from datetime import date

from tilaucore.rest_window import brew_methods, destination_of, freeze_advice, pack_lanes, plannable, rest_window
from tilaucore.roast_colour import agtron_scale_for, get_agtron_color, roast_agtron

ORIGINS = ("tablet", "computer") # never "shared": the community library's roasts are background curves
HORIZON_DAYS = 365 # the desktop's scene reaches a year back; older roasts are not drawn
LANE_GAP_DAYS = 1 # a day between two bars sharing a line


def _window(colour: float, day: int, pressure: bool) -> dict:
    w = rest_window(colour, day, pressure)
    advice = freeze_advice(day, w.peak_end_day, w.tail_end_day) if day >= w.ready_day else None # as the desktop's card
    return {"status": w.status.value, "ready": w.ready_day, "peak": w.peak_day, "end": w.peak_end_day,
            "tail": w.tail_end_day, "freeze": advice.value if advice else None}


def planning(records: list, beans: dict, today: date) -> dict:
    """The roasts to plan, newest first, each with the windows of its destination and its line in the calendar."""
    roasts = []
    for origin, m in records:
        if origin not in ORIGINS or not plannable(m.shared) or m.roastepoch <= 0:
            continue
        day = (today - date.fromtimestamp(m.roastepoch)).days
        if not 0 <= day <= HORIZON_DAYS:
            continue
        colour, _ = roast_agtron(m.ground_color, m.whole_color, m.color_system)
        bean = beans.get(m.uuid)
        destination, source = destination_of(m.destination, bean.destination if bean else "")
        scale = agtron_scale_for(colour) if colour > 0 else None
        roasts.append({"origin": origin, "name": m.filename, "coffee": bean.name if bean else (m.title or m.filename),
                       "country": bean.country if bean else "", "process": bean.process if bean else "",
                       "day": day, "colour": colour if colour > 0 else None, "level": scale.name if scale else "",
                       "swatch": get_agtron_color(colour) if colour > 0 else "",
                       "destination": destination, "destination_from": source,
                       # filter first, espresso under it: the order the bar and the rings draw them
                       "windows": {method: _window(colour, day, method == "espresso") for method in brew_methods(destination)}})
    roasts.sort(key=lambda r: r["day"])
    # packed from today backwards (time mirrored): the newest roasts take the first lines, at the top of the page
    placed, count = pack_lanes([(r["day"] - max(w["tail"] for w in r["windows"].values()), r["day"]) for r in roasts],
                               LANE_GAP_DAYS)
    for r, lane in zip(roasts, placed, strict=True):
        r["lane"] = lane
    return {"today": today.isoformat(), "roasts": roasts, "lanes": count}
