# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (c) 2026 Tilau
# This file is part of TilauScope.

"""A saved roast with its roasted weight or colour given again, shared by both apps: the tablet's
Roasts tab, and the card that completes the last roast of a back-to-back during the next preheat.

The file is read with literal_eval and written back whole with repr, atomically, as every .alog reader
expects it.
"""

from __future__ import annotations

import ast
import os
from pathlib import Path

from tilaucore.alog_index import _to_grams
from tilaucore.artisan_compat import decodeLocalStrict
from tilaucore.roast_colour import from_agtron
from tilaucore.units import WEIGHT_UNITS, convert_weight, weight_loss_pct

EDITABLE = ("roasted", "whole", "ground")


def edited_profile(profile: dict, field: str, value: float) -> dict:
    """A saved roast with its roasted weight (grams) or its whole/ground colour (Agtron) given again.

    The weight keeps the roast's own unit; the weight loss the desktop reads in `computed` follows."""
    if field not in EDITABLE or not value > 0:
        raise ValueError("Nothing to change")
    p = dict(profile)
    p.pop("hash", None) # the content changes: Artisan's hash of it no longer matches, and the signed app
    # would refuse the roast as a background curve
    if field == "roasted":
        w = list(p.get("weight") or [])
        w += [0.0, 0.0, "g"][len(w):]
        name = decodeLocalStrict(w[2], "g") # as _to_grams reads it back
        if name not in WEIGHT_UNITS: # an unknown unit is grams for both weights
            name = w[2] = "g"
        unit = WEIGHT_UNITS.index(name)
        w[1] = round(convert_weight(float(value), 0, unit), 4)
        p["weight"] = w
        green = _to_grams(w, 0)
        if green > 0 and float(value) >= green: # a roast only loses weight: a slipped digit, not saved
            raise ValueError(f"Roasted weight must be below the green weight ({green:.0f} g)")
        c = dict(p["computed"]) if isinstance(p.get("computed"), dict) else {}
        c["weightout"] = round(float(value), 1) # Artisan keeps computed weights in grams
        loss = weight_loss_pct(green, float(value))
        if loss:
            defects = c.get("roast_defects_weight")
            yielded = float(value) - (float(defects) if isinstance(defects, (int, float)) else 0.0)
            c["weight_loss"] = round(loss, 2)
            c["total_yield"], c["total_loss"] = round(yielded, 1), round(weight_loss_pct(green, yielded), 2)
        else: # green unknown: no loss to tell, none left from before
            for key in ("weight_loss", "total_loss", "total_yield"):
                c.pop(key, None)
        p["computed"] = c
    else:
        system = str(p.get("color_system") or "").strip()
        if not system:
            p["color_system"] = "Agtron"
        # given in Agtron; kept in the roast's own colour system, as every reader converts it back
        p[f"{field}_color"] = from_agtron(float(value), system)
    return p


def edit_roast_file(path: str | Path, field: str, value: float) -> dict:
    """The roast saved at `path` rewritten whole with one field given again (atomic); returns the new profile."""
    target = Path(path)
    profile = edited_profile(ast.literal_eval(target.read_text(encoding="utf-8")), field, value)
    _write(target, profile)
    return profile


def set_roast_energy(path: str | Path, roast_uuid: str, energy: dict) -> bool:
    """The final energy of a roast already saved at `path`, everything else as the file holds it.

    False, and the file untouched, when it is gone or is no longer that roast's."""
    target = Path(path)
    if not roast_uuid or not target.is_file():
        return False
    profile = ast.literal_eval(target.read_text(encoding="utf-8"))
    if not isinstance(profile, dict) or str(profile.get("roastUUID") or "") != roast_uuid:
        return False
    profile.pop("hash", None) # as in edited_profile
    profile["tilau_energy"] = energy
    _write(target, profile)
    return True


def _write(target: Path, profile: dict) -> None:
    temporary = target.with_suffix(".tmp")
    temporary.write_text(repr(profile), encoding="utf-8")
    os.replace(temporary, target)
