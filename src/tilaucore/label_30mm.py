# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (c) 2026 Tilau
# This file is part of TilauScope.

"""The 30 mm roast label, laid out once for the desktop and the tablet.

Five templates, chosen in the settings (Tilau, 2026-12-14): Essential, Rest, Flavours, Gift and
Roaster. All share one signature: the country over the coffee's name in bold, and a black band
at the foot with a bean, the roast level as a gauge and its name, and the roast date.

The layout is computed here on Pillow's own measures of the label fonts (data/label_metrics.json,
written by tools/gen_label_metrics.py), and returned as a list of drawing operations on the
384 × 240 dot label. The desktop paints them with Pillow, the tablet on a canvas: neither lays
anything out, so both print the same label. Texts are marked for translation (QT_TRANSLATE_NOOP):
the desktop passes its translate, the tablet prints them in English.
"""

from __future__ import annotations

import json
from collections.abc import Callable
from datetime import date, timedelta
from functools import cache
from pathlib import Path
from typing import Any

from tilaucore.bean_qualifiers import QT_TRANSLATE_NOOP
from tilaucore.beans import GreenBean
from tilaucore.rest_window import destination_of, rest_window
from tilaucore.roast_colour import AGTRON_SCALES, agtron_scale_for, agtron_text, roast_agtron
from tilaucore.roast_label import label_data

Text = tuple[str, str]
Op = dict[str, Any]

TEMPLATES: tuple[str, ...] = ("essential", "rest", "flavours", "gift", "roaster")
DEFAULT_TEMPLATE = "essential"
TEMPLATE_NAMES: dict[str, Text] = {
    "essential": QT_TRANSLATE_NOOP("tilauscope_label", "Essential"),
    "rest": QT_TRANSLATE_NOOP("tilauscope_label", "Rest"),
    "flavours": QT_TRANSLATE_NOOP("tilauscope_label", "Flavours"),
    "gift": QT_TRANSLATE_NOOP("tilauscope_label", "Gift"),
    "roaster": QT_TRANSLATE_NOOP("tilauscope_label", "Roaster"),
}
TEMPLATE_HINTS: dict[str, Text] = {
    "essential": QT_TRANSLATE_NOOP("tilauscope_label", "Name, date, level, QR"),
    "rest": QT_TRANSLATE_NOOP("tilauscope_label", "When to brew it"),
    "flavours": QT_TRANSLATE_NOOP("tilauscope_label", "The notes, large"),
    "gift": QT_TRANSLATE_NOOP("tilauscope_label", "To give away"),
    "roaster": QT_TRANSLATE_NOOP("tilauscope_label", "The roast's figures"),
}
# The level names of AGTRON_SCALES, as the label prints them.
LEVEL_NAMES: dict[str, Text] = {
    "Extremely Dark": QT_TRANSLATE_NOOP("tilauscope_label", "Extremely Dark"),
    "Very Dark": QT_TRANSLATE_NOOP("tilauscope_label", "Very Dark"),
    "Dark": QT_TRANSLATE_NOOP("tilauscope_label", "Dark"),
    "Medium Dark": QT_TRANSLATE_NOOP("tilauscope_label", "Medium Dark"),
    "Medium": QT_TRANSLATE_NOOP("tilauscope_label", "Medium"),
    "Medium Light": QT_TRANSLATE_NOOP("tilauscope_label", "Medium Light"),
    "Light": QT_TRANSLATE_NOOP("tilauscope_label", "Light"),
    "Very Light": QT_TRANSLATE_NOOP("tilauscope_label", "Very Light"),
}
_READY_FROM = QT_TRANSLATE_NOOP("tilauscope_label", "Ready to brew from")
_BEST = QT_TRANSLATE_NOOP("tilauscope_label", "at its best {0}")
_UNTIL = QT_TRANSLATE_NOOP("tilauscope_label", "good until {0}")
_DENSITY = QT_TRANSLATE_NOOP("tilauscope_label", "density {0}")
_COLOUR = QT_TRANSLATE_NOOP("tilauscope_label", "Colour")
_TIME = QT_TRANSLATE_NOOP("tilauscope_label", "Time")
_DEVELOPMENT = QT_TRANSLATE_NOOP("tilauscope_label", "Development")
_LOSS = QT_TRANSLATE_NOOP("tilauscope_label", "Loss")
_DRYING = QT_TRANSLATE_NOOP("tilauscope_label", "Drying {0}")
_MAILLARD = QT_TRANSLATE_NOOP("tilauscope_label", "Maillard {0}")

W, H = 384, 240            # 50 × 30 mm at 203 dpi; the print head is 384 dots wide
PAD = 14                   # left and right margin
TOP = 10
BAND_H = 36
BAND_Y = H - BAND_H
BODY_BOTTOM = BAND_Y - 8
QR_SIZE = 99               # 33 modules × 3 dots: the record's URL at level M
BLACK, WHITE = 0, 1


def _english(text: Text) -> str:
    return text[1]


def template_of(value: str) -> str:
    """A stored template, or the default one when it is not (or no longer) a template."""
    return value if value in TEMPLATES else DEFAULT_TEMPLATE


# ── Measures ────────────────────────────────────────────────────────────────

@cache
def _metrics() -> dict:
    return json.loads((Path(__file__).parent / "data" / "label_metrics.json").read_text(encoding="utf-8"))


def _glyph(ch: str, font: str) -> list[int]:
    known = _metrics()["glyphs"][font].get(ch)
    if known:
        return known
    size = int(font.lstrip("b"))                       # a character Pillow was not asked about (CJK…)
    return [size, size, _metrics()["ascent"][font]]


def width(text: str, font: str) -> int:
    """textbbox()[2]: the pen's end or the furthest ink, whichever is further right."""
    pen = right = 0
    for ch in text:
        advance, ink_right, _ = _glyph(ch, font)
        right = max(right, pen + ink_right)
        pen += advance
    return max(pen, right)


def line_height(font: str) -> int:
    """From a line's top to the lowest ink of "Ag", plus one dot."""
    return max(_glyph("A", font)[2], _glyph("g", font)[2]) + 1


def cap_top(font: str) -> int:
    """Dots from a line's top to the top of its capitals (Pillow draws from the font's ascent)."""
    size = int(font.lstrip("b"))
    return max(0, _metrics()["ascent"][font] - round(size * 0.73))


def shorten(text: str, font: str, max_w: int) -> str:
    """The text, cut with … when it is wider than max_w."""
    if width(text, font) <= max_w:
        return text
    while text and width(text + "…", font) > max_w:
        text = text[:-1]
    return text.rstrip() + "…"


def fit(text: str, fonts: tuple[str, ...], max_w: int) -> tuple[str, str]:
    """(text, font): the largest font the text fits in, else the smallest with the text cut."""
    for font in fonts:
        if width(text, font) <= max_w:
            return text, font
    return shorten(text, fonts[-1], max_w), fonts[-1]


def wrap(text: str, fonts: tuple[str, ...], max_w: int, max_lines: int) -> tuple[list[str], str]:
    """(lines, font): the largest font the words fit in within max_lines, else the smallest, its last line cut."""
    for font in fonts:
        lines = _wrap_words(text, font, max_w)
        if len(lines) <= max_lines and all(width(line, font) <= max_w for line in lines):
            return lines, font
    font = fonts[-1]
    lines = _wrap_words(text, font, max_w)
    kept = lines[:max_lines]
    kept[-1] = shorten(" ".join([kept[-1], *lines[max_lines:]]), font, max_w) if len(lines) > max_lines \
        else shorten(kept[-1], font, max_w)
    return kept, font


def _wrap_words(text: str, font: str, max_w: int) -> list[str]:
    lines: list[str] = []
    line = ""
    for word in text.split():
        candidate = f"{line} {word}".strip()
        if not line or width(candidate, font) <= max_w:
            line = candidate
        else:
            lines.append(line)
            line = word
    return [*lines, line] if line else lines or [""]


# ── Operations ──────────────────────────────────────────────────────────────

def _text(x: int, y: int, font: str, text: str, ink: int = BLACK) -> Op:
    return {"op": "text", "x": x, "y": y, "font": font, "text": text, "ink": ink}


def _rect(x: int, y: int, w: int, h: int, ink: int = BLACK) -> Op:
    return {"op": "rect", "x": x, "y": y, "w": w, "h": h, "ink": ink}


def _frame(x: int, y: int, w: int, h: int, line: int = 2) -> list[Op]:
    return [_rect(x, y, w, line), _rect(x, y + h - line, w, line), _rect(x, y, line, h), _rect(x + w - line, y, line, h)]


def _hatch(x: int, y: int, w: int, h: int) -> list[Op]:
    """Upright stripes: a lighter black that stays black or white on the thermal head."""
    return [_rect(sx, y, 2, h) for sx in range(x + 2, x + w - 1, 6)]


# ── What the label says ─────────────────────────────────────────────────────

def roast_date(data: dict) -> date | None:
    try:
        return date.fromisoformat(str(data.get("roastisodate") or "")[:10])
    except ValueError:
        return None


def agtron_of(data: dict) -> tuple[float, str]:
    def number(key: str) -> float:
        value = data.get(key)
        return float(value) if isinstance(value, (int, float)) else 0.0
    return roast_agtron(number("ground_color"), number("whole_color"), str(data.get("color_system") or ""))


def destination(data: dict, bean: GreenBean) -> str:
    snapshot = data.get("tilau_roast_plan_snapshot")
    recorded = (snapshot.get("destination") if isinstance(snapshot, dict) else None) \
        or data.get("tilau_roast_destination") or ""
    return destination_of(str(recorded), bean.destination)[0]


def _notes(tasted: list[str], bean: GreenBean) -> list[str]:
    """The three first notes found in the cup, else the coffee's own (Tilau, 2026-12-14)."""
    source = [n.strip() for n in tasted if n.strip()] or \
        [n.strip().rstrip(".") for n in (bean.flavour_notes or "").split(",") if n.strip()]
    return [_capitalised(n) for n in source[:3]]


def _capitalised(note: str) -> str:
    """First letter upper case, unless that changes the letter itself: µ would turn
    into the Greek capital Μ, ß into SS."""
    first = note[:1]
    upper = first.upper()
    if first == "µ" or len(upper) != 1:
        return note
    return upper + note[1:]


def _mmss(seconds: float) -> str:
    s = int(round(seconds))
    return f"{s // 60}:{s % 60:02d}"


def _dm(day: date) -> str:
    return f"{day.day:02d}/{day.month:02d}"


# ── The signature: header and band ──────────────────────────────────────────

def _band(level: str, filled: int, roast_day: date | None) -> list[Op]:
    ops: list[Op] = [_rect(0, BAND_Y, W, BAND_H)]
    # the bean: an upright oval and its crease
    bx, by = PAD, BAND_Y + 8
    ops.append({"op": "ellipse", "x": bx, "y": by, "w": 14, "h": 20, "line": 2, "ink": WHITE})
    ops.append({"op": "line", "points": [[bx + 9, by + 2], [bx + 5, by + 8], [bx + 9, by + 12], [bx + 5, by + 18]],
                "line": 2, "ink": WHITE})
    x = bx + 24
    if filled:
        cell, gap, cy = 9, 2, BAND_Y + (BAND_H - 9) // 2
        for i in range(len(AGTRON_SCALES)):
            if i < filled:
                ops.append(_rect(x, cy, cell, cell, WHITE))
            else:
                ops += [{**o, "ink": WHITE} for o in _frame(x, cy, cell, cell)]
            x += cell + gap
        x += 6
    font = "b16"
    y = BAND_Y + (BAND_H - line_height(font)) // 2
    if roast_day is not None:
        day = f"{roast_day.day:02d}.{roast_day.month:02d}.{roast_day.year % 100:02d}"
        dx = W - PAD - width(day, font)
        ops.append(_text(dx, y, font, day, WHITE))
        right = dx - 10
    else:
        right = W - PAD
    if level and right - x > 20:
        ops.append(_text(x, y, font, shorten(level, font, right - x), WHITE))
    return ops


def _header(origin: str, name: str, x: int, max_w: int, name_fonts: tuple[str, ...], y: int = TOP,
            max_lines: int = 1, centred: bool = False) -> tuple[list[Op], int]:
    """The country over the name; returns the operations and the y under them."""
    ops: list[Op] = []
    def place(text: str, font: str, at: int) -> None:
        ops.append(_text(x + (max_w - width(text, font)) // 2 if centred else x, at, font, text))
    if origin:
        text, font = fit(origin, ("14",), max_w)
        place(text, font, y)
        y += line_height(font) + 1
    lines, font = wrap(name, name_fonts, max_w, max_lines)
    for line in lines:
        place(line, font, y - cap_top(font) // 2)
        y += line_height(font)
    return ops, y


# ── The five templates ──────────────────────────────────────────────────────

def layout(template: str, bean: GreenBean, data: dict, tasted_notes: list[str] | None = None,
           qr_url: str = "", translate: Callable[[Text], str] = _english) -> dict:
    """The label's drawing operations: {"w", "h", "template", "ops"}.

    ValueError when Dry end, First crack or Drop is not marked (label_data), as on the desktop.
    """
    template = template_of(template)
    roast_data, _qr, phases = label_data(bean, data, lambda: "")
    agtron, basis = agtron_of(data)
    scale = agtron_scale_for(agtron) if agtron > 0 else None
    level = translate(LEVEL_NAMES[scale.name]) if scale else ""
    filled = len(AGTRON_SCALES) - AGTRON_SCALES.index(scale) if scale else 0
    roast_day = roast_date(data)
    origin = " · ".join(part for part in (bean.country, bean.farm) if part)
    notes = _notes(tasted_notes or [], bean)

    ops: list[Op] = []
    body_w = W - 2 * PAD
    if template == "essential":
        text_w = body_w - (QR_SIZE + 12 if qr_url else 0)
        details = " · ".join(p for p in (bean.process, f"{bean.altitude} m" if bean.altitude > 0 else "") if p)
        head, y = _header(origin, bean.name, PAD, text_w, ("b36", "b32", "b28", "b24"), max_lines=2)
        block: list[Op] = list(head)
        if details:
            text, font = fit(details, ("16", "14"), text_w)
            block.append(_text(PAD, y + 4, font, text))
            y += 4 + line_height(font)
        shift = max(0, (BODY_BOTTOM - TOP - (y - TOP)) // 2)
        ops += [{**o, "y": o["y"] + shift} for o in block]
        if qr_url:
            ops.append({"op": "qr", "x": W - PAD - QR_SIZE, "y": TOP + (BODY_BOTTOM - TOP - QR_SIZE) // 2,
                        "size": QR_SIZE, "data": qr_url})

    elif template == "rest":
        head, y = _header(origin, bean.name, PAD, body_w, ("b22", "b20", "b18"))
        ops += head
        window = rest_window(agtron, -1, destination(data, bean) == "espresso")
        if roast_day is not None:
            y += 6
            ops.append(_text(PAD, y, "14", fit(translate(_READY_FROM), ("14",), body_w)[0]))
            y += line_height("14")
            ready = _dm(roast_day + timedelta(days=window.ready_day))
            ops.append(_text(PAD, y - cap_top("b36") // 2, "b36", ready))
            y += line_height("b36") + 4
            bar_h = 16
            rest_w = round(body_w * window.ready_day / window.peak_end_day)
            ops += _hatch(PAD, y, rest_w, bar_h)
            ops.append(_rect(PAD + rest_w, y, body_w - rest_w, bar_h))
            peak_x = PAD + round(body_w * window.peak_day / window.peak_end_day)
            ops.append(_rect(peak_x - 1, y + 3, 2, bar_h - 6, WHITE))
            ops += _frame(PAD, y, body_w, bar_h)
            y += bar_h + 3
            best = translate(_BEST).format(_dm(roast_day + timedelta(days=window.peak_day)))
            until = translate(_UNTIL).format(_dm(roast_day + timedelta(days=window.peak_end_day)))
            ops.append(_text(PAD, y, "13", shorten(best, "13", body_w // 2 - 4)))
            until = shorten(until, "13", body_w // 2 - 4)
            ops.append(_text(W - PAD - width(until, "13"), y, "13", until))

    elif template == "flavours":
        head, y = _header(origin, bean.name, PAD, body_w, ("b22", "b20", "b18"))
        ops += head
        ops.append(_rect(PAD, y + 2, body_w, 2))
        top = y + 8
        if notes:
            sized = [fit(n, ("b28", "b24", "b20"), body_w) for n in notes]
            font = min((f for _, f in sized), key=lambda f: int(f.lstrip("b")))   # the smallest, for an even column
            lines = [shorten(n, font, body_w) for n in notes]
            total = len(lines) * line_height(font)
            y = top + max(0, (BODY_BOTTOM - top - total) // 2)
            for line in lines:
                ops.append(_text(PAD, y - cap_top(font) // 2, font, line))
                y += line_height(font)

    elif template == "gift":
        details = " · ".join(p for p in (bean.country, bean.farm, f"{bean.altitude} m" if bean.altitude > 0 else "") if p)
        head, y = _header("", bean.name, PAD, body_w, ("b28", "b24", "b22"), max_lines=2, centred=True)
        block = list(head)
        if details:
            text, font = fit(details, ("14", "13"), body_w)
            block.append(_text(PAD + (body_w - width(text, font)) // 2, y + 2, font, text))
            y += 2 + line_height(font)
        if notes:
            block.append(_rect(W // 2 - 23, y + 6, 46, 2))
            y += 14
            text, font = fit(", ".join(notes), ("16", "14", "13"), body_w)
            block.append(_text(PAD + (body_w - width(text, font)) // 2, y, font, text))
            y += line_height(font)
        shift = max(0, (BODY_BOTTOM - TOP - (y - TOP)) // 2)
        ops += [{**o, "y": o["y"] + shift} for o in block]

    else:  # roaster
        density = roast_data["Density"]
        line = " · ".join(p for p in (bean.country,
                                      translate(_DENSITY).format(density) if density not in ("", "-", "0", "0.0") else "")
                          if p)
        head, y = _header(line, bean.name, PAD, body_w, ("b20", "b18"))
        ops += head
        y += 4
        grid_w = body_w - (QR_SIZE + 10 if qr_url else 0)
        tile_w, tile_h, gap = (grid_w - 6) // 2, 42, 6
        loss = roast_data["Weight Loss"].replace(" %", "").strip()
        tiles = [(_COLOUR, f"{agtron_text(agtron, basis)} Agtron" if agtron > 0 else "–"),
                 (_TIME, _mmss(phases["total"])),
                 (_DEVELOPMENT, _mmss(phases["development"])),
                 (_LOSS, f"{loss} %" if loss not in ("", "N/A") else "–")]
        grid_top = y
        for i, (label, value) in enumerate(tiles):
            tx, ty = PAD + (i % 2) * (tile_w + gap), grid_top + (i // 2) * (tile_h + gap)
            ops += _frame(tx, ty, tile_w, tile_h)
            ops.append(_text(tx + 6, ty + 3, "13", shorten(translate(label), "13", tile_w - 10)))
            text, font = fit(value, ("b18", "b16", "b14"), tile_w - 10)
            ops.append(_text(tx + 6, ty + 19, font, text))
        if qr_url:
            ops.append({"op": "qr", "x": W - PAD - QR_SIZE, "y": grid_top + (2 * tile_h + gap - QR_SIZE) // 2,
                        "size": QR_SIZE, "data": qr_url})
        y = grid_top + max(2 * tile_h + gap, QR_SIZE if qr_url else 0) + 6
        bar_h = BODY_BOTTOM - y
        if bar_h >= 14:
            bar_h = min(bar_h, 20)
            dry_w = round(body_w * phases["drying"] / phases["total"])
            mai_w = round(body_w * phases["maillard"] / phases["total"])
            ops.append(_rect(PAD + dry_w, y, mai_w, bar_h))
            ops += _hatch(PAD + dry_w + mai_w, y, body_w - dry_w - mai_w, bar_h)
            ops += _frame(PAD, y, body_w, bar_h)
            ty = y + (bar_h - line_height("13")) // 2
            for x0, w0, words, ink in ((PAD, dry_w, translate(_DRYING).format(_mmss(phases["drying"])), BLACK),
                                       (PAD + dry_w, mai_w, translate(_MAILLARD).format(_mmss(phases["maillard"])), WHITE)):
                if width(words, "13") <= w0 - 10:
                    ops.append(_text(x0 + 5, ty, "13", words, ink))

    ops += _band(level, filled, roast_day)
    return {"w": W, "h": H, "template": template, "ops": ops}


# ── A blend of two or three roasts ──────────────────────────────────────────

_BLEND_READY = QT_TRANSLATE_NOOP("tilauscope_label", "ready {0}")
BLEND_MIN, BLEND_MAX = 2, 3


def blend_notes(bean: GreenBean, data: dict, tasted: list[str]) -> list[str]:
    """The notes a roast has on a blend label: tasted, else the coffee's own, else the
    cupping notes written in the roast itself."""
    notes = _notes(tasted or [], bean)
    if not notes:
        cupping = str(data.get("cuppingnotes") or "").replace("\n", ",")
        notes = _notes([n for n in cupping.split(",") if n.strip()], bean)
    return notes


def blend_layout(parts: list[tuple[GreenBean, dict, int, list[str]]],
                 translate: Callable[[Text], str] = _english) -> dict:
    """The label of roasts mixed after roasting: one row per roast — its coffee, its share
    of the blend and, under it, its country and tasting notes — and the black band with the
    day the blend is ready to brew and the date of its youngest roast.

    parts: (bean, roast data, share in %, notes tasted in the cup) for each roast, 2 or 3 of
    them, in the order printed. Without tasted notes, the coffee's own notes are used,
    else the cupping notes of the roast.
    With 3 roasts there is room for one line only: the notes, else the country.
    The blend is ready when its last roast is: the latest of their ready days.
    """
    if not BLEND_MIN <= len(parts) <= BLEND_MAX:
        raise ValueError(f"a blend label takes {BLEND_MIN} to {BLEND_MAX} roasts, not {len(parts)}")
    n = len(parts)
    body_w = W - 2 * PAD
    row_h = (BODY_BOTTOM - TOP) // n
    name_fonts = ("b24", "b22", "b20", "b18") if n == 2 else ("b20", "b18", "b16")
    share_font = "b24" if n == 2 else "b20"
    detail_fonts = ("16", "14") if n == 2 else ("14", "13")

    ops: list[Op] = []
    roast_days: list[date] = []
    ready_days: list[date] = []
    for i, (bean, data, share, tasted) in enumerate(parts):
        agtron, _basis = agtron_of(data)
        roast_day = roast_date(data)
        if roast_day is not None:
            roast_days.append(roast_day)
            window = rest_window(agtron, -1, destination(data, bean) == "espresso")
            ready_days.append(roast_day + timedelta(days=window.ready_day))

        share_txt = f"{int(share)} %"
        share_w = width(share_txt, share_font)
        name_w = body_w - share_w - 10
        name, name_font = fit(bean.name or "", name_fonts, name_w)
        notes = ", ".join(blend_notes(bean, data, tasted))
        country = (bean.country or "").strip()
        wanted = [t for t in (country, notes) if t] if n == 2 else [notes or country]
        details = [fit(t, detail_fonts, body_w) for t in wanted if t]

        block_h = line_height(name_font) + sum(2 + line_height(f) for _t, f in details)
        top = TOP + i * row_h + max(0, (row_h - block_h) // 2)
        ops.append(_text(PAD, top - cap_top(name_font) // 2, name_font, name))
        ops.append(_text(W - PAD - share_w, top - cap_top(share_font) // 2, share_font, share_txt))
        y = top + line_height(name_font)
        for txt, font in details:
            ops.append(_text(PAD, y + 2, font, txt))
            y += 2 + line_height(font)
        if i < n - 1:
            ops.append(_rect(PAD, TOP + (i + 1) * row_h - 1, body_w, 2))

    ready = translate(_BLEND_READY).format(_dm(max(ready_days))) if ready_days else ""
    ops += _band(ready, 0, max(roast_days) if roast_days else None)
    return {"w": W, "h": H, "template": "blend", "ops": ops}


# ── A sample, for the settings' thumbnails ──────────────────────────────────

SAMPLE_DAY = date(2026, 12, 14)   # fixed: a thumbnail, and a doc capture of it, are the same every day


def sample(template: str, translate: Callable[[Text], str] = _english, qr: bool = True) -> dict:
    """The template on a made-up coffee, as the settings show it."""
    bean = GreenBean(name="Hambela Natural", country="Ethiopia", farm="Guji", process="Natural", altitude=2100,
                     density=805, flavour_notes="blueberry, jasmine, cocoa")
    data = {"roastisodate": SAMPLE_DAY.isoformat(), "ground_color": 75, "color_system": "Agtron",
            "computed": {"DRY_time": 240, "FCs_time": 515, "DROP_time": 580, "totaltime": 580,
                         "weight_loss": 13.4, "weightin": 250, "weightout": 216.5}}
    return layout(template, bean, data, [], "http://tilauscope.local:8123/roast/sample" if qr else "", translate)


def blend_sample(translate: Callable[[Text], str] = _english) -> dict:
    """The blend label on two made-up roasts, as the settings show it."""
    data = {"roastisodate": SAMPLE_DAY.isoformat(), "ground_color": 75, "color_system": "Agtron"}
    first = GreenBean(name="Hambela Natural", country="Ethiopia", flavour_notes="blueberry, jasmine, cocoa")
    second = GreenBean(name="Huila Castillo", country="Colombia", flavour_notes="chocolate, caramel, hazelnut")
    return blend_layout([(first, data, 60, []), (second, data, 40, [])], translate)
