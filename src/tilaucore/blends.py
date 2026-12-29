# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (c) 2026 Tilau
# This file is part of TilauScope.

"""Blends of roasts mixed after roasting: keep the recipe, make it again, bring two caves together.

A blend (beans.Blend, kept in beancave.json) is a recipe — coffees, roast colours, shares — and
each time it was made, with the roasts used and how the cup was. The recipe follows the last
mix, but keeps the colour it was created with: re-made with a roast a little lighter each time,
it would otherwise drift. A blend's tasting never reaches the roast plan: nothing in it says
which of the roasts was off.
"""

from __future__ import annotations

import unicodedata
import uuid
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Final

from tilaucore import label_30mm
from tilaucore.beans import Blend, BlendIngredient, BlendMade, BlendRoast, GreenBean

# How far a roast's colour may be from the recipe's and still be proposed (Agtron points; Tilau, 2026-12-28).
COLOUR_REACH: Final[float] = 5.0
NAME_MAX: Final[int] = 60


@dataclass(frozen=True)
class Candidate:
    """A roast of the list that could go into a blend."""
    key: str                # what the caller finds the roast by: a file name, "origin/name"
    bean_uuid: str
    name: str
    epoch: int
    colour: float           # Agtron; 0 = not measured


def _fold(text: str) -> str:
    decomposed = unicodedata.normalize('NFD', text or '')
    return ''.join(ch for ch in decomposed if not unicodedata.combining(ch)).casefold().strip()


def same_coffee(bean_uuid: str, name: str, other_uuid: str, other_name: str) -> bool:
    """The same record, or the same name: a new crop is a new record under the same name."""
    if bean_uuid and bean_uuid.lower() == (other_uuid or '').lower():
        return True
    return bool(_fold(name)) and _fold(name) == _fold(other_name)


# ── Making a blend ──────────────────────────────────────────────────────────

def check_shares(shares: Sequence[int], roasts: int) -> None:
    """ValueError unless there are 2 or 3 roasts and their shares are whole percents adding up to 100."""
    if not label_30mm.BLEND_MIN <= roasts <= label_30mm.BLEND_MAX:
        raise ValueError("A blend takes 2 or 3 roasts")
    if len(shares) != roasts or sum(shares) != 100 or any(type(s) is not int or not 1 <= s <= 99 for s in shares):
        raise ValueError("A blend's shares are whole percents of 1 to 99 that add up to 100")


def roast_of(bean: GreenBean, data: dict, share: int, tasted: list[str]) -> BlendRoast:
    """A roast as a blend keeps it, from its file and its coffee."""
    day = label_30mm.roast_date(data)
    colour, _basis = label_30mm.agtron_of(data)
    return BlendRoast(roast_uuid=str(data.get('roastUUID') or ''), bean_uuid=bean.uuid or '', name=bean.name or '',
                      country=bean.country or '', notes=label_30mm.blend_notes(bean, data, tasted),
                      roast_date=day.isoformat() if day else '', colour=round(float(colour), 1),
                      destination=label_30mm.destination(data, bean), share=share)


def label(roasts: Sequence[BlendRoast], translate: Callable[[label_30mm.Text], str] | None = None) -> dict:
    """The blend label (label_30mm.blend_layout) of roasts kept in a blend."""
    parts = [(GreenBean(name=r.name, country=r.country, flavour_notes=', '.join(r.notes)),
              {'roastisodate': r.roast_date, 'ground_color': r.colour, 'color_system': 'Agtron',
               'tilau_roast_destination': r.destination}, r.share, list(r.notes)) for r in roasts]
    return label_30mm.blend_layout(parts) if translate is None else label_30mm.blend_layout(parts, translate)


def _made(roasts: Sequence[BlendRoast], today: str) -> BlendMade:
    check_shares([r.share for r in roasts], len(roasts))
    return BlendMade(uuid=str(uuid.uuid4()), iso_date=today, roasts=list(roasts))


def clean_name(name: str, roasts: Sequence[BlendRoast]) -> str:
    """The name given, else its coffees': a blend is never without one."""
    return ' '.join((name or '').split())[:NAME_MAX].strip() or suggested_name([r.name for r in roasts])


def suggested_name(coffees: Sequence[str]) -> str:
    """"Cerrado + Huila": the first word of each coffee, once."""
    words = [(name or '').split()[0] for name in coffees if (name or '').split()]
    return ' + '.join(dict.fromkeys(words))[:NAME_MAX].strip() or 'Blend'


def create(blends: list[Blend], name: str, roasts: Sequence[BlendRoast], today: str) -> Blend:
    """A new blend, made once today; first in the list."""
    made = _made(roasts, today)
    blend = Blend(uuid=str(uuid.uuid4()), name=clean_name(name, roasts), made=[made], ingredients=[
        BlendIngredient(bean_uuid=r.bean_uuid, name=r.name, colour=r.colour, share=r.share) for r in roasts])
    blends.insert(0, blend)
    return blend


def make_again(blend: Blend, roasts: Sequence[BlendRoast], today: str) -> BlendMade:
    """The recipe made with other roasts. It takes their shares, and another coffee where one was
    replaced; the colour looked for stays, unless a roast out of its reach was chosen on purpose."""
    made = _made(roasts, today)
    if len(roasts) != len(blend.ingredients):
        raise ValueError("A blend is made again with as many roasts as its recipe")
    for ingredient, roast in zip(blend.ingredients, roasts, strict=True):
        same = same_coffee(ingredient.bean_uuid, ingredient.name, roast.bean_uuid, roast.name)
        in_reach = ingredient.colour > 0 and (roast.colour <= 0 or abs(roast.colour - ingredient.colour) <= COLOUR_REACH)
        if not (same and in_reach):
            ingredient.colour = roast.colour
        ingredient.bean_uuid, ingredient.name, ingredient.share = roast.bean_uuid, roast.name, roast.share
    blend.made.insert(0, made)
    return made


# ── Which roasts to make it again with ──────────────────────────────────────

def choices(ingredient: BlendIngredient, roasts: Sequence[Candidate]) -> list[Candidate]:
    """Every roast that could stand for an ingredient: its own coffee first, nearest colour then
    latest, then the other coffees, latest first."""
    def rank(roast: Candidate) -> tuple:
        if not same_coffee(ingredient.bean_uuid, ingredient.name, roast.bean_uuid, roast.name):
            return (1, 0.0, -roast.epoch)
        known = ingredient.colour > 0 and roast.colour > 0
        away = abs(roast.colour - ingredient.colour) if known else (999.0 if ingredient.colour > 0 else 0.0)
        return (0, away, -roast.epoch)
    return sorted(roasts, key=rank)


def proposed(ingredients: Sequence[BlendIngredient], roasts: Sequence[Candidate]) -> list[Candidate | None]:
    """For each ingredient, the latest roast of its coffee within COLOUR_REACH of the recipe, else the
    latest one whose colour was not measured, else None. No roast is proposed twice, and a coffee
    blended with itself at two colours takes for each the roasts nearer to it than to the other."""
    def fitting(ingredient: BlendIngredient) -> list[Candidate]:
        free = sorted((r for r in roasts if r.key not in used
                       and same_coffee(ingredient.bean_uuid, ingredient.name, r.bean_uuid, r.name)),
                      key=lambda r: -r.epoch)
        return free if ingredient.colour <= 0 else \
            [r for r in free if r.colour > 0 and abs(r.colour - ingredient.colour) <= COLOUR_REACH] or \
            [r for r in free if r.colour <= 0]

    def nearer_another(ingredient: BlendIngredient, roast: Candidate) -> bool:
        return roast.colour > 0 and ingredient.colour > 0 and any(
            other.colour > 0 and abs(roast.colour - other.colour) < abs(roast.colour - ingredient.colour)
            and same_coffee(other.bean_uuid, other.name, roast.bean_uuid, roast.name) for other in ingredients)

    used: set[str] = set()
    out: list[Candidate | None] = [None] * len(ingredients)
    for spare in (False, True):   # then what is left, even nearer to another ingredient
        for i, ingredient in enumerate(ingredients):
            if out[i] is not None:
                continue
            found = next((r for r in fitting(ingredient) if spare or not nearer_another(ingredient, r)), None)
            if found is not None:
                used.add(found.key)
                out[i] = found
    return out


# ── Two caves ───────────────────────────────────────────────────────────────

def _latest(blend: Blend) -> str:
    return max((m.iso_date for m in blend.made), default='')


def merge(coming: Sequence[Blend], here: Sequence[Blend]) -> list[Blend]:
    """The blends of a cave being imported, with those it lacks from the cave it replaces.

    A blend on both sides keeps every mix of either; the recipe is the side's that made it last,
    and a mix tasted on one side only keeps that tasting. A blend deleted on one side comes back.
    """
    out: list[Blend] = []
    mine = {b.uuid.lower(): b for b in here if b.uuid}
    for blend in coming:
        other = mine.pop(blend.uuid.lower(), None) if blend.uuid else None
        if other is None:
            out.append(blend)
            continue
        held = {m.uuid: m for m in other.made}
        made = [held[m.uuid] if not m.verdict and m.uuid in held and held[m.uuid].verdict else m for m in blend.made]
        known = {m.uuid for m in blend.made}
        lacking = [m for m in other.made if m.uuid not in known]
        # Mixes are dated by the day: on the same day, the side that already held the other's latest mix made its own after it.
        ahead = bool(lacking) and bool(blend.made) and blend.made[0].uuid in held
        made = lacking + made if ahead else made + lacking
        recipe = other if (_latest(other), ahead) > (_latest(blend), False) else blend
        out.append(Blend(uuid=blend.uuid, name=blend.name, ingredients=recipe.ingredients,
                         made=sorted(made, key=lambda m: m.iso_date, reverse=True)))
    out += [b for b in here if b.uuid and b.uuid.lower() in mine]
    return out
