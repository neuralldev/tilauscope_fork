# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (c) 2026 Tilau
# This file is part of TilauScope.

"""The last roast of a back-to-back, completed during the next preheat.

"Restart batch" saves the roast that just dropped without its roasted weight
and colour: the result form is skipped so the next batch can start. This card,
on the preheat page of the assistant, lets the operator weigh it and read its
whole-bean colour while the drum heats up. Every field is optional: nothing
entered by CHARGE is simply left for later, with no reminder.

Each value is written into the saved .alog as soon as it is entered, never
from the 1 Hz refresh.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, Final

from PyQt6.QtCore import Qt, pyqtSlot
from PyQt6.QtGui import QDoubleValidator, QIntValidator
from PyQt6.QtWidgets import (QApplication, QFrame, QGridLayout, QHBoxLayout, QLabel, QLineEdit, QPushButton,
                             QVBoxLayout)

from tilaucore.alog_index import _to_grams
from tilaucore.roast_analysis import roast_weight_loss_band
from tilaucore.roast_colour import roast_agtron, whole_from_ground
from tilaucore.roast_edit import edit_roast_file
from tilaucore.units import weight_loss_pct
from tilauscope.tilauscope_types import THEME

if TYPE_CHECKING:
    from artisanlib.main import ApplicationWindow

_log: Final[logging.Logger] = logging.getLogger(__name__)


@dataclass(frozen=True)
class LastRoast:
    """The roast a relaunch saved incomplete: where it is and what it is judged against."""
    path: str
    label: str                      # "#12", or the roast's title without a batch number
    green_g: float
    planned_agtron: float | None    # the plan's target, ground basis, as the debrief reads it
    profile: dict[str, Any]         # the profile as saved, for the level its weight loss is judged at
    process: str                    # the green bean's process, which widens the top of the band
    roast_context: Any              # roaster record: probe offset of the level reading


def last_roast_of(aw: ApplicationWindow, profile: dict, path: str, bean: Any) -> LastRoast | None:
    """The card's record of a roast just saved by a relaunch; None when it cannot be completed later."""
    try:
        green = _to_grams(profile.get("weight") or [], 0)
        nr = int(profile.get("roastbatchnr") or 0)
        label = f"{profile.get('roastbatchprefix') or ''}{nr}" if nr > 0 else str(profile.get("title") or "")
        snapshot = getattr(aw.qmc, "tilau_roast_plan_snapshot", None) or {}
        planned = (snapshot.get("predicted") or {}).get("target_color_agtron")
        return LastRoast(path=path, label=label, green_g=green,
                         planned_agtron=float(planned) if planned else None, profile=profile,
                         process=str(getattr(bean, "process", "") or ""),
                         roast_context=getattr(aw, "_tilau_roast_context", None))
    except Exception as exc:  # noqa: BLE001  pylint: disable=broad-except
        _log.warning("last roast: not kept for completion: %s", exc)
        return None


class LastRoastCard(QFrame):
    """Weight and colour of the last roast, entered during the next preheat (validated mockup 2026-12-10)."""

    def __init__(self, aw: ApplicationWindow) -> None:
        super().__init__()
        self._aw = aw
        self._last: LastRoast | None = None
        self._color_window: Any = None
        self._written: dict[str, float] = {}   # field: the value last written into this roast
        self._scale: Any = None   # ScaleLink while its window is open
        self.setObjectName("lastRoastCard")
        self.setStyleSheet(
            f"#lastRoastCard {{ background: {THEME['SURFACE']}; border: 1px solid {THEME['SURFACE1']};"
            f" border-radius: 12px; }} QLabel {{ border: none; background: transparent; }}")
        root = QVBoxLayout(self)
        root.setContentsMargins(12, 10, 12, 10)
        root.setSpacing(8)

        self._title = QLabel()
        self._title.setStyleSheet(f"color: {THEME['TEXT']}; font-size: 13px; font-weight: 600;")
        self._sub = QLabel()
        self._sub.setWordWrap(True)
        self._sub.setStyleSheet(f"color: {THEME['SUBTEXT']}; font-size: 11px;")
        root.addWidget(self._title)
        root.addWidget(self._sub)

        grid = QGridLayout()
        grid.setHorizontalSpacing(10)
        grid.setVerticalSpacing(4)
        self._weight = self._field(QIntValidator(1, 99999))
        self._colour = self._field(QDoubleValidator(1.0, 150.0, 1))
        self._weight.editingFinished.connect(self._commit_weight)
        self._colour.editingFinished.connect(self._commit_colour)
        self._weight_verdict, self._colour_verdict = QLabel(), QLabel()
        self._btn_scale = self._capture_button(QApplication.translate("tilauscope_roast_assistant", "From scale"))
        self._btn_meter = self._capture_button(QApplication.translate("tilauscope_roast_assistant", "From meter"))
        self._btn_scale.clicked.connect(self._open_scale)
        self._btn_meter.clicked.connect(self._open_meter)
        for col, (caption, edit, unit, verdict, button) in enumerate((
                (QApplication.translate("tilauscope_roast_assistant", "Roasted weight"), self._weight, "g",
                 self._weight_verdict, self._btn_scale),
                (QApplication.translate("tilauscope_roast_assistant", "Colour (whole bean)"), self._colour, "Agtron",
                 self._colour_verdict, self._btn_meter))):
            cap = QLabel(caption)
            cap.setStyleSheet(f"color: {THEME['SUBTEXT']}; font-size: 11px;")
            row = QHBoxLayout()
            row.setSpacing(6)
            row.addWidget(edit)
            u = QLabel(unit)
            u.setStyleSheet(f"color: {THEME['SUBTEXT']}; font-size: 12px;")
            row.addWidget(u)
            row.addStretch(1)
            verdict.setStyleSheet(f"color: {THEME['SUBTEXT']}; font-size: 11px;")
            grid.addWidget(cap, 0, col)
            grid.addLayout(row, 1, col)
            grid.addWidget(verdict, 2, col)
            grid.addWidget(button, 3, col, Qt.AlignmentFlag.AlignLeft)
        root.addLayout(grid)

        self._status = QLabel()
        self._status.setStyleSheet(f"color: {THEME['OVERLAY0']}; font-size: 11px;")
        root.addWidget(self._status)
        self.setVisible(False)

    # ── building blocks ───────────────────────────────────────────────────

    @staticmethod
    def _field(validator) -> QLineEdit:
        edit = QLineEdit()
        edit.setValidator(validator)
        edit.setPlaceholderText("—")
        edit.setFixedWidth(72)
        edit.setStyleSheet(
            f"QLineEdit {{ background: {THEME['CRUST']}; border: 1px solid {THEME['SURFACE1']};"
            f" border-radius: 8px; color: {THEME['TEXT']}; font-size: 16px; padding: 4px 6px;"
            f" font-family: 'JetBrains Mono'; }}")
        return edit

    @staticmethod
    def _capture_button(text: str) -> QPushButton:
        b = QPushButton(text)
        b.setCursor(Qt.CursorShape.PointingHandCursor)
        b.setStyleSheet(
            f"QPushButton {{ background: {THEME['BORDER']}; border: none; border-radius: 8px;"
            f" color: {THEME['TEXT']}; font-size: 11px; padding: 5px 9px; }}"
            f" QPushButton:hover {{ background: {THEME['SURFACE1']}; }}")
        return b

    # ── showing ───────────────────────────────────────────────────────────

    def sync(self, last: LastRoast | None) -> None:
        """Called from the preheat refresh: an identity check, nothing more, unless the roast changed."""
        if last is self._last:
            return
        self._last = last
        self._written = {}
        self._close_meter()
        self._close_scale()
        if last is None:
            self.setVisible(False)
            return
        self._title.setText(QApplication.translate(
            "tilauscope_roast_assistant", "Last roast · {0}").format(last.label))
        self._sub.setText(QApplication.translate(
            "tilauscope_roast_assistant", "Weigh it and read its colour while this one heats"))
        for edit, verdict in ((self._weight, self._weight_verdict), (self._colour, self._colour_verdict)):
            edit.blockSignals(True)
            edit.clear()
            edit.blockSignals(False)
            verdict.clear()
        self._colour_verdict.setText(self._planned_text())
        self._status.setText(QApplication.translate(
            "tilauscope_roast_assistant", "Saved on Enter, into roast {0} · optional").format(last.label))
        try:
            scale_ready = bool(self._aw.scale_manager.is_scale1_configured())
        except Exception:  # noqa: BLE001  pylint: disable=broad-except
            scale_ready = False
        self._btn_scale.setVisible(scale_ready)
        self._btn_meter.setVisible(bool(getattr(self._aw, "bleRoastSeeDeviceName", "") or ""))
        self.setVisible(True)

    def hideEvent(self, event) -> None:  # noqa: ANN001
        # the window minimised or sent to another Space keeps a colour series in progress
        if not event.spontaneous():
            self._close_meter()
            self._close_scale()
        super().hideEvent(event)

    def _planned_text(self) -> str:
        last = self._last
        if last is None or last.planned_agtron is None:
            return ""
        # the plan's target is ground basis; the card takes whole beans: compared on the same basis
        return QApplication.translate("tilauscope_roast_assistant", "planned {0}").format(
            f"{whole_from_ground(last.planned_agtron):.0f}")

    # ── entering ──────────────────────────────────────────────────────────

    def _write(self, field: str, value: float) -> dict | None:
        last = self._last
        if last is None or self._written.get(field) == value:
            return None   # Enter then focus out, or a capture then focus out: written once
        try:
            profile = edit_roast_file(last.path, field, value)
        except Exception as exc:  # noqa: BLE001  pylint: disable=broad-except
            _log.warning("last roast: %s not written into %s: %s", field, last.path, exc)
            self._status.setText(QApplication.translate(
                "tilauscope_roast_assistant", "Could not save into roast {0}").format(last.label))
            self._status.setStyleSheet(f"color: {THEME['WARNING']}; font-size: 11px;")
            return None
        self._written[field] = value
        # the corpus index's cheap gate cannot see a rewrite that keeps the folder's count and size
        from tilauscope.alogmanager import note_profile_saved  # noqa: PLC0415
        note_profile_saved(last.path)
        self._status.setStyleSheet(f"color: {THEME['OVERLAY0']}; font-size: 11px;")
        self._status.setText(QApplication.translate(
            "tilauscope_roast_assistant", "Saved into roast {0}").format(last.label))
        return profile

    @pyqtSlot()
    def _commit_weight(self) -> None:
        # read as the validator accepts it: with the locale's group separators ("1,050", "1 050")
        number, ok = self._weight.validator().locale().toInt(self._weight.text().strip())
        if not ok:
            return
        roasted = float(number)
        last = self._last
        if last is None:
            return
        if last.green_g and roasted >= last.green_g:
            # a roast only loses weight: a slipped digit, not saved
            self._weight_verdict.setText("")
            self._status.setStyleSheet(f"color: {THEME['WARNING']}; font-size: 11px;")
            self._status.setText(QApplication.translate(
                "tilauscope_roast_assistant", "Roasted weight must be below the green weight ({0} g)").format(
                f"{last.green_g:.0f}"))
            return
        if self._write("roasted", roasted) is None:
            return
        loss = weight_loss_pct(last.green_g, roasted)
        if loss <= 0:
            self._weight_verdict.setText("")
            return
        try:  # the weight is saved already: a band that cannot be read only leaves the loss unjudged
            low, high = roast_weight_loss_band(last.profile, last.roast_context, last.process, roasted)
        except Exception as exc:  # noqa: BLE001  pylint: disable=broad-except
            _log.warning("last roast: weight loss not judged: %s", exc)
            self._weight_verdict.setText("")
            return
        if loss < low:
            word, colour = QApplication.translate("tilauscope_roast_assistant", "low"), THEME['WARNING']
        elif loss > high:
            word, colour = QApplication.translate("tilauscope_roast_assistant", "high"), THEME['WARNING']
        else:
            word, colour = QApplication.translate("tilauscope_roast_assistant", "in range"), THEME['SUCCESS']
        self._weight_verdict.setText(QApplication.translate(
            "tilauscope_roast_assistant", "{0} % lost · {1}").format(f"{loss:.1f}", word))
        self._weight_verdict.setStyleSheet(f"color: {colour}; font-size: 11px;")

    @pyqtSlot()
    def _commit_colour(self) -> None:
        try:
            whole = float(self._colour.text().replace(",", "."))
        except ValueError:
            return
        profile = self._write("whole", whole)
        if profile is None:
            return
        # Stated, never judged: no drop-to-Agtron slope is validated (as the debrief says it).
        agtron, _ = roast_agtron(0.0, float(profile.get("whole_color") or 0.0), str(profile.get("color_system") or "Agtron"))
        from tilauscope.roast_properties import _ColorFloatWindow  # noqa: PLC0415
        bits = [b for b in (_ColorFloatWindow._level_name(agtron), self._planned_text()) if b]   # translated
        self._colour_verdict.setText(" · ".join(bits))

    # ── capture ───────────────────────────────────────────────────────────

    @pyqtSlot()
    def _open_scale(self) -> None:
        """The floating scale window Roast Setup and the result form use: a tap on its weight fills the field."""
        if self._scale is not None and self._scale.window is not None and self._scale.window.isVisible():
            self._scale.window.raise_()
            return
        self._close_scale()
        try:
            from tilauscope.roast_properties import ScaleLink  # noqa: PLC0415
            self._scale = ScaleLink(self)
            window = self._scale.window
            if window is None:
                return
            window.show()
            window.adjustSize()
            pos = self.mapToGlobal(self.rect().topRight())
            window.move(pos.x() + 12, pos.y())
        except Exception as exc:  # noqa: BLE001  pylint: disable=broad-except
            _log.warning("last roast: scale unavailable: %s", exc)
            self._close_scale()

    def request_scale_connect(self) -> None:
        """Asked by the scale window when its weight is tapped with no reading."""
        if self._scale is not None:
            self._scale.request_connect()

    def receive_scale_weight(self, weight: float) -> None:
        """A tap on the scale window's weight (the parent hook it calls)."""
        if weight is None or weight <= 0:
            return
        self._weight.setText(f"{weight:.0f}")
        self._commit_weight()

    def _close_scale(self) -> None:
        link, self._scale = self._scale, None
        if link is not None:
            link.close()   # the physical scale stays connected
            link.deleteLater()

    @pyqtSlot()
    def _open_meter(self) -> None:
        """The colour card the result form uses; only a whole-bean reading is taken."""
        if self._color_window is not None and self._color_window.isVisible():
            self._color_window.raise_()
            return
        self._close_meter()   # a card the operator closed is not shown again: a new series starts
        try:
            from tilauscope.roast_properties import _ColorFloatWindow  # noqa: PLC0415
            self._color_window = _ColorFloatWindow(self)
            self._color_window.show()
            self._color_window.adjustSize()
            pos = self.mapToGlobal(self.rect().topRight())
            self._color_window.move(pos.x() + 12, pos.y())
        except Exception as exc:  # noqa: BLE001  pylint: disable=broad-except
            _log.warning("last roast: colour meter unavailable: %s", exc)
            self._color_window = None

    def receive_color_reading(self, value: float, basis: str) -> None:
        """The colour card saved an average (the parent hook it calls)."""
        if basis != "whole":
            self._colour_verdict.setText(QApplication.translate(
                "tilauscope_roast_assistant", "Whole beans only here"))
            return
        bounds = self._colour.validator()
        if not bounds.bottom() <= value <= bounds.top():   # what typing it would have refused
            self._colour_verdict.setText(QApplication.translate(
                "tilauscope_roast_assistant", "A whole-bean colour is between {0} and {1}").format(
                f"{bounds.bottom():.0f}", f"{bounds.top():.0f}"))
            return
        self._colour.setText(f"{value:.1f}")
        self._commit_colour()
        self._close_meter()

    def _close_meter(self) -> None:
        window, self._color_window = self._color_window, None
        if window is not None:
            try:
                window.close()
                window.deleteLater()   # parented to the card, which outlives every series
            except RuntimeError:
                pass
