# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (c) 2026 Tilau
# This file is part of TilauScope.

"""BeanCave › Roasts › Blends: the saved blends (tilaucore.blends) as the page shows and changes them.

One command, "blends", with an operation: list (nothing), propose, save, taste, rename, delete.
Each answers the whole list again, with `at` the blend it was about; propose answers the roasts to
make it again with, and changes nothing.
"""

from __future__ import annotations

from collections.abc import Callable
from datetime import date

from tilaucore import blends, tasting_log
from tilaucore.beans import Blend, BlendMade, BlendRoast, GreenBean
from tilaucore.roast_colour import get_agtron_color, roast_agtron

from .i18n import translate


def candidates(records: list, beans: dict[str, GreenBean]) -> list[blends.Candidate]:
    """The roasts a blend can be made again with: neither simulated nor another roaster's."""
    out = []
    for origin, m in records:
        if m.simulated or m.shared:
            continue
        bean = beans.get(m.uuid)
        colour, _basis = roast_agtron(m.ground_color, m.whole_color, m.color_system)
        out.append(blends.Candidate(f"{origin}/{m.filename}", m.uuid or "", bean.name if bean else m.title,
                                    int(m.roastepoch or 0), float(colour)))
    return out


def _roast(roast: BlendRoast) -> dict:
    return {"name": roast.name, "date": roast.roast_date, "colour": roast.colour, "share": roast.share,
            "swatch": get_agtron_color(roast.colour) if roast.colour > 0 else ""}


def view(kept: list[Blend], at: str = "") -> dict:
    return {"at": at, "verdicts": [[key, f"{thumb}  {translate(*word)}"] for key, (thumb, word) in tasting_log.VERDICT_WORDS.items()],
            "blends": [{"uuid": b.uuid, "name": b.name, "made": [
                {"uuid": m.uuid, "date": m.iso_date, "verdict": m.verdict, "tasted_notes": m.tasted_notes, "notes": m.notes,
                 "roasts": [_roast(r) for r in m.roasts]} for m in b.made]} for b in kept]}


def find(kept: list[Blend], blend_uuid: str) -> Blend:
    found = next((b for b in kept if b.uuid and b.uuid == blend_uuid), None)
    if found is None:
        raise ValueError("No such blend in the BeanCave")
    return found


def made_of(blend: Blend, made_uuid: str) -> BlendMade:
    found = next((m for m in blend.made if m.uuid and m.uuid == made_uuid), None)
    if found is None:
        raise ValueError("This blend was not made then")
    return found


def propose(blend: Blend, roasts: list[blends.Candidate]) -> dict:
    """For each ingredient, the roast proposed (its key, or None) and every roast it may be instead; `roasts` says what each key is."""
    picks = blends.proposed(blend.ingredients, roasts)
    return {"proposal": {"blend": blend.uuid, "name": blend.name, "shares": [i.share for i in blend.ingredients],
                         "wanted": [i.name for i in blend.ingredients],
                         "picked": [p.key if p else None for p in picks],
                         "choices": [[c.key for c in blends.choices(i, roasts)] for i in blend.ingredients],
                         "roasts": {c.key: {"name": c.name, "epoch": c.epoch, "colour": c.colour,
                                            "swatch": get_agtron_color(c.colour) if c.colour > 0 else ""} for c in roasts}}}


def change(request: dict, roast_of: Callable[[dict, int], BlendRoast]) -> Callable[[list[Blend]], str]:
    """What the request does to the cave's blends, for Cave.change_blends; it returns the uuid of the blend
    it was about ("" once deleted). `roast_of` reads one roast of the request, {origin, name}, for its share."""
    op, today = request.get("op"), date.today().isoformat()

    if op == "save":
        shares = request["shares"]
        blends.check_shares(shares, len(request["roasts"]))
        parts = [roast_of(roast, share) for roast, share in zip(request["roasts"], shares, strict=True)]

        def save(kept: list[Blend]) -> str:
            if not request.get("blend"):
                return blends.create(kept, str(request.get("name") or ""), parts, today).uuid
            blend = find(kept, request["blend"])
            blends.make_again(blend, parts, today)
            return blend.uuid
        return save

    if op == "taste":
        verdict = str(request.get("verdict") or "")
        if verdict and verdict not in tasting_log.VERDICT_WORDS:
            raise ValueError("Unknown verdict")

        def taste(kept: list[Blend]) -> str:
            made = made_of(find(kept, request["blend"]), request["made"])
            made.verdict = verdict
            made.tasted_notes = tasting_log.flavour_notes(str(request.get("tasted_notes") or ""))
            made.notes = str(request.get("notes") or "").strip()
            return request["blend"]
        return taste

    if op == "rename":
        def rename(kept: list[Blend]) -> str:
            blend = find(kept, request["blend"])
            blend.name = blends.clean_name(str(request.get("name") or ""), blend.made[0].roasts if blend.made else [])
            return blend.uuid
        return rename

    if op == "delete":
        def delete(kept: list[Blend]) -> str:
            kept.remove(find(kept, request["blend"]))
            return ""
        return delete

    raise ValueError("Unknown operation on a blend")
