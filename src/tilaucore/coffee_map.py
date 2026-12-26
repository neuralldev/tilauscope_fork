# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (c) 2025-2026 Tilau
# This file is part of TilauScope.

"""Where the coffees of the library come from, for the world map of BeanCave."""

from __future__ import annotations

import json
import re
from collections.abc import Iterable
from dataclasses import dataclass, field
from functools import lru_cache

from tilaucore.beans import GreenBean
from tilaucore.data_files import COFFEE_MAP_JSON


@dataclass(frozen=True)
class Country:
    name: str                        # as in the app's country list
    at: tuple[float, float]          # a point well inside its largest land
    rings: tuple[tuple[float, ...], ...]   # x, y, x, y… in map units


@dataclass
class Origin:
    """What the library holds from one country."""
    beans: list[int] = field(default_factory=list)   # indices in the library
    stock_g: float = 0.0


@lru_cache(maxsize=1)
def countries() -> dict[str, Country]:
    data = json.loads(COFFEE_MAP_JSON.read_text(encoding='utf-8'))
    return {c['name']: Country(c['name'], tuple(c['at']), tuple(tuple(r) for r in c['rings']))
            for c in data['countries']}


def countries_of(text: str, names: Iterable[str]) -> list[str]:
    """The countries a bean's country field names: one, or several for a blend written « Brazil / Ethiopia »."""
    known = {name.casefold(): name for name in names}
    whole = known.get(text.strip().casefold())
    if whole:
        return [whole]
    found = [known.get(part.strip().casefold()) for part in re.split(r'[/,;+&|]', text)]
    return list(dict.fromkeys(name for name in found if name))


def stock_of(bean: GreenBean) -> float:
    return max(0.0, float(bean.weight_left or 0.0))


def by_country(beans: Iterable[tuple[int, GreenBean]], names: Iterable[str]) -> dict[str, Origin]:
    """Country → its coffees. A blend is in each of its countries, with its whole stock."""
    names = list(names)
    origins: dict[str, Origin] = {}
    for index, bean in beans:
        for name in countries_of(bean.country or '', names):
            origin = origins.setdefault(name, Origin())
            origin.beans.append(index)
            origin.stock_g += stock_of(bean)
    return origins
