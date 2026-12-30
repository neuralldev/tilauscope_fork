# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (c) 2026 Tilau
# This file is part of TilauScope.

"""BeanCave › Storage (android/CAVE-SPEC.md §9): the desktop's Storage tab, on the tablet.

The coffees in stock, the one to look after first at the top, each read by the desktop's engine
(tilaucore.storage_advisor) against the storage room's humidity, the MQTT sensor declared for it
or another one picked on the tablet. The history shows the dated values of the record, and the older ones the roasts carry,
as the desktop draws it; nothing judges them.
"""

from copy import deepcopy

from tilaucore import bean_measures
from tilaucore import storage_advisor as SA

from . import mqtt

# The desktop's order (beancave_storage_tab._ZONE_RANK): most at risk first.
RANK = {SA.AwZone.MOLD_RISK: 0, SA.AwZone.WATCH: 1, SA.AwZone.TOO_DRY: 2, SA.AwZone.OPTIMAL: 3, SA.AwZone.UNKNOWN: 4}
HISTORY_MIN_POINTS = 2 # a line needs two dates, as on the desktop


def zones() -> dict:
    """The aw bounds the coffees are classified on, for the page to draw its gauge and history lines with."""
    t = SA.DEFAULT_THRESHOLDS
    return {"dry": t.dry, "warn": t.warn, "risk": t.risk}


def _temperature(sensors: list[dict], humidity: dict) -> dict | None:
    """The temperature sensor that goes with a humidity sensor: the one on its topic, the storage's
    first; a storage humidity also takes a storage temperature on a topic of its own."""
    stored = [s for s in sensors if s["feeds"] == "storage_c"]
    same = [s for s in stored + [s for s in sensors if s["feeds"] == "room_c"] if s["topic"] == humidity["topic"]]
    found = [s for s in same if s["feeds"] == "storage_c"] + (stored if humidity["feeds"] == "storage_rh" else []) + same
    return found[0] if found else None


def room(config: dict, heard: dict) -> dict:
    """The storage room: the humidity sensor picked ({topic, field} in the configuration), else the
    first one feeding the storage humidity; its last value whatever its age (a room changes slowly;
    the desktop keeps the last message too), its temperature, and every humidity sensor to pick
    from: a roasting room's too, for the coffees kept where they are roasted."""
    sensors = (config.get("mqtt") or {}).get("sensors", [])
    chosen = config.get("storage_sensor")

    def value(sensor: dict) -> float | None:
        message = heard.get(sensor["topic"])
        return None if message is None else mqtt.reading(sensor, message[1])

    stored = [s for s in sensors if s["feeds"] == "storage_rh"]
    humidity = stored + [s for s in sensors if s["feeds"] == "room_rh"]
    picked = next((s for s in humidity if chosen and (s["topic"], s["field"]) == (chosen["topic"], chosen["field"])),
                  stored[0] if stored else None)
    rh = value(picked) if picked else None
    temperature = _temperature(sensors, picked) if picked else None
    c = value(temperature) if temperature else None
    unit = config.get("unit", "C")
    return {"name": picked["name"] if picked else None, "rh": rh, "c": c,
            "warm": SA.is_warm_room(c, unit), # warmth ages green coffee, sealed or not: the desktop's rule
            # the whole degree the rule judges and its limit, in the unit shown: the page prints these, never its own rounding
            "whole": SA.shown_whole_degree(c, unit) if c is not None else None, "limit": SA.warm_room_limit(unit),
            "emc": SA.estimate_emc(rh / 100.0) if rh is not None else None,
            "sensors": [{"name": s["name"], "topic": s["topic"], "field": s["field"], "rh": value(s), "on": s is picked,
                         "storage": s["feeds"] == "storage_rh"}
                        for s in humidity]}


def coffees(beans: list, records: list, room_rh: float | None) -> list[dict]:
    """The coffees with stock left, the riskiest first, each with its zone, trend and history."""
    stamps = bean_measures.roast_stamps(records)
    stock = sorted((b for b in beans if (b.weight_left or 0.0) > 0.0),
                   key=lambda b: (RANK[SA.classify_aw(b.water_activity)], b.name))
    rows = []
    for bean in stock:
        aw = bean.water_activity if (bean.water_activity or 0.0) > 0.0 else None
        shown = deepcopy(bean) # the roasts' older values are drawn, not written into the record
        bean_measures.merge_stamps(shown, stamps.get(bean.uuid, []) if bean.uuid else [])
        history = {kind: [[m.iso_date, m.value] for m in bean_measures.series(shown, kind)] for kind in bean_measures.FIELDS}
        last_aw = history["aw"][-1] if history["aw"] else None
        rows.append({
            "uuid": bean.uuid, "name": bean.name, "country": bean.country, "process": bean.process,
            "stock_g": bean.weight_left, "aw": aw, "zone": SA.classify_aw(bean.water_activity).value,
            "conditioning": (bean.conditioning or "").strip().lower(), "sealed": SA.is_sealed(bean.conditioning),
            "trend": SA.compute_trend(bean.water_activity, room_rh, bean.conditioning).value,
            "aw_date": last_aw[0] if aw is not None and last_aw and last_aw[1] == aw else None,
            "history": {kind: points for kind, points in history.items() if len(points) >= HISTORY_MIN_POINTS},
        })
    return rows
