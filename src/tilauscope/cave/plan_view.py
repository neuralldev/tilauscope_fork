# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (c) 2026 Tilau
# This file is part of TilauScope.

"""The Plan page of the Roasts tab: the roast over its plan, with the values of both at each milestone."""

from __future__ import annotations

import logging
from typing import Final

from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import QColor, QFont, QFontMetricsF, QPainter, QPainterPath, QPaintEvent, QPen, QPolygonF
from PyQt6.QtWidgets import QApplication, QFrame, QLabel, QScrollArea, QStackedWidget, QWidget

from tilaucore.roast_beside import LEVERS, MILESTONES, Course, planned_course, roast_course, same_charge
from tilaucore.roast_card import mmss
from tilaucore.roast_colour import get_agtron_color
from tilauscope.roast_debrief import temp_c_to_mode
from tilauscope.tilauscope_types import PHASE_COLORS, THEME

_log: Final[logging.Logger] = logging.getLogger(__name__)

_ROAST: Final = THEME['ACCENT']
_PLAN: Final = THEME['LAVENDER']
_LEVER_COLOUR: Final = {"heater": THEME['CRITICAL'], "airflow": THEME['SKY']}

_LEFT, _RIGHT = 88.0, 76.0          # room for the bands' names, and for the values at DROP
_LEGEND_H, _HEAD_H = 26.0, 62.0
_BAND_H, _BAND_GAP = 88.0, 8.0


def _spread(lefts: list[float], widths: list[float], low: float, high: float, gap: float = 8.0) -> list[float]:
    """The same texts, in order, moved as little as needed to clear one another between `low` and `high`."""
    out: list[float] = []
    edge = low
    for left, width in zip(lefts, widths, strict=True):
        out.append(max(left, edge))
        edge = out[-1] + width + gap
    edge = high
    for i in reversed(range(len(out))):
        out[i] = min(out[i], edge - widths[i])
        edge = out[i] - gap
    return out


def _font(size: int, bold: bool = False) -> QFont:
    font = QFont(QApplication.font())
    font.setPixelSize(size)
    font.setWeight(QFont.Weight.DemiBold if bold else QFont.Weight.Medium)
    return font


def _bt_at(curve: list[tuple[float, float]], at: float) -> float | None:
    return next((bt for t, bt in curve if t >= at), None)


class _PlanChart(QWidget):
    def __init__(self) -> None:
        super().__init__()
        self.setMinimumSize(620, 440)
        self._roast = self._plan = Course()
        self._mode = 'C'

    def show_courses(self, roast: Course, plan: Course, mode: str) -> None:
        self._roast, self._plan, self._mode = roast, plan, mode
        self.update()

    def paintEvent(self, _event: QPaintEvent) -> None:  # noqa: N802  (Qt override)
        p = QPainter(self)
        # A Qt virtual: an exception escaping it closes the application.
        try:
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            self._paint(p)
        except Exception:  # noqa: BLE001  pylint: disable=broad-except
            _log.exception("the plan page could not be drawn")
        finally:
            p.end()

    # ── drawing ──────────────────────────────────────────────────────────────

    def _paint(self, p: QPainter) -> None:
        roast, plan = self._roast, self._plan
        if "drop" not in roast.marks or "drop" not in plan.marks:
            return
        bands = [lever for lever in LEVERS if roast.levels[lever] or plan.levels[lever]]
        top = _LEGEND_H + _HEAD_H
        bottom = self.height() - len(bands) * (_BAND_H + _BAND_GAP)
        longest = max(roast.marks["drop"][0], plan.marks["drop"][0])
        every = [bt for course in (roast, plan) for _t, bt in (*course.curve, *course.marks.values())]
        coolest, hottest = min(every), max(every)

        def x(seconds: float) -> float:
            return _LEFT + seconds / longest * (self.width() - _LEFT - _RIGHT)

        def y(bt: float) -> float:
            return bottom - 30 - (bt - coolest) / max(1.0, hottest - coolest) * (bottom - top - 54)

        self._legend(p)
        self._phases(p, x, top, bottom)
        for i, lever in enumerate(bands):
            self._band(p, lever, x, bottom + _BAND_GAP + i * (_BAND_H + _BAND_GAP))
        p.setPen(QPen(QColor(THEME['OVERLAY2']), 1.2, Qt.PenStyle.DashLine))
        for at, _bt in roast.marks.values():
            p.drawLine(QPointF(x(at), top), QPointF(x(at), self.height()))
        for i, lever in enumerate(bands):
            self._band_values(p, lever, x, bottom + _BAND_GAP + i * (_BAND_H + _BAND_GAP))
        for course, colour, width, style in ((plan, _PLAN, 2.0, Qt.PenStyle.DashLine),
                                             (roast, _ROAST, 3.0, Qt.PenStyle.SolidLine)):
            p.setPen(QPen(QColor(colour), width, style, Qt.PenCapStyle.FlatCap, Qt.PenJoinStyle.RoundJoin))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawPolyline(QPolygonF([QPointF(x(t), y(bt)) for t, bt in course.curve]))
        for at, bt in roast.marks.values():
            p.setPen(QPen(QColor(THEME['BG']), 2.5))
            p.setBrush(QColor(_ROAST))
            p.drawEllipse(QPointF(x(at), y(bt)), 6.5, 6.5)
        for at, bt in plan.marks.values():
            p.setPen(QPen(QColor(_PLAN), 2))
            p.setBrush(QColor(THEME['BG']))
            p.drawEllipse(QPointF(x(at), y(bt)), 5, 5)
        self._roast_values(p, x)
        self._plan_values(p, x, y)

    @staticmethod
    def _text(p: QPainter, left: float, base: float, text: str, font: QFont, colour: str, ground: str = 'BG') -> None:
        """Text ringed with its ground, so a line passing behind never crosses it."""
        path = QPainterPath()
        path.setFillRule(Qt.FillRule.WindingFill)   # letters are drawn in overlapping strokes
        path.addText(QPointF(left, base), font, text)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QColor(THEME[ground]), 5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap,
                      Qt.PenJoinStyle.RoundJoin))
        p.drawPath(path)
        p.fillPath(path, QColor(colour))

    def _degrees(self, bt: float) -> str:
        return f"{temp_c_to_mode(bt, self._mode):.0f} °{self._mode}"

    def _legend(self, p: QPainter) -> None:
        """Each line with its name and its own colour figure, read together."""
        font, bold = _font(13), _font(13, bold=True)
        colour_word = QApplication.translate("tilauscope_common", "Colour")
        right = self.width() - 12.0
        for course, name, tint, style in (
                (self._plan, QApplication.translate("tilauscope_common", "Planned"), _PLAN, Qt.PenStyle.DashLine),
                (self._roast, QApplication.translate("tilauscope_common", "This roast"), THEME['TEXT'],
                 Qt.PenStyle.SolidLine)):
            figure = course.colour_text or "—"
            words = f"{name}  ·  {colour_word}"
            dot = 26.0 if course.colour is not None else 6.0
            left = right - QFontMetricsF(bold).horizontalAdvance(figure)
            self._text(p, left, 16, figure, bold, tint)
            if course.colour is not None:
                p.setPen(QPen(QColor(THEME['SUBTEXT']), 1))
                p.setBrush(QColor(get_agtron_color(course.colour)))
                p.drawEllipse(QPointF(left - 11, 11.5), 6, 6)
            left -= dot + QFontMetricsF(font).horizontalAdvance(words)
            self._text(p, left, 16, words, font, tint)
            p.setPen(QPen(QColor(_ROAST if course is self._roast else _PLAN), 3 if course is self._roast else 2, style))
            p.drawLine(QPointF(left - 34, 11.5), QPointF(left - 8, 11.5))
            right = left - 62

    def _phases(self, p: QPainter, x, top: float, bottom: float) -> None:  # noqa: ANN001
        marks = self._roast.marks
        for start, end, colour in zip(("charge", "dry_end", "first_crack"), ("dry_end", "first_crack", "drop"),
                                      PHASE_COLORS, strict=True):
            if start in marks and end in marks:
                ground = QColor(colour)
                ground.setAlphaF(0.08)
                left = x(marks[start][0])
                p.fillRect(QRectF(left, top, x(marks[end][0]) - left, bottom - top), ground)

    def _roast_values(self, p: QPainter, x) -> None:  # noqa: ANN001
        """Over each dashed line: the milestone, its temperature, its time."""
        names = {"charge": QApplication.translate("Tooltip", "Charge"),
                 "turning_point": QApplication.translate("tilauscope_beancave", "Turning point"),
                 "dry_end": QApplication.translate("tilauscope_common", "Dry end"),
                 "first_crack": QApplication.translate("tilauscope_common", "First crack"),
                 "drop": QApplication.translate("Tooltip", "Drop")}
        columns = []
        for key, (at, bt) in self._roast.marks.items():
            lines = [(names[key], _font(13, bold=True), THEME['SUBTEXT'], 14.0),
                     (self._degrees(bt), _font(19, bold=True), THEME['TEXT'], 35.0)]
            if key != "charge":
                lines.append((mmss(at), _font(14), THEME['TEXT'], 54.0))
            columns.append((x(at), lines, max(QFontMetricsF(f).horizontalAdvance(t) for t, f, _c, _y in lines)))
        lefts = _spread([at - width / 2 for at, _lines, width in columns], [width for *_, width in columns],
                        2.0, self.width() - 2.0)
        for left, (_at, lines, width) in zip(lefts, columns, strict=True):
            for text, font, colour, base in lines:
                self._text(p, left + (width - QFontMetricsF(font).horizontalAdvance(text)) / 2,
                           _LEGEND_H + base, text, font, colour)

    def _plan_values(self, p: QPainter, x, y) -> None:  # noqa: ANN001
        """Beside each hollow point, on the side away from the roast's curve."""
        font = _font(14)
        metrics = QFontMetricsF(font)
        later = []
        for key, (at, bt) in self._plan.marks.items():
            if key == "charge":
                text = self._degrees(bt)
                self._text(p, x(at) - 12 - metrics.horizontalAdvance(text), y(bt) + 5, text, font, _PLAN)
            elif key == "turning_point":
                self._text(p, x(at) + 12, y(bt) + 20, f"{self._degrees(bt)}  ·  {mmss(at)}", font, _PLAN)
            else:
                roasted = _bt_at(self._roast.curve, at)
                later.append((x(at) + 4, [self._degrees(bt), mmss(at)],
                              y(bt) + 24 if roasted is None or roasted >= bt else y(bt) - 30))
        widths = [max(map(metrics.horizontalAdvance, lines)) for _left, lines, _base in later]
        lefts = _spread([left for left, *_ in later], widths, _LEFT, self.width() - 2.0)
        for left, (_left, lines, base) in zip(lefts, later, strict=True):
            for i, line in enumerate(lines):
                self._text(p, left, base + i * 18, line, font, _PLAN)

    def _band(self, p: QPainter, lever: str, x, top: float) -> None:  # noqa: ANN001
        colour = QColor(_LEVER_COLOUR[lever])
        ground = QPainterPath()
        ground.addRoundedRect(QRectF(2, top, self.width() - 4, _BAND_H), 10, 10)
        p.fillPath(ground, QColor(THEME['SURFACE']))
        foot = top + _BAND_H - 4

        def line(course: Course) -> QPolygonF:
            points, held = QPolygonF(), None
            for t, pct in (*course.steps[lever], (course.marks["drop"][0], None)):
                at = x(min(t, course.marks["drop"][0]))
                if held is not None:
                    points.append(QPointF(at, held))
                if pct is not None:
                    held = foot - pct * 0.40
                    points.append(QPointF(at, held))
            return points

        done = line(self._roast)
        if self._roast.steps[lever]:
            fill = QColor(colour)
            fill.setAlphaF(0.14)
            p.setPen(Qt.PenStyle.NoPen)
            p.setBrush(fill)
            p.drawPolygon(QPolygonF([QPointF(done.first().x(), foot), *done, QPointF(done.last().x(), foot)]))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.setPen(QPen(colour, 2.5))
            p.drawPolyline(done)
        p.setPen(QPen(QColor(_PLAN), 2, Qt.PenStyle.DashLine))
        p.drawPolyline(line(self._plan) if self._plan.steps[lever] else QPolygonF())
        name = (QApplication.translate("ComboBox", "Burner") if lever == "heater"
                else QApplication.translate("ComboBox", "Air"))
        self._text(p, 14, top + 22, name, _font(14, bold=True), colour.name(), 'SURFACE')

    def _band_values(self, p: QPainter, lever: str, x, top: float) -> None:  # noqa: ANN001
        """Right of each dashed line: the setting held there, the planned one under it."""
        roast, plan = self._roast, self._plan
        big, small = _font(16, bold=True), _font(14)
        cells = []
        for key in MILESTONES:
            done, planned = roast.levels[lever].get(key), plan.levels[lever].get(key)
            # The settings are not asked to move at the turning point.
            if key in roast.marks and key != "turning_point" and not (done is None and planned is None):
                cells.append((x(roast.marks[key][0]) + 8, *("—" if v is None else f"{v:.0f} %" for v in (done, planned))))
        widths = [max(QFontMetricsF(big).horizontalAdvance(a), QFontMetricsF(small).horizontalAdvance(b))
                  for _left, a, b in cells]
        for left, (_left, done, planned) in zip(
                _spread([left for left, *_ in cells], widths, _LEFT, self.width() - 6.0), cells, strict=True):
            self._text(p, left, top + 20, done, big, THEME['TEXT'], 'SURFACE')
            self._text(p, left, top + 38, planned, small, _PLAN, 'SURFACE')


class RoastPlanView(QStackedWidget):
    """Read only: two curves and their values, or the reason there is nothing to compare."""

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.message = QLabel()
        self.message.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.message.setWordWrap(True)
        self.message.setStyleSheet(f"color: {THEME['SUBTEXT1']}; font-size: 15px; background: transparent;")
        self.chart = _PlanChart()
        self._scroll = QScrollArea()
        self._scroll.setWidgetResizable(True)
        self._scroll.setFrameShape(QFrame.Shape.NoFrame)
        self._scroll.setStyleSheet(f"QScrollArea {{ border: none; background: {THEME['BG']}; }}")
        self.chart.setStyleSheet(f"background: {THEME['BG']};")
        self._scroll.setWidget(self.chart)
        self.addWidget(self.message)
        self.addWidget(self._scroll)

    def _say(self, text: str) -> None:
        self.message.setText(text)
        self.setCurrentWidget(self.message)

    def show_roast(self, profile: dict | None, mode: str) -> None:
        if not profile:
            self._say(QApplication.translate("tilauscope_beancave", "Select one roast to see it beside its plan."))
            return
        snapshot = profile.get("tilau_roast_plan_snapshot")
        plan = planned_course(snapshot) if isinstance(snapshot, dict) else None
        roast = roast_course(profile)
        if plan is None:
            self._say(QApplication.translate("tilauscope_beancave", "No plan was kept with this roast."))
        elif roast is None or "drop" not in roast.marks:
            self._say(QApplication.translate(
                "tilauscope_beancave", "CHARGE and DROP must be marked to see this roast beside its plan."))
        elif not same_charge(snapshot, profile):
            self._say(QApplication.translate(
                "tilauscope_beancave", "The plan was made for another weight of beans: the two cannot be compared."))
        else:
            self.chart.show_courses(roast, plan, mode)
            self.setCurrentWidget(self._scroll)
