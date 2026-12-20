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
# TiLau 2026


"""MOISTURE & DENSITY floating window and its transfer into a form.

The window drives the configured meter (tilauscope.moisturemeters) while it is
open: the meter is created by start() and released when the window closes. The
measurement is started on the meter itself; a tap on the values hands them to
the host through values_picked. apply_reading() then writes them into the
host's fields, within the bounds the green-coffee forms use.
Spec: wiki/Moisture-Meter-Manager-Spec.md §5.
"""

import logging
from collections.abc import Callable
from dataclasses import dataclass
from typing import Final

from PyQt6.QtCore import Qt, pyqtSignal, pyqtSlot
from PyQt6.QtWidgets import QApplication, QDialog, QFrame, QGridLayout, QLabel, QVBoxLayout, QWidget

from artisanlib.util import fromCtoFstrict
from tilaucore.bean_edit import NUMBERS
from tilauscope import moisturemeters
from tilauscope.moisturemeters import MoistureReading
from tilauscope.moisturemeters.base import MoistureMeter
from tilauscope.theme_qss import apply_tilau_theme
from tilauscope.tilauscope_types import THEME, show_styled_message

_log: Final[logging.Logger] = logging.getLogger(__name__)
_logd: Final[logging.Logger] = logging.getLogger("tilau")


class MoistureFloatWindow(QDialog):
    """Always-on-top card: the meter's last moisture, density and bean temperature.

    Tap on the values → values_picked(MoistureReading), temperature in °C.
    """

    values_picked = pyqtSignal(object)   # MoistureReading

    def __init__(self, parent: QWidget, temp_unit: str = "C") -> None:
        super().__init__(parent, Qt.WindowType.Tool | Qt.WindowType.WindowStaysOnTopHint | Qt.WindowType.FramelessWindowHint)
        apply_tilau_theme(self, ground=False)  # frameless translucent: no ground rule
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self._temp_unit = "F" if temp_unit == "F" else "C"
        self._meter: MoistureMeter | None = None
        self._reading: MoistureReading | None = None
        self._build_ui()

    # ── UI ───────────────────────────────────────────────────────────────────

    def _build_ui(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        card = QFrame()
        card.setObjectName("moistureCard")
        card.setStyleSheet(f"""
            QFrame#moistureCard {{
                background-color: {THEME['SURFACE']};
                border: 2px solid {THEME['ACCENT']};
                border-radius: 16px;
            }}
        """)
        card.setCursor(Qt.CursorShape.PointingHandCursor)
        card.mousePressEvent = self._on_clicked  # type: ignore[method-assign]
        lay = QVBoxLayout(card)
        lay.setContentsMargins(20, 14, 20, 14)
        lay.setSpacing(6)

        header = QLabel(QApplication.translate("tilauscope_common", "MOISTURE & DENSITY"))
        header.setProperty('variant', 'eyebrow')
        header.setAlignment(Qt.AlignmentFlag.AlignCenter)
        lay.addWidget(header)

        grid = QGridLayout()
        grid.setHorizontalSpacing(18)
        grid.setVerticalSpacing(0)
        units = (QApplication.translate("tilauscope_common", "% moisture"),
                 QApplication.translate("tilauscope_common", "g/l"),
                 QApplication.translate("tilauscope_common", "°{0} bean").format(self._temp_unit))
        self._values: list[QLabel] = []
        for col, unit in enumerate(units):
            value = QLabel("––")
            value.setAlignment(Qt.AlignmentFlag.AlignCenter)
            value.setProperty('variant', 'readout')
            caption = QLabel(unit)
            caption.setAlignment(Qt.AlignmentFlag.AlignCenter)
            caption.setProperty('variant', 'caption')
            grid.addWidget(value, 0, col)
            grid.addWidget(caption, 1, col)
            self._values.append(value)
        lay.addLayout(grid)

        self._hint = QLabel()
        self._hint.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._hint.setProperty('variant', 'caption')
        lay.addWidget(self._hint)

        outer.addWidget(card)
        self._show_values(None, dim=True)
        self._hint.setText(QApplication.translate("tilauscope_common", "Turn on the meter"))
        self.adjustSize()

    def _show_values(self, reading: MoistureReading | None, dim: bool) -> None:
        temp = reading.temperature_c if reading is not None else None
        if temp is not None and self._temp_unit == "F":
            temp = fromCtoFstrict(temp)
        texts = (
            f"{reading.moisture_pct:.1f}" if reading is not None and reading.moisture_pct is not None else "––",
            f"{reading.density_gl:.0f}" if reading is not None and reading.density_gl is not None else "––",
            f"{temp:.1f}" if temp is not None else "––",
        )
        colour = THEME['SUBTEXT'] if dim else THEME['ACCENT']
        for label, text in zip(self._values, texts, strict=True):
            label.setText(text)
            label.setStyleSheet(f"color: {colour};")

    # ── Meter lifecycle ──────────────────────────────────────────────────────

    def start(self) -> None:
        """Build the configured meter's driver, wire it, then let it connect."""
        if self._meter is not None:
            return
        address = moisturemeters.configured_address()
        # No address, no driver: a driver built here without being kept would never be stopped.
        meter = (moisturemeters.create_moisture_meter(moisturemeters.configured_model_key(), address)
                 if address is not None else None)
        if meter is None:
            self._hint.setText(QApplication.translate("tilauscope_common", "No meter in Config › Sensors"))
            return
        meter.connected_signal.connect(self.meter_connected)
        meter.disconnected_signal.connect(self.meter_disconnected)
        meter.reading_signal.connect(self.update_reading)
        self._meter = meter
        meter.start()

    def stop(self) -> None:
        if self._meter is not None:
            meter, self._meter = self._meter, None
            meter.stop()

    def closeEvent(self, event) -> None:  # noqa: ANN001, N802
        self.stop()
        super().closeEvent(event)

    def done(self, result: int) -> None:  # noqa: N802
        # Escape only hides a dialog, and a later close() sends no closeEvent: the meter is released here
        try:
            self.stop()
        except Exception:  # noqa: BLE001  pylint: disable=broad-except
            _logd.exception("moisture meter release failed")
        super().done(result)

    def showEvent(self, event) -> None:  # noqa: ANN001, N802
        # shown again after Escape released it: the meter connects again
        super().showEvent(event)
        try:
            self.start()
        except Exception:  # noqa: BLE001  pylint: disable=broad-except
            _logd.exception("moisture meter start failed")

    # ── Slots ────────────────────────────────────────────────────────────────

    @pyqtSlot()
    def meter_connected(self) -> None:
        if self._reading is None:
            self._hint.setText(QApplication.translate("tilauscope_common", "Fill the cup and press the button"))
        else:
            self._show_values(self._reading, dim=False)
            self._hint.setText(QApplication.translate("tilauscope_common", "tap to use"))

    @pyqtSlot()
    def meter_disconnected(self) -> None:
        # the last reading stays readable, greyed: it is no longer live
        self._show_values(self._reading, dim=True)
        self._hint.setText(QApplication.translate("tilauscope_common", "Meter disconnected"))

    @pyqtSlot(object)
    def update_reading(self, reading: MoistureReading) -> None:
        self._reading = reading
        self._show_values(reading, dim=False)
        self._hint.setText(QApplication.translate("tilauscope_common", "tap to use"))
        self.adjustSize()

    def _on_clicked(self, _event) -> None:  # noqa: ANN001
        if self._reading is not None:
            self.values_picked.emit(self._reading)


# ─────────────────────────────────────────────────────────────────────────────
# Transfer into a form
# ─────────────────────────────────────────────────────────────────────────────

@dataclass
class Target:
    """One form field a reading fills."""
    label: str                          # as the form names it, for the dialogs
    current: float                      # the field's value now, 0 when empty
    setter: Callable[[float], None]
    bounds: tuple[float, float] | None  # inclusive; None = no bound
    decimals: int
    unit: str


def form_bounds(key: str) -> tuple[float, float]:
    """The bounds the green-coffee forms hold for a field (tilaucore.bean_edit)."""
    low, high, _decimals = NUMBERS[key]
    return float(low), float(high)


def apply_reading(parent: QWidget, values: list[tuple[Target, float | None]]) -> list[str]:
    """Write a reading into the host's fields; returns the labels written.

    A value outside its field's bounds is not written, and said so. Fields that
    already hold another value are replaced after one confirmation for all of them.
    """
    usable: list[tuple[Target, float]] = []
    refused: list[str] = []
    for target, value in values:
        if value is None:
            continue
        value = round(value, target.decimals)
        if target.bounds is not None and not target.bounds[0] <= value <= target.bounds[1]:
            refused.append(f"{target.label} {value:.{target.decimals}f} {target.unit} "
                           f"({target.bounds[0]:g}–{target.bounds[1]:g} {target.unit})")
            continue
        usable.append((target, value))
    if refused:
        show_styled_message(
            parent,
            QApplication.translate("tilauscope_common", "Outside the field's range"),
            QApplication.translate("tilauscope_common", "Not used:<br><b>{0}</b>").format("<br>".join(refused)),
            rich=True, width=420)
    changed = [(t, v) for t, v in usable if t.current and round(t.current, t.decimals) != v]
    if changed:
        lines = "<br>".join(
            f"{t.label} <b>{t.current:.{t.decimals}f}</b> → <b>{v:.{t.decimals}f}</b> {t.unit}" for t, v in changed)
        reply = show_styled_message(
            parent,
            QApplication.translate("tilauscope_common", "Replace values?"),
            lines, rich=True, width=420,
            buttons=[QApplication.translate("tilauscope_devices", "Replace"),
                     QApplication.translate("Button", "Cancel")])
        if reply != 0:   # the index of the button pressed, -1 when closed
            return []
    for target, value in usable:
        target.setter(value)
    _logd.debug("moisture reading applied: %s", ", ".join(f"{t.label}={v}" for t, v in usable))
    return [t.label for t, _ in usable]
