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

"""The head of the Roasts tab detail: a roast's figures, its result banner, the curve message.

The figures come from the loaded profile through plain functions, so what a tile
says is checked without building the dialog; the widgets only show it.
"""

from __future__ import annotations

import html
from dataclasses import dataclass
from typing import TYPE_CHECKING

from PyQt6.QtCore import QEvent, QObject, QSize, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QCursor, QIcon, QPainter, QPen
from PyQt6.QtWidgets import (QApplication, QFrame, QHBoxLayout, QLabel, QPushButton, QSizePolicy,
                             QToolButton, QVBoxLayout, QWidget)

# The summary of a roast (facts, tiles, level of a colour) lives in the library
# shared with the tablet.
from tilaucore import roast_summary as _summary
from tilaucore.roast_summary import DASH, RoastFacts, colour_category, mss, roast_facts  # noqa: F401
from tilauscope.beancave_catalogue import svg_pixmap
from tilauscope.theme_qss import tint, tooltip_qss
from tilauscope.tilauscope_types import THEME, format_money

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping, Sequence

    from PyQt6.QtGui import QAction, QPaintEvent

@dataclass(frozen=True, slots=True)
class TileText:
    caption: str
    value: str = DASH
    sub: str = ''
    swatch: str = ''        # the colour of the dot beside the value, or none
    swatch_filled: bool = True   # a hollow ring instead of a filled dot
    tip: str = ''           # the tooltip of the sub line; the sub itself when empty


def _not_recorded(caption: str) -> TileText:
    return TileText(caption, DASH, QApplication.translate('tilauscope_beancave', 'Not recorded'))


def _degrees(value: float, unit: str) -> str:
    return f'{value:.0f} °{unit}'


def _spread(text: str) -> str:
    return QApplication.translate('tilauscope_beancave', 'Spread {0}').format(text)


def roast_tiles(facts: RoastFacts | None, price_per_kg: float = 0.0) -> list[TileText]:
    """Roasted weight, roast time, drop temperature and colour — each with what it means.

    The tiles are the library's, shared with the tablet; here they are translated,
    and the roast cost is shown in the operator's currency.
    """
    tiles = []
    for tile in _summary.roast_tiles(facts, price_per_kg):
        sub = ' · '.join(QApplication.translate(*text).format(*args) for text, args in tile.sub)
        tip = ''
        if tile.cost is not None:
            sub += f' · {format_money(tile.cost)}'
            tip = QApplication.translate('tilauscope_beancave', 'Roast cost {0} · {1} per roasted kg').format(
                format_money(tile.cost), format_money(tile.cost_per_roasted_kg))
        tiles.append(TileText(QApplication.translate(*tile.caption), tile.value, sub, tile.swatch,
                              tile.swatch_filled, tip))
    return tiles


def energy_tile(profile: Mapping | None) -> TileText:
    """Energy of the roast, preheat and cooling included: kWh, then where it comes from (kWh/kg green is in the
    energy view). Without a meter only CHARGE to DROP is known, and the tile says so.

    From the profile's own energy bill, else rebuilt from its saved power curve.
    """
    caption = QApplication.translate('Tab', 'Energy')
    if not profile:
        return TileText(caption)
    from tilauscope.energy_model import NONE, session_for_profile
    from tilauscope.energy_panel import fmt_kwh, provenance, summarize_profile
    session = session_for_profile(dict(profile))
    summary = summarize_profile(dict(profile), session) if session is not None else None
    figure = summary.figure() if summary is not None else None
    if figure is None or figure[0].provenance == NONE:
        return _not_recorded(caption)
    total, whole = figure
    glyph, _colour, words = provenance(total)
    bits = [f'{glyph} {words}']
    if session is not None and session.rebuilt:
        bits.append(QApplication.translate('tilauscope_beancave', 'rebuilt'))
    sub = ' · '.join(bits)
    if not whole:
        return TileText(caption, fmt_kwh(total.wh), f"{QApplication.translate('tilauscope_beancave', 'Charge → Drop')} · {sub}")
    period = f"{QApplication.translate('Label', 'Preheat')} → {QApplication.translate('Label', 'Cooling')}"
    return TileText(caption, fmt_kwh(total.wh), sub, tip=f'{period} · {sub}')


def comparison_tiles(all_facts: Sequence[RoastFacts] | None) -> list[TileText]:
    """Roast time, drop temperature and colour across the compared roasts: a range and its spread."""
    captions = (QApplication.translate('tilauscope_beancave', 'Roast time'),
                QApplication.translate('tilauscope_beancave', 'Drop temperature'),
                QApplication.translate('tilauscope_common', 'Colour'))
    if all_facts is None:
        return [TileText(caption) for caption in captions]

    times = [facts.total_s for facts in all_facts if facts.total_s > 0]
    if len(times) >= 2:
        duration = TileText(captions[0], f'{mss(min(times))} – {mss(max(times))}',
                            _spread(mss(max(times) - min(times))))
    else:
        duration = _not_recorded(captions[0])

    drops = [facts for facts in all_facts if facts.drop_bt > 0]
    units = {facts.unit for facts in drops}
    if len(drops) >= 2 and len(units) == 1:
        unit = units.pop()
        low, high = min(f.drop_bt for f in drops), max(f.drop_bt for f in drops)
        drop = TileText(captions[1], f'{low:.0f} – {high:.0f} °{unit}', _spread(_degrees(high - low, unit)))
    else:
        drop = _not_recorded(captions[1])

    # One kind of reading across every roast, or no range at all: ground and
    # whole bean are different measurements and are never pooled.
    readings: list[float] = []
    kind = ''
    if len(all_facts) >= 2 and all(facts.ground > 0 for facts in all_facts):
        readings = [facts.ground for facts in all_facts]
        kind = QApplication.translate('tilauscope_beancave', 'Ground · {0}')
    elif len(all_facts) >= 2 and all(facts.whole > 0 for facts in all_facts):
        readings = [facts.whole for facts in all_facts]
        kind = QApplication.translate('tilauscope_beancave', 'Whole bean · {0}')
    if readings:
        low, high = min(readings), max(readings)
        colour = TileText(captions[2], f'{low:.0f} – {high:.0f}', kind.format(_spread(f'{high - low:.0f}')))
    else:
        colour = _not_recorded(captions[2])
    return [duration, drop, colour]


#: The shortest custom time range that still reads as a curve.
MIN_RANGE_S = 30


def custom_range_error(low: int, high: int) -> str:
    """Why a custom time range cannot be read, in seconds, or '' when it can.

    A refused range has to carry its reason: a control that goes back to what it
    was, on its own, leaves the operator nothing to act on.
    """
    if high - low < MIN_RANGE_S:
        return QApplication.translate(
            'tilauscope_beancave',
            'The end must be at least {0} seconds after the start.').format(MIN_RANGE_S)
    return ''


def menu_qss() -> str:
    """The Export and ⋯ menus: a popup is a window of its own, so it carries its sheet."""
    return (f"QMenu {{ background-color: {THEME['SURFACE']}; color: {THEME['TEXT']};"
            f" border: 1px solid {THEME['BORDER']}; padding: 4px; }}"
            f"QMenu::item {{ padding: 6px 18px; border-radius: 4px; }}"
            f"QMenu::item:selected {{ background-color: {THEME['BORDER']}; }}"
            f"QMenu::item:disabled {{ color: {THEME['OVERLAY0']}; }}"
            f"QMenu::separator {{ height: 1px; background: {THEME['BORDER']}; margin: 4px 8px; }}")


class KpiTile(QFrame):
    """One figure of a roast: what it is, its value, and what the value means.

    A clickable tile shows a chevron and emits `clicked`; the others never do.
    """

    clicked = pyqtSignal()

    def __init__(self, parent=None) -> None:  # noqa: ANN001
        super().__init__(parent)
        self._clickable = False
        self.setProperty('variant', 'card')
        layout = QVBoxLayout(self)
        layout.setContentsMargins(12, 10, 12, 10)
        layout.setSpacing(2)
        self._caption = QLabel('')
        self._caption.setProperty('variant', 'caption')
        self._swatch = QLabel()
        self._swatch.setFixedSize(10, 10)
        self._swatch.hide()
        self._value = QLabel(DASH)
        self._value.setProperty('variant', 'readout-sm')
        value_row = QHBoxLayout()
        value_row.setSpacing(6)
        value_row.addWidget(self._swatch, 0, Qt.AlignmentFlag.AlignVCenter)
        value_row.addWidget(self._value)
        value_row.addStretch(1)
        self._chevron = QLabel('›')
        self._chevron.setStyleSheet(f"font-size: 16px; font-weight: 700; color: {THEME['ACCENT']};")
        self._chevron.hide()
        value_row.addWidget(self._chevron)
        self._sub = QLabel('')
        self._sub.setProperty('variant', 'caption')
        # One line high even when empty, so a figure arriving never moves the others.
        self._sub.setMinimumHeight(self._sub.fontMetrics().height())
        for label in (self._caption, self._sub):
            label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        layout.addWidget(self._caption)
        layout.addLayout(value_row)
        layout.addWidget(self._sub)

    def set_clickable(self, on: bool, tip: str = '') -> None:
        self._clickable = on
        self._chevron.setVisible(on)
        self.setCursor(QCursor(Qt.CursorShape.PointingHandCursor if on else Qt.CursorShape.ArrowCursor))
        self.setToolTip(tip if on else '')

    def mouseReleaseEvent(self, event) -> None:  # noqa: ANN001, N802
        # A Qt virtual: an exception escaping it closes the application.
        try:
            inside = (self._clickable and event.button() == Qt.MouseButton.LeftButton
                      and self.rect().contains(event.position().toPoint()))
        except Exception:  # noqa: BLE001  pylint: disable=broad-except
            inside = False
        super().mouseReleaseEvent(event)
        if inside:
            self.clicked.emit()

    def show_text(self, text: TileText) -> None:
        self._caption.setText(text.caption)
        self._value.setText(text.value)
        self._sub.setText(text.sub)
        self._sub.setToolTip(text.tip or text.sub)
        if text.swatch:
            fill = text.swatch if text.swatch_filled else 'transparent'
            rim = THEME['OVERLAY0'] if text.swatch_filled else text.swatch
            self._swatch.setStyleSheet(f"background-color: {fill}; border-radius: 5px;"
                                       f" border: {1 if text.swatch_filled else 2}px solid {rim};")
            self._swatch.show()
        else:
            self._swatch.hide()


class ResultBanner(QFrame):
    """Above a roast whose result was never filled in: says so, and offers the form."""

    record_requested = pyqtSignal()

    def __init__(self, parent=None) -> None:  # noqa: ANN001
        super().__init__(parent)
        self.setObjectName('roastResultBanner')
        self.setStyleSheet(f"""
            QFrame#roastResultBanner {{
                background-color: {tint('WARNING', 28)};
                border: 1px solid {tint('WARNING', 90)};
                border-radius: 8px;
            }}
            QFrame#roastResultBanner QLabel {{ background: transparent; }}
            QFrame#roastResultBanner QPushButton {{
                background-color: {tint('WARNING', 45)};
                color: {THEME['WARNING']};
                border: 1px solid {tint('WARNING', 120)};
                border-radius: 6px;
                padding: 4px 12px;
                font-weight: 600;
            }}
            QFrame#roastResultBanner QPushButton:hover {{ background-color: {tint('WARNING', 75)}; }}
        """)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 6, 8, 6)
        layout.setSpacing(8)
        glyph = QLabel('◌')
        glyph.setStyleSheet(f"color: {THEME['WARNING']}; font-size: 14px;")
        text = QLabel(QApplication.translate('tilauscope_beancave',
                                             'No result yet — weight and colour are missing'))
        text.setWordWrap(True)
        button = QPushButton(QApplication.translate('tilauscope_beancave', 'Record result'))
        button.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        button.clicked.connect(self.record_requested)
        layout.addWidget(glyph)
        layout.addWidget(text, 1)
        layout.addWidget(button)
        self.hide()


class SharedBanner(QFrame):
    """Above a roast shared by another roaster: whether the plan learns from it, and the switch."""

    learning_toggled = pyqtSignal()

    def __init__(self, parent=None) -> None:  # noqa: ANN001
        super().__init__(parent)
        self.setObjectName('roastSharedBanner')
        self.setStyleSheet(f"""
            QFrame#roastSharedBanner {{
                background-color: {tint('ACCENT', 22)};
                border: 1px solid {tint('ACCENT', 90)};
                border-radius: 8px;
            }}
            QFrame#roastSharedBanner QLabel {{ background: transparent; border: none; }}
            QFrame#roastSharedBanner QPushButton {{
                background: transparent; color: {THEME['ACCENT']};
                border: 1px solid {THEME['ACCENT']}; border-radius: 14px;
                padding: 4px 14px; font-weight: 600;
            }}
            QFrame#roastSharedBanner QPushButton:hover {{ background-color: {tint('ACCENT', 45)}; }}
        """)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 6, 8, 6)
        layout.setSpacing(8)
        self._text = QLabel()
        self._text.setWordWrap(True)
        self._button = QPushButton()
        self._button.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self._button.clicked.connect(self.learning_toggled)
        layout.addWidget(self._text, 1)
        layout.addWidget(self._button)
        self.hide()

    def show_state(self, text: str, button: str) -> None:
        """``button`` empty: nothing to switch, the line only explains."""
        self._text.setText(text)
        self._button.setText(button)
        self._button.setVisible(bool(button))
        self.show()


class TastingBanner(QFrame):
    """Under a rested roast: asks how it tasted, or recalls what was said."""

    taste_requested = pyqtSignal()
    reference_toggled = pyqtSignal(bool)

    def __init__(self, parent=None) -> None:  # noqa: ANN001
        super().__init__(parent)
        self.setObjectName('roastTastingBanner')
        self.setStyleSheet(f"""
            QFrame#roastTastingBanner {{
                border: 1px solid {tint('MAUVE', 110)};
                border-radius: 8px;
            }}
            QFrame#roastTastingBanner QLabel {{ background: transparent; border: none; }}
            QFrame#roastTastingBanner QPushButton {{
                background: transparent; color: {THEME['MAUVE']};
                border: none; padding: 4px 8px; font-weight: 600;
            }}
            QFrame#roastTastingBanner QPushButton#reference {{
                color: {THEME['OVERLAY1']}; border: 1px solid {THEME['SURFACE1']};
                border-radius: 6px; padding: 0; font-size: 16px; font-weight: 400;
            }}
            QFrame#roastTastingBanner QPushButton#reference:checked {{
                color: {THEME['YELLOW']}; border-color: {THEME['YELLOW']};
                background: {tint('YELLOW', 28)};
            }}
        """)
        layout = QHBoxLayout(self)
        layout.setContentsMargins(12, 6, 8, 6)
        layout.setSpacing(8)
        glyph = QLabel('☕')
        self._text = QLabel()
        self._text.setWordWrap(True)
        self._button = QPushButton()
        self._button.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self._button.clicked.connect(self.taste_requested)
        self._reference = QPushButton()
        self._reference.setObjectName('reference')
        self._reference.setCheckable(True)
        self._reference.setFixedSize(30, 26)
        self._reference.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self._reference.clicked.connect(self.reference_toggled)
        self._reference.hide()
        layout.addWidget(glyph)
        layout.addWidget(self._text, 1)
        layout.addWidget(self._button)
        layout.addWidget(self._reference)
        self.hide()

    def show_state(self, text: str, button: str) -> None:
        """``button`` empty: the line only says something, there is nothing to open."""
        self._text.setText(text)
        self._button.setText(button + " ›" if button else "")
        self._button.setVisible(bool(button))
        self.show()

    def set_reference(self, offered: bool, on: bool) -> None:
        """The reference star: offered on a roast tasted Yes or on the reference, filled on the reference."""
        self._reference.blockSignals(True)
        self._reference.setChecked(on)
        self._reference.blockSignals(False)
        self._reference.setText('★' if on else '☆')
        self._reference.setToolTip(
            QApplication.translate('tilauscope_beancave', 'Reference roast — click to remove') if on else
            QApplication.translate('tilauscope_beancave', 'Make it the reference roast'))
        self._reference.setVisible(offered)


class CurveMessageLabel(QLabel):
    """The line above the curve: shown while it carries a message, gone when it is empty."""

    def setText(self, text: str | None) -> None:  # noqa: N802
        super().setText(text or '')
        self.setVisible(bool(text))


def palette_group_qss() -> str:
    """A group of the Roasts tab's action palette: an inset strip of icon buttons."""
    return (f"QFrame#paletteGroup {{ background:{THEME['SURFACE']};border:1px solid {THEME['BORDER']};"
            f"border-radius:12px; }}"
            f"QToolButton {{ background:transparent;border:1px solid transparent;border-radius:9px;padding:0; }}"
            f"QToolButton:hover:enabled {{ background:{THEME['BORDER']};border-color:{THEME['SURFACE2']}; }}"
            f"QToolButton:pressed {{ background:{THEME['SURFACE1']}; }}"
            + tooltip_qss())


class PaletteIconButton(QToolButton):
    """One icon of the Roasts tab's action palette.

    The icon stands alone; the tooltip carries the action's name and one line of
    help. The QAction stays the source of truth for the text and the enabled
    state, and the button follows it — disabled, it still shows its tooltip.
    """

    def __init__(self, action: QAction, svg_d: str, hint: str) -> None:
        super().__init__()
        self._action = action
        self._hint = hint
        icon = QIcon(svg_pixmap(svg_d, THEME['TEXT'], 18, 1.8))
        icon.addPixmap(svg_pixmap(svg_d, THEME['SURFACE2'], 18, 1.8), QIcon.Mode.Disabled)
        self.setIcon(icon)
        self.setIconSize(QSize(18, 18))
        self.setFixedSize(36, 34)
        self.clicked.connect(action.trigger)
        action.changed.connect(self._follow_action)
        self._follow_action()

    def _follow_action(self) -> None:
        self.setEnabled(self._action.isEnabled())
        self.setCursor(QCursor(Qt.CursorShape.PointingHandCursor if self._action.isEnabled()
                               else Qt.CursorShape.ArrowCursor))
        self.setAccessibleName(self._action.text())
        self.setToolTip(
            f"<b>{html.escape(self._action.text())}</b><br>"
            f"<span style='color:{THEME['SUBTEXT']}'>{html.escape(self._hint)}</span>")


def palette_group(buttons: Sequence[QWidget]) -> QFrame:
    """An inset strip of palette icons, as one group."""
    frame = QFrame()
    frame.setObjectName("paletteGroup")
    frame.setStyleSheet(palette_group_qss())
    lay = QHBoxLayout(frame)
    lay.setContentsMargins(3, 3, 3, 3)
    lay.setSpacing(4)
    for button in buttons:
        lay.addWidget(button)
    return frame


def button_action(button: QPushButton, text: str, slot: Callable[..., object] | None = None) -> QAction:
    """An action for the palette that follows a button's enabled state, and clicks it
    unless another slot is given — for screens where a hidden button stays the holder
    that the rest of the code enables."""
    from PyQt6.QtGui import QAction  # noqa: PLC0415
    action = QAction(text, button)
    action.triggered.connect(slot if slot is not None else button.click)
    _EnabledMirror(button, action)
    return action


class _EnabledMirror(QObject):
    """Copies a button's enabled state onto an action whenever it changes."""

    def __init__(self, button: QPushButton, action: QAction) -> None:
        super().__init__(button)
        self._action = action
        action.setEnabled(button.isEnabled())
        button.installEventFilter(self)

    def eventFilter(self, obj: QObject | None, event: QEvent | None) -> bool:  # noqa: N802
        try:
            if event is not None and event.type() == QEvent.Type.EnabledChange and isinstance(obj, QPushButton):
                self._action.setEnabled(obj.isEnabled())
        except Exception:  # pylint: disable=broad-except
            pass   # an exception in a virtual closes the app
        return False


class PrinterPaletteButton(PaletteIconButton):
    """The label printer's icon in the palette: a dot for its state, the state's
    words in the tooltip. Keeps the `update_status(text, colour)` the printing
    code already calls."""

    def __init__(self, action: QAction, svg_d: str, hint: str | None = None) -> None:
        self._dot = QColor(THEME['CRITICAL'])
        self._status = QApplication.translate("tilauscope_beancave", "Printer: Disconnected")
        self._followers: list[PrinterPaletteButton] = []
        super().__init__(action, svg_d, hint if hint is not None else
                         QApplication.translate("tilauscope_beancave", "This roast's label, on the label printer"))

    def follow_me(self, other: PrinterPaletteButton) -> None:
        """Another printer icon that shows the same printer state as this one."""
        self._followers.append(other)
        other.update_status(self._status, self._dot.name())

    def update_status(self, text: str, color_hex: str) -> None:
        self._status = text
        self._dot = QColor(color_hex)
        self._follow_action()
        self.update()
        for other in self._followers:
            other.update_status(text, color_hex)

    def _follow_action(self) -> None:
        super()._follow_action()
        self.setToolTip(self.toolTip() + f"<br><span style='color:{self._dot.name()}'>{html.escape(self._status)}</span>")

    def paintEvent(self, event: QPaintEvent | None) -> None:  # noqa: N802
        super().paintEvent(event)
        try:
            p = QPainter(self)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            p.setPen(QPen(QColor(THEME['SURFACE']), 2))
            p.setBrush(self._dot)
            p.drawEllipse(self.width() - 13, 3, 9, 9)
            p.end()
        except Exception:  # pylint: disable=broad-except
            pass   # an exception in a virtual closes the app
