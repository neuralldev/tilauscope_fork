# LICENSE
# This file is part of TilauScope, a fork of Artisan Roaster Scope.
# TilauScope is free software: you can redistribute it and/or modify it under
# the terms of the GNU Affero General Public License as published by the Free
# Software Foundation, either version 3 of the License, or (at your option) any
# later version. It is distributed in the hope that it will be useful, but
# WITHOUT ANY WARRANTY; without even the implied warranty of MERCHANTABILITY or
# FITNESS FOR A PARTICULAR PURPOSE. See the GNU Affero General Public License
# for more details. You should have received a copy of the GNU Affero General
# Public License along with this program. If not, see
# <https://www.gnu.org/licenses/>.

# AUTHOR
# Tilau 2026

"""The coffees of the library on a flat world map: the Map view of the Green Beans tab.

Pure view, like the catalogue list: it shows the same beans and names one by its
green_beans index.
"""

from __future__ import annotations

import logging
import math
from dataclasses import dataclass
from typing import Any, Final

from PyQt6.QtCore import QLocale, QPointF, QRectF, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QFontMetricsF, QPainter, QPainterPath, QPen, QPolygonF, QRegion, QTransform
from PyQt6.QtWidgets import (
    QApplication,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QScrollArea,
    QSizePolicy,
    QToolButton,
    QVBoxLayout,
    QWidget,
)

from tilaucore.coffee_map import Origin, by_country, countries, stock_of
from tilauscope.beancave_catalogue import _SVG_SEARCH, batches_left, search_text, svg_icon, to_roast_order
from tilauscope.theme_qss import mono_family, tint, tooltip_qss
from tilauscope.tilauscope_types import THEME
from tilauscope.widgets.controls import SegmentedControl

_logd = logging.getLogger('tilau')

# x, y, width, height in map units. The first is the whole coffee belt.
_REGIONS: Final = ((0, 0, 1360, 454), (20, 165, 449, 150), (60, 235, 599, 200), (470, 205, 599, 200),
                   (671, 150, 689, 230))
_TROPICS: Final = (138.3, 368.5)     # the Tropics of Cancer and Capricorn, map units
_SMALL_PX: Final = 28                # a country drawn smaller than this…
_REACH_PX: Final = 14                # …is also picked this close to its centre
_LABEL_H: Final = 28
_SHELF_H: Final = 122
_SVG_LIST = "M8 6h12M8 12h12M8 18h12M4 6h.01M4 12h.01M4 18h.01"
_SVG_MAP = "M9 4L3 6.5v13L9 17l6 3 6-2.5v-13L15 7 9 4zM9 4v13M15 7v13"


def weight_text(grams: float) -> str:
    """'480 g', '1.6 kg' in the interface language."""
    return f"{grams:.0f} g" if grams < 1000 else f"{QLocale().toString(grams / 1000, 'f', 1)} kg"


@dataclass
class _Label:
    name: str
    anchor: QPointF
    rect: QRectF


class WorldMap(QWidget):
    """The map itself: countries to pick, and a label at sea for each one the library holds."""

    countryClicked = pyqtSignal(str)  # noqa: N815 — Qt signal naming

    def __init__(self, producers: list[str], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._producers = frozenset(producers)
        self._origins: dict[str, Origin] = {}
        self._selected = ''
        self._hovered = ''
        self._region = 0
        self._labels: list[_Label] = []
        self._placed_for: tuple | None = None     # what the labels were placed for
        self._paths: dict[str, QPainterPath] = {}
        for country in countries().values():
            path = QPainterPath()
            path.setFillRule(Qt.FillRule.OddEvenFill)
            for ring in country.rings:
                path.addPolygon(QPolygonF([QPointF(x, y) for x, y in zip(ring[::2], ring[1::2], strict=True)]))
                path.closeSubpath()
            self._paths[country.name] = path
        # Small countries come last: drawn over their neighbours.
        self._by_size = sorted(self._paths, key=lambda n: -max(self._paths[n].boundingRect().width(),
                                                               self._paths[n].boundingRect().height()))
        self.setMouseTracking(True)
        self.setMinimumHeight(110)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Expanding)

    # ── what it shows ────────────────────────────────────────────────────────
    def set_origins(self, origins: dict[str, Origin]) -> None:
        self._origins = origins
        self._placed_for = None
        self.update()

    def set_selected(self, name: str) -> None:
        self._selected = name
        self.update()

    def set_region(self, index: int) -> None:
        self._region = index
        self._hovered = ''
        self.update()

    # ── geometry ─────────────────────────────────────────────────────────────
    def _transform(self) -> QTransform:
        x, y, w, h = _REGIONS[self._region]
        scale = min(self.width() / w, self.height() / h)
        return QTransform(scale, 0, 0, scale, self.width() / 2 - (x + w / 2) * scale,
                          self.height() / 2 - (y + h / 2) * scale)

    def _pickable(self, name: str) -> bool:
        return name in self._producers or name in self._origins

    def country_at(self, pos: QPointF) -> str:
        """The country under the pointer — or the small one right beside it."""
        for label in self._labels:
            if label.rect.contains(pos):
                return label.name
        transform = self._transform()
        point = transform.inverted()[0].map(pos)
        under = next((name for name in reversed(self._by_size)
                      if self._pickable(name) and self._paths[name].contains(point)), '')
        if under and self._extent(transform, under) < 2 * _SMALL_PX:
            return under     # aimed at: a neighbour's reach does not take it
        near, nearest = under, float(_REACH_PX)
        for name in self._by_size:
            if self._pickable(name) and self._extent(transform, name) < _SMALL_PX:
                centre = transform.map(self._paths[name].boundingRect().center())
                distance = math.hypot(pos.x() - centre.x(), pos.y() - centre.y())
                if distance < nearest:
                    near, nearest = name, distance
        return near

    def _extent(self, transform: QTransform, name: str) -> float:
        """How large the country is drawn, in pixels."""
        box = self._paths[name].boundingRect()
        return max(box.width(), box.height()) * transform.m11()

    def _label_font(self, bold: bool = False) -> QFont:
        font = QFont(mono_family() if bold else self.font().family())
        font.setPixelSize(13)
        font.setWeight(QFont.Weight.Bold if bold else QFont.Weight.DemiBold)
        return font

    def _label_texts(self, name: str) -> tuple[str, str]:
        stock = self._origins[name].stock_g
        return (QFontMetricsF(self._label_font()).elidedText(name, Qt.TextElideMode.ElideRight, 150),
                weight_text(stock) if stock > 0 else QApplication.translate("tilauscope_beancave", "empty"))

    def _place_labels(self, transform: QTransform) -> None:
        """Put each label on the nearest free spot that covers no country one can pick.

        A country left without a free spot keeps its dot, and its name on hover.
        """
        key = (self.width(), self.height(), self._region)
        if self._placed_for == key:
            return
        self._placed_for = key
        self._labels = []
        area = QRectF(self.rect()).adjusted(6, 6, -6, -6)
        taken = QRegion()       # the countries to leave clear
        for name in self._by_size:
            if self._pickable(name):
                if self._extent(transform, name) < _SMALL_PX:
                    box = transform.mapRect(self._paths[name].boundingRect()).adjusted(-4, -4, 4, 4)
                    taken += QRegion(box.toAlignedRect())
                else:
                    for polygon in transform.map(self._paths[name]).toSubpathPolygons():
                        taken += QRegion(polygon.toPolygon())
        rects: list[QRectF] = []
        lines: list[tuple[QPointF, QPointF]] = []
        shown = [(n, transform.map(QPointF(*countries()[n].at))) for n in self._origins]
        for name, anchor in sorted((s for s in shown if area.contains(s[1])), key=lambda s: s[1].x()):
            country, stock = self._label_texts(name)
            width = (QFontMetricsF(self._label_font()).horizontalAdvance(country)
                     + QFontMetricsF(self._label_font(bold=True)).horizontalAdvance(stock) + 30)
            for step in range(272):
                reach, angle = 22 + 15 * (step // 16), math.tau * (step % 16) / 16
                centre = QPointF(anchor.x() + math.cos(angle) * (reach + width / 2),
                                 anchor.y() + math.sin(angle) * (reach + _LABEL_H / 2))
                rect = QRectF(centre.x() - width / 2, centre.y() - _LABEL_H / 2, width, _LABEL_H)
                end = _edge_point(rect, anchor)
                if (area.contains(rect)
                        and not taken.intersects(rect.toAlignedRect())
                        and not any(rect.adjusted(-6, -5, 6, 5).intersects(other) for other in rects)
                        and not any(_crosses(anchor, end, other) for other in rects)
                        and not any(_crosses(a, b, rect) for a, b in lines)):
                    rects.append(rect)
                    lines.append((anchor, end))
                    self._labels.append(_Label(name, anchor, rect))
                    break

    # ── drawing ──────────────────────────────────────────────────────────────
    def paintEvent(self, event) -> None:  # noqa: N802
        del event
        painter = QPainter(self)
        try:
            self._draw(painter)
        except Exception:  # noqa: BLE001  pylint: disable=broad-except
            _logd.exception("coffee map not drawn")   # out of a Qt virtual it would close the app
        finally:
            painter.end()

    def _draw(self, painter: QPainter) -> None:
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        frame = QPainterPath()
        frame.addRoundedRect(QRectF(self.rect()), 12, 12)
        painter.setClipPath(frame)
        painter.fillRect(self.rect(), QColor(THEME['SURFACE']))
        transform = self._transform()
        self._place_labels(transform)

        top, bottom = (transform.map(QPointF(0, y)).y() for y in _TROPICS)
        belt = QColor(THEME['ACCENT'])
        belt.setAlphaF(0.04)
        painter.fillRect(QRectF(0, top, self.width(), bottom - top), belt)

        painter.setTransform(transform)
        border = QPen(QColor(THEME['SURFACE']), 0.8)
        border.setCosmetic(True)
        lit = QPen(QColor(THEME['TEXT']), 1.8)
        lit.setCosmetic(True)
        land = QColor(THEME['BORDER'])
        land.setAlphaF(0.65)
        stocked = QColor(THEME['SUCCESS'])
        stocked.setAlphaF(0.6)
        painter.setPen(border)
        front = [n for n in (self._hovered, self._selected) if n in self._paths]
        for name in [n for n in self._by_size if n not in front] + front:
            origin = self._origins.get(name)
            if name == self._selected:
                fill = QColor(THEME['ACCENT'])
            elif origin is not None:
                fill = stocked if origin.stock_g > 0 else QColor(THEME['OVERLAY0'])
            else:
                fill = QColor(THEME['SURFACE1']) if name in self._producers else land
            painter.setPen(lit if name in front else border)
            painter.setBrush(fill)
            painter.drawPath(self._paths[name])
        painter.resetTransform()

        labelled = {label.name for label in self._labels}
        for label in self._labels:
            self._draw_label(painter, label)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(THEME['TEXT']))
        for name in self._origins.keys() - labelled:
            painter.drawEllipse(transform.map(QPointF(*countries()[name].at)), 4, 4)
        if self._hovered:
            self._draw_hover(painter)

    def _draw_label(self, painter: QPainter, label: _Label) -> None:
        on = label.name == self._selected
        stock = self._origins[label.name].stock_g
        painter.setPen(QPen(QColor(THEME['ACCENT' if on else 'OVERLAY2']), 1.2))
        painter.drawLine(label.anchor, _edge_point(label.rect, label.anchor))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(THEME['TEXT']))
        painter.drawEllipse(label.anchor, 4, 4)
        painter.setPen(QPen(QColor(THEME['ACCENT' if on else 'SURFACE2']), 1))
        painter.setBrush(QColor(THEME['ACCENT' if on else 'BG']))
        painter.drawRoundedRect(label.rect, _LABEL_H / 2, _LABEL_H / 2)
        country, weight = self._label_texts(label.name)
        inner = label.rect.adjusted(12, 0, -12, 0)
        painter.setFont(self._label_font())
        painter.setPen(QColor(THEME['CRUST' if on else 'TEXT']))
        painter.drawText(inner, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, country)
        painter.setFont(self._label_font(bold=True))
        painter.setPen(QColor(THEME['CRUST' if on else 'SUCCESS' if stock > 0 else 'SUBTEXT']))
        painter.drawText(inner, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, weight)

    def _draw_hover(self, painter: QPainter) -> None:
        font = self._label_font()
        font.setPixelSize(15)
        width = QFontMetricsF(font).horizontalAdvance(self._hovered) + 32
        rect = QRectF((self.width() - width) / 2, 10, width, 32)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor(THEME['TEXT']))
        painter.drawRoundedRect(rect, 16, 16)
        painter.setFont(font)
        painter.setPen(QColor(THEME['CRUST']))
        painter.drawText(rect, Qt.AlignmentFlag.AlignCenter, self._hovered)

    # ── pointer ──────────────────────────────────────────────────────────────
    def _hover(self, name: str) -> None:
        if name != self._hovered:
            self._hovered = name
            self.setCursor(Qt.CursorShape.PointingHandCursor if name else Qt.CursorShape.ArrowCursor)
            self.update()

    def mouseMoveEvent(self, event) -> None:  # noqa: N802
        self._hover(self.country_at(event.position()))

    def leaveEvent(self, event) -> None:  # noqa: N802
        self._hover('')
        super().leaveEvent(event)

    def mousePressEvent(self, event) -> None:  # noqa: N802
        # Accepted: passed up, the press would start dragging the window.
        event.accept()
        if event.button() == Qt.MouseButton.LeftButton:
            name = self.country_at(event.position())
            if name:
                self.countryClicked.emit(name)


def _edge_point(rect: QRectF, point: QPointF) -> QPointF:
    """The point of the rect closest to `point`."""
    return QPointF(max(rect.left(), min(rect.right(), point.x())), max(rect.top(), min(rect.bottom(), point.y())))


def _crosses(start: QPointF, end: QPointF, rect: QRectF) -> bool:
    span = QRectF(start, end).normalized().adjusted(-1, -1, 1, 1)
    return span.intersects(rect) and any(rect.contains(start + (end - start) * (i / 24)) for i in range(25))


class ViewSwitch(QWidget):
    """List | Map, icons alone, the view shown lit."""

    mapRequested = pyqtSignal(bool)  # noqa: N815

    def __init__(self, *, map_shown: bool, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        row = QHBoxLayout(self)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(0)
        for is_map, glyph, tip, corners in (
                (False, _SVG_LIST, QApplication.translate("tilauscope_beancave", "My coffees as a list"), "left"),
                (True, _SVG_MAP, QApplication.translate("tilauscope_beancave", "My coffees on the world map"), "right")):
            lit = is_map == map_shown
            button = QToolButton()
            button.setIcon(svg_icon(glyph, THEME['BG' if lit else 'SUBTEXT'], 17))
            button.setFixedSize(38, 38)
            button.setToolTip(tip)
            button.setAccessibleName(tip)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            hover = '' if lit else f"QToolButton:hover {{ background:{THEME['BORDER']}; }}"
            button.setStyleSheet(
                f"QToolButton {{ background:{THEME['ACCENT' if lit else 'SURFACE']};"
                f"border:1px solid {THEME['ACCENT' if lit else 'SURFACE1']};border-radius:0;"
                f"border-top-{corners}-radius:8px;border-bottom-{corners}-radius:8px; }}" + hover + tooltip_qss())
            if not lit:
                button.clicked.connect(lambda _=False, m=is_map: self.mapRequested.emit(m))
            row.addWidget(button)


class _CoffeeCard(QFrame):
    """One coffee under the map: a click opens its sheet."""

    clicked = pyqtSignal(int)

    def __init__(self, index: int, bean, memory: Any, fullest: float, *, with_country: bool) -> None:
        super().__init__()
        self._index = index
        self.setObjectName("coffeeCard")
        self.setFixedWidth(232)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setStyleSheet(
            f"#coffeeCard {{ background:{THEME['SURFACE']};border:1px solid {THEME['BORDER']};border-radius:12px; }}"
            f"#coffeeCard:hover {{ border-color:{THEME['ACCENT']}; }}"
            f"QLabel {{ background:transparent;border:none; }}" + tooltip_qss())
        stock = stock_of(bean)
        lay = QVBoxLayout(self)
        lay.setContentsMargins(14, 9, 14, 9)
        lay.setSpacing(4)
        crop = int(getattr(bean, 'crop', 0) or 0)
        parts = (bean.country if with_country else '', bean.process, str(crop) if crop > 0 else '')
        for text, style in ((bean.name, f"color:{THEME['TEXT']};font-size:15px;font-weight:700;"),
                            (" · ".join(p for p in parts if p), f"color:{THEME['SUBTEXT']};font-size:12px;")):
            label = QLabel(text)
            label.setTextFormat(Qt.TextFormat.PlainText)
            label.setStyleSheet(style)
            label.setToolTip(text)
            label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
            lay.addWidget(label)
        lay.addStretch(1)
        gauge = QHBoxLayout()
        gauge.setSpacing(0)
        share = round(100 * stock / fullest) if fullest > 0 else 0
        for width, colour in ((share, THEME['SUCCESS']), (100 - share, THEME['BORDER'])):
            if width > 0:
                bar = QFrame()
                bar.setFixedHeight(6)
                bar.setStyleSheet(f"background:{colour};border:none;")
                gauge.addWidget(bar, width)
        lay.addLayout(gauge)
        foot = QHBoxLayout()
        foot.setSpacing(8)
        left = QLabel(weight_text(stock) if stock > 0 else
                      QApplication.translate("tilauscope_beancave", "out of stock"))
        left.setStyleSheet(f"color:{THEME['SUCCESS']};font-family:'{mono_family()}';font-size:17px;font-weight:700;"
                           if stock > 0 else f"color:{THEME['SUBTEXT']};font-size:13px;")
        foot.addWidget(left)
        batches = QLabel(batches_left(bean, memory) if stock > 0 else '')
        batches.setStyleSheet(f"color:{THEME['SUBTEXT1']};font-size:12px;")
        foot.addWidget(batches)
        foot.addStretch(1)
        lay.addLayout(foot)

    def mousePressEvent(self, event) -> None:  # noqa: N802
        event.accept()
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit(self._index)


class CoffeeMapPage(QWidget):
    """The Map view: search and regions, the map, and the coffees of the country picked."""

    beanOpened = pyqtSignal(int)  # noqa: N815 — green_beans index
    newBeanRequested = pyqtSignal(str)  # noqa: N815 — from this country

    def __init__(self, producers: list[str], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._producers = producers
        self._beans: list = []
        self._memories: dict[str, Any] = {}
        self._country = ''
        self._stale = True

        root = QVBoxLayout(self)
        root.setContentsMargins(14, 12, 14, 8)
        root.setSpacing(8)

        self.lead_tools = QHBoxLayout()     # the tab adds New bean and the view switch around the search
        self.lead_tools.setSpacing(8)
        self.search_edit = QLineEdit()
        self.lead_tools.addWidget(self.search_edit, 1)
        self.search_edit.setMaximumWidth(360)
        self.search_edit.addAction(svg_icon(_SVG_SEARCH, THEME['OVERLAY2']), QLineEdit.ActionPosition.LeadingPosition)
        self.search_edit.textChanged.connect(self._on_search)
        root.addLayout(self.lead_tools)

        line = QHBoxLayout()
        self.regions = SegmentedControl([
            QApplication.translate("tilauscope_beancave", "World"),
            QApplication.translate("tilauscope_beancave", "Central America"),
            QApplication.translate("tilauscope_beancave", "South America"),
            QApplication.translate("tilauscope_beancave", "Africa"),
            QApplication.translate("tilauscope_beancave", "Asia")], compact=True)
        self.regions.set_current(0)
        line.addWidget(self.regions)
        line.addStretch(1)
        self._totals = QLabel()
        self._totals.setStyleSheet(f"color:{THEME['SUBTEXT']};font-size:13px;background:transparent;")
        line.addWidget(self._totals)
        root.addLayout(line)

        self.map = WorldMap(producers)
        self.regions.changed.connect(self.map.set_region)
        self.map.countryClicked.connect(self._on_country)
        root.addWidget(self.map, 1)

        # Over the map while the library is empty.
        over = QVBoxLayout(self.map)
        self.first_coffee = QFrame()
        self.first_coffee.setObjectName("firstCoffee")
        self.first_coffee.setStyleSheet(
            f"#firstCoffee {{ background:{THEME['BG']};border:1px solid {THEME['SURFACE2']};border-radius:16px; }}")
        self.first_coffee_lay = QVBoxLayout(self.first_coffee)
        self.first_coffee_lay.setContentsMargins(28, 22, 28, 22)
        self.first_coffee_lay.setSpacing(14)
        question = QLabel(QApplication.translate("tilauscope_beancave", "Where does your first coffee come from?"))
        question.setStyleSheet(f"color:{THEME['TEXT']};font-size:19px;font-weight:700;background:transparent;")
        self.first_coffee_lay.addWidget(question)
        over.addWidget(self.first_coffee, 0, Qt.AlignmentFlag.AlignCenter)

        # ── the coffees, under the map ───────────────────────────────────────
        self._shelf = QWidget()
        shelf = QVBoxLayout(self._shelf)
        shelf.setContentsMargins(0, 0, 0, 0)
        shelf.setSpacing(8)
        head = QHBoxLayout()
        head.setSpacing(12)
        self.heading = QLabel()
        self.heading.setStyleSheet(f"color:{THEME['TEXT']};font-size:18px;font-weight:700;background:transparent;")
        self.heading.setFixedHeight(30)
        head.addWidget(self.heading)
        self.all_btn = QPushButton(QApplication.translate("tilauscope_beancave", "All countries"))
        self.all_btn.setIcon(svg_icon("M6 6l12 12M18 6L6 18", THEME['TEXT'], 11, 2.4))
        self.all_btn.setStyleSheet(self._pill('BORDER', 'TEXT'))
        self.all_btn.setFixedHeight(30)
        self.all_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.all_btn.clicked.connect(lambda: self._show_country(''))
        head.addWidget(self.all_btn)
        head.addStretch(1)
        shelf.addLayout(head)

        self._cards_scroll = QScrollArea()
        self._cards_scroll.setWidgetResizable(True)
        self._cards_scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._cards_scroll.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self._cards_scroll.setFixedHeight(_SHELF_H)
        self._cards_scroll.setStyleSheet(f"QScrollArea {{ background:{THEME['BG']};border:none; }}")
        shelf.addWidget(self._cards_scroll)

        self.none_box = QFrame()
        self.none_box.setObjectName("noCoffee")
        self.none_box.setFixedHeight(_SHELF_H)
        self.none_box.setStyleSheet(
            f"#noCoffee {{ background:transparent;border:1px dashed {THEME['SURFACE2']};border-radius:12px; }}")
        none_lay = QHBoxLayout(self.none_box)
        none_lay.setSpacing(18)
        none_lay.addStretch(1)
        self._none_text = QLabel()
        self._none_text.setStyleSheet(f"color:{THEME['SUBTEXT1']};font-size:15px;background:transparent;")
        none_lay.addWidget(self._none_text)
        self.add_from_btn = QPushButton()
        self.add_from_btn.setIcon(svg_icon("M12 5v14M5 12h14", THEME['ACCENT'], 14, 2.4))
        self.add_from_btn.setStyleSheet(self._pill('ACCENT', 'ACCENT', 0.16))
        self.add_from_btn.setFixedHeight(38)
        self.add_from_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.add_from_btn.clicked.connect(lambda: self.newBeanRequested.emit(self._country))
        none_lay.addWidget(self.add_from_btn)
        none_lay.addStretch(1)
        shelf.addWidget(self.none_box)
        root.addWidget(self._shelf)

    @staticmethod
    def _pill(ground: str, text: str, alpha: float = 1.0) -> str:
        return (f"QPushButton {{ background:{tint(ground, alpha)};color:{THEME[text]};border:1px solid transparent;"
                f"border-radius:15px;padding:0 14px;font-size:13px;font-weight:600; }}"
                f"QPushButton:hover {{ border-color:{THEME['ACCENT']}; }}")

    # ── what it shows ────────────────────────────────────────────────────────
    def set_beans(self, beans: list, memories: dict[str, Any]) -> None:
        """The library changed; the page is redrawn now if it is shown, else when it is."""
        self._beans, self._memories = beans, memories
        self._stale = True
        if self.isVisible():
            self._refresh()

    def showEvent(self, event) -> None:  # noqa: N802
        super().showEvent(event)
        if self._stale:
            self._refresh()

    def _memory(self, bean) -> Any:
        return self._memories.get(getattr(bean, 'uuid', '') or '')

    def _refresh(self) -> None:
        self._stale = False
        empty = not self._beans
        for widget, shown in ((self.search_edit, not empty), (self._totals, not empty), (self._shelf, not empty),
                              (self.first_coffee, empty)):
            widget.setVisible(shown)
        if empty:
            self._country = ''
        needle = self.search_edit.text().strip().lower()
        matching = [(i, b) for i, b in enumerate(self._beans) if needle in search_text(b)]
        origins = by_country(matching, countries())
        self.map.set_origins(origins)
        self.map.set_selected(self._country)

        stocked = sum(1 for o in by_country(enumerate(self._beans), countries()).values() if o.stock_g > 0)
        figure = f"<span style=\"color:{THEME['TEXT']};font-family:'{mono_family()}';font-size:17px;font-weight:700\">"
        self._totals.setText(
            f"{figure}{stocked}</span> "
            + (QApplication.translate("tilauscope_beancave", "country") if stocked == 1 else
               QApplication.translate("tilauscope_beancave", "countries"))
            + f"&nbsp;&nbsp;&nbsp;{figure}{weight_text(sum(stock_of(b) for b in self._beans))}</span> "
            + QApplication.translate("tilauscope_beancave", "in the cave"))

        if self._country:
            kept = set(origins[self._country].beans) if self._country in origins else set()
            matching = [(i, b) for i, b in matching if i in kept]
        matching.sort(key=lambda pair: to_roast_order(pair[1], self._memory(pair[1])))
        self.heading.setText(self._country or QApplication.translate("tilauscope_beancave", "All my coffees"))
        self.all_btn.setVisible(bool(self._country))
        self._cards_scroll.setVisible(bool(matching))
        self.none_box.setVisible(not matching)
        self.add_from_btn.setVisible(bool(self._country))
        if self._country:
            self._none_text.setText(QApplication.translate(
                "tilauscope_beancave", "No coffee from {0} yet").format(self._country))
            self.add_from_btn.setText(QApplication.translate(
                "tilauscope_beancave", "New bean from {0}").format(self._country))
        else:
            self._none_text.setText(QApplication.translate(
                "tilauscope_beancave", "No bean matches the current filter."))
        self._fill_cards(matching)

    def _fill_cards(self, shown: list) -> None:
        host = QWidget()
        host.setStyleSheet(f"background:{THEME['BG']};")
        row = QHBoxLayout(host)
        row.setContentsMargins(0, 0, 0, 6)
        row.setSpacing(12)
        fullest = max((stock_of(b) for b in self._beans), default=0.0)
        for index, bean in shown:
            card = _CoffeeCard(index, bean, self._memory(bean), fullest, with_country=not self._country)
            card.clicked.connect(self.beanOpened)
            row.addWidget(card)
        row.addStretch(1)
        self._cards_scroll.setWidget(host)     # deletes the previous one

    # ── gestures ─────────────────────────────────────────────────────────────
    def _on_search(self) -> None:
        self._country = ''
        self._stale = True
        if self.isVisible():
            self._refresh()

    def _on_country(self, name: str) -> None:
        if not self._beans:
            self.newBeanRequested.emit(name)     # the question on screen is where the first one comes from
        else:
            self._show_country('' if name == self._country else name)

    def _show_country(self, name: str) -> None:
        self._country = name
        self._refresh()
