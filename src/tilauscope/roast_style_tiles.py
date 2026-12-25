# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (c) 2026 Tilau
# This file is part of TilauScope.

"""The roasting style, picked on Roast Setup's PLAN tab: one tile per style, each with a sketch of
its burner and air (tilaucore.roast_style.style_choices gives what they show)."""

from __future__ import annotations

from typing import Final

from PyQt6.QtCore import QPointF, QSize, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QPainter, QPaintEvent, QPen, QPolygonF
from PyQt6.QtWidgets import QGridLayout, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from tilauscope.theme_qss import tint
from tilauscope.tilauscope_types import THEME

BURNER: Final = THEME['WARNING']
AIR: Final = THEME['TEAL']
_COLUMNS: Final = 2


class _Sketch(QWidget):
    """Burner and air over the roast, with dry end and first crack dotted."""

    def __init__(self, sketch: dict, enabled: bool, parent: QWidget) -> None:
        super().__init__(parent)
        self._lines = sketch
        self._on = enabled
        self.setFixedSize(QSize(104, 52))
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)

    def paintEvent(self, _event: QPaintEvent) -> None:  # noqa: N802  (Qt override)
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(QPen(QColor(THEME['SURFACE1']), 1, Qt.PenStyle.DotLine))
        for x in (55.0, 92.0):
            p.drawLine(QPointF(x, 3), QPointF(x, 50))
        for key, colour in (("air", AIR), ("burner", BURNER)):
            pen = QPen(QColor(colour if self._on else THEME['SURFACE2']), 2.6)
            pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
            p.setPen(pen)
            points, held = QPolygonF(), None
            for x, value in [*self._lines[key], [1.0, self._lines[key][-1][1]]]:
                px, py = 4 + x * 96, 50 - (value - 25) * 0.78
                if held is not None:
                    points.append(QPointF(px, held))
                points.append(QPointF(px, py))
                held = py
            p.drawPolyline(points)


class _Tile(QPushButton):
    def __init__(self, choice: dict, selected: bool, parent: QWidget) -> None:
        super().__init__(parent)
        enabled = not choice["reason"]
        self.setObjectName("styleTile")
        self.setEnabled(enabled)
        self.setAccessibleName(choice["name"])
        self.setMinimumHeight(74)
        if enabled:
            self.setCursor(Qt.CursorShape.PointingHandCursor)
        border, ground = ((f"1.5px solid {THEME['ACCENT']}", tint('ACCENT', 0.11)) if selected
                          else (f"1.5px {'solid' if enabled else 'dashed'} {THEME['BORDER']}", THEME['SURFACE']))
        self.setStyleSheet(
            f"QPushButton#styleTile {{ background: {ground}; border: {border}; border-radius: 14px; }}"
            f"QPushButton#styleTile:hover:enabled, QPushButton#styleTile:focus {{ border-color: {THEME['ACCENT']}; }}")
        row = QHBoxLayout(self)
        row.setContentsMargins(14, 9, 14, 9)
        row.setSpacing(14)
        row.addWidget(_Sketch(choice["sketch"], enabled, self))
        words = QVBoxLayout()
        words.setSpacing(2)
        name = QLabel(choice["name"])
        name.setStyleSheet(
            f"color: {THEME['ACCENT'] if selected else THEME['TEXT'] if enabled else THEME['OVERLAY1']};"
            "font-size: 14px; font-weight: bold; background: transparent;")
        about = QLabel(choice["reason"] or choice["about"]
                       .replace("<b>", f"<b style='color:{BURNER}'>").replace("<i>", f"<b style='color:{AIR}'>")
                       .replace("</i>", "</b>"))
        about.setWordWrap(True)
        about.setStyleSheet(f"color: {THEME['SUBTEXT'] if enabled else THEME['WARNING']};"
                            "font-size: 12px; background: transparent;")
        words.addStretch()
        for label in (name, about):
            label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)
            words.addWidget(label)
        words.addStretch()
        row.addLayout(words, 1)


class StyleTiles(QWidget):
    """The tiles; `picked` carries the style's key, '' for the usual hand."""

    picked = pyqtSignal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._grid = QGridLayout(self)
        self._grid.setContentsMargins(0, 0, 0, 0)
        self._grid.setSpacing(12)
        self._shown: tuple | None = None
        self.tiles: dict[str, QPushButton] = {}

    def show_choices(self, choices: list[dict], selected: str) -> None:
        """Redraw the tiles when what they say changed."""
        shown = (choices, selected)
        if shown == self._shown:
            return
        self._shown = shown
        focused = next((key for key, tile in self.tiles.items() if tile.hasFocus()), None)
        for tile in self.tiles.values():
            tile.hide()
            self._grid.removeWidget(tile)
            tile.deleteLater()   # it may be the one whose click is being handled
        self.tiles = {}
        for i, choice in enumerate(choices):
            tile = _Tile(choice, choice["key"] == selected, self)
            tile.clicked.connect(lambda _checked=False, key=choice["key"]: self.picked.emit(key))
            self._grid.addWidget(tile, i // _COLUMNS, i % _COLUMNS)
            self._grid.setColumnStretch(i % _COLUMNS, 1)
            self.tiles[choice["key"]] = tile
        if focused in self.tiles:
            self.tiles[focused].setFocus()
