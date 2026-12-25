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
"""The roaster check window: one gesture per screen, then a verdict and what to do about it."""

from __future__ import annotations

import logging
from pathlib import Path
from typing import TYPE_CHECKING, Any, Final

from PyQt6.QtCore import QPointF, QRectF, QSize, Qt, QTimer, pyqtSlot
from PyQt6.QtGui import QColor, QPainter, QPainterPath, QPen, QPolygonF
from PyQt6.QtWidgets import (QApplication, QDialog, QFileDialog, QFrame, QGridLayout, QHBoxLayout,
                             QLabel, QMessageBox, QProgressBar, QPushButton, QSizePolicy,
                             QStackedWidget, QVBoxLayout, QWidget)

from tilaucore import roaster_check as core
from tilauscope.box_version_card import open_box_help
from tilauscope.roaster_check import HEAT_S, SETTLE_S, RoasterCheck, refusal
from tilauscope.theme_qss import base_qss, tint
from tilauscope.tilauscope_types import THEME, no_enter_default, show_styled_message
from tilauscope.widgets.config_parts import (close_button, config_card, config_dialog_qss,
                                             dialog_title, separator)

if TYPE_CHECKING:
    from artisanlib.main import ApplicationWindow  # noqa: F401

_log: Final[logging.Logger] = logging.getLogger(__name__)

_COLOUR: Final[dict[str, str]] = {core.OK: 'SUCCESS', core.WARN: 'WARNING', core.BAD: 'CRITICAL'}
_GLYPH: Final[dict[str, str]] = {core.OK: '✓', core.WARN: '!', core.BAD: '!', 'run': '…'}
_BT_COLOUR: Final[str] = 'ACCENT'
_ET_COLOUR: Final[str] = 'CRITICAL'

# the four entries of the side list -> the steps they cover, the parts they judge
_RAIL: Final[tuple[tuple[tuple[str, ...], tuple[str, ...]], ...]] = (
    (('link',), ('link',)),
    (('readings',), ('bt', 'et')),
    (('air', 'drum'), ('air', 'drum')),
    (('heat_ask', 'heat'), ('heat',)),
)
_ORDER: Final[tuple[str, ...]] = ('prep', 'link', 'readings', 'air', 'drum', 'heat_ask', 'heat', 'closing', 'end')


# ── pictures ──────────────────────────────────────────────────────────────────

class _Picture(QWidget):
    """The roaster, its fan or a flame; the drum and the fan turn at `turns` per second."""

    def __init__(self, kind: str) -> None:
        super().__init__()
        self.kind = kind
        self.turns = 0.4
        self._angle = 0.0
        self.setFixedSize(QSize(250, 168))
        self._timer = QTimer(self)
        self._timer.setInterval(40)
        self._timer.timeout.connect(self._turn)

    def showEvent(self, event: Any) -> None:  # noqa: N802
        if self.kind != 'flame':
            self._timer.start()
        super().showEvent(event)

    def hideEvent(self, event: Any) -> None:  # noqa: N802
        self._timer.stop()
        super().hideEvent(event)

    @pyqtSlot()
    def _turn(self) -> None:
        self._angle = (self._angle + self.turns * 360 * 0.04) % 360
        self.update()

    def paintEvent(self, _event: Any) -> None:  # noqa: N802
        try:
            p = QPainter(self)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            p.setPen(Qt.PenStyle.NoPen)
            {'roaster': self._roaster, 'fan': self._fan, 'flame': self._flame}[self.kind](p)
            p.end()
        except Exception:  # pylint: disable=broad-except
            _log.exception('roaster check picture')   # an exception out of a paintEvent closes the app

    def _roaster(self, p: QPainter) -> None:
        light, body, dark, pit = (QColor(THEME[k]) for k in ('SURFACE2', 'SURFACE1', 'BORDER', 'SURFACE'))
        p.setBrush(light)
        p.drawPolygon(QPolygonF([QPointF(92, 18), QPointF(134, 18), QPointF(156, 54), QPointF(74, 54)]))
        p.drawRect(QRectF(198, 78, 36, 20))
        p.setBrush(dark)
        for x in (50, 162):
            p.drawPolygon(QPolygonF([QPointF(x, 130), QPointF(x + 16, 130), QPointF(x + 13, 158), QPointF(x + 3, 158)]))
        p.setBrush(body)
        p.drawRoundedRect(QRectF(26, 50, 176, 84), 20, 20)
        p.setBrush(pit)
        p.drawEllipse(QPointF(86, 92), 31, 31)
        p.drawRoundedRect(QRectF(142, 78, 42, 28), 6, 6)
        p.setBrush(QColor(THEME['SUCCESS']))
        p.drawEllipse(QPointF(154, 92), 4, 4)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(QColor(THEME['ACCENT']), 4))
        for k in range(4):
            p.drawArc(QRectF(62, 68, 48, 48), int((-self._angle + 90 * k) * 16), 58 * 16)

    def _fan(self, p: QPainter) -> None:
        p.translate(self.width() / 2, self.height() / 2)
        p.setPen(QPen(QColor(THEME['SURFACE1']), 4))
        p.setBrush(QColor(THEME['SURFACE']))
        p.drawEllipse(QPointF(0, 0), 74, 74)
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(QColor(THEME['ACCENT']))
        p.rotate(self._angle)
        blade = QPainterPath(QPointF(0, -6))
        blade.cubicTo(-14, -30, -6, -58, 20, -58)
        blade.cubicTo(32, -38, 24, -18, 8, -2)
        blade.closeSubpath()
        for _ in range(4):
            p.drawPath(blade)
            p.rotate(90)
        p.setBrush(QColor(THEME['TEXT']))
        p.drawEllipse(QPointF(0, 0), 10, 10)

    def _flame(self, p: QPainter) -> None:
        p.translate(70, 18)
        for colour, scale, dx, dy in (('WARNING', 1.0, 0, 0), ('TEXT', 0.45, 31, 70)):
            p.save()
            p.translate(dx, dy)
            p.scale(scale, scale)
            path = QPainterPath(QPointF(56, 0))
            path.cubicTo(64, 28, 98, 44, 98, 82)
            path.cubicTo(98, 140, 12, 140, 12, 82)
            path.cubicTo(12, 62, 24, 52, 30, 36)
            path.cubicTo(38, 44, 42, 50, 42, 58)
            path.cubicTo(54, 44, 60, 26, 56, 0)
            p.setBrush(QColor(THEME[colour]))
            p.drawPath(path)
            p.restore()


class _Curve(QWidget):
    """Bean and drum temperatures over the heat step."""

    def __init__(self) -> None:
        super().__init__()
        self.setMinimumHeight(120)
        self.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        self.samples: list[core.Sample] = []

    def paintEvent(self, _event: Any) -> None:  # noqa: N802
        try:
            p = QPainter(self)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            w, h = self.width(), self.height()
            p.setPen(QPen(QColor(THEME['SURFACE1']), 1))
            p.drawLine(0, h - 2, w, h - 2)
            values = [v for s in self.samples for v in (s.bt, s.et) if v is not None]
            if values:
                low, start = min(values), self.samples[0].t
                span = max(15.0, max(values) - low)
                for name, colour in (('et', _ET_COLOUR), ('bt', _BT_COLOUR)):
                    line = QPolygonF([QPointF((s.t - start) / (HEAT_S + SETTLE_S) * (w - 8) + 4,
                                              h - 8 - (v - low) / span * (h - 20))
                                      for s in self.samples if (v := getattr(s, name)) is not None])
                    p.setPen(QPen(QColor(THEME[colour]), 3))
                    p.drawPolyline(line)
            p.end()
        except Exception:  # pylint: disable=broad-except
            _log.exception('roaster check curve')


# ── small parts ───────────────────────────────────────────────────────────────

class _Badge(QLabel):
    """A round mark: running, right, doubtful or wrong."""

    def __init__(self) -> None:
        super().__init__()
        self.setFixedSize(24, 24)
        self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.show_level('')

    def show_level(self, level: str) -> None:
        self.setText(_GLYPH.get(level, ''))
        colour = _COLOUR.get(level)
        ground = THEME[colour] if colour else 'transparent'
        border = THEME[colour] if colour else THEME['ACCENT'] if level == 'run' else THEME['SURFACE1']
        ink = THEME['BG'] if colour else THEME['ACCENT']
        self.setStyleSheet(f'background: {ground}; border: 2px solid {border}; border-radius: 12px;'
                           f' color: {ink}; font-size: 13px; font-weight: 700;')


def _label(text: str = '', size: int = 14, colour: str = 'TEXT', weight: int = 400,
           wrap: bool = True, centre: bool = False) -> QLabel:
    label = QLabel(text)
    label.setWordWrap(wrap)
    if centre:
        label.setAlignment(Qt.AlignmentFlag.AlignCenter)
    label.setStyleSheet(f'color: {THEME[colour]}; font-size: {size}px; font-weight: {weight}; background: transparent;')
    return label


class _Figure(QWidget):
    """A caption over one large value."""

    def __init__(self, caption: str, colour: str = 'TEXT', size: int = 46) -> None:
        super().__init__()
        self._size = size
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(0)
        layout.addWidget(_label(caption, 14, 'SUBTEXT', wrap=False, centre=True))
        self.value = QLabel('—')
        self.value.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.value.setMinimumWidth(150)
        layout.addWidget(self.value)
        self.set_colour(colour)

    def set_colour(self, colour: str) -> None:
        self.value.setStyleSheet(f'color: {THEME[colour]}; font-size: {self._size}px; font-weight: 700;'
                                 ' background: transparent;')


def _button(text: str, variant: str) -> QPushButton:
    button = QPushButton(text)
    button.setObjectName('footerBtn')
    button.setProperty('variant', variant)
    button.setCursor(Qt.CursorShape.PointingHandCursor)
    return button


def _centred(*widgets: QWidget, spacing: int = 18) -> QWidget:
    page = QWidget()
    layout = QVBoxLayout(page)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(spacing)
    layout.addStretch()
    for widget in widgets:
        if isinstance(widget, (_Picture, QLabel)) or widget.property('narrow'):
            layout.addWidget(widget, 0, Qt.AlignmentFlag.AlignHCenter)
        else:
            layout.addWidget(widget)
    layout.addStretch()
    return page


def _row(*widgets: QWidget, spacing: int = 32) -> QWidget:
    row = QWidget()
    layout = QHBoxLayout(row)
    layout.setContentsMargins(0, 0, 0, 0)
    layout.setSpacing(spacing)
    layout.addStretch()
    for widget in widgets:
        layout.addWidget(widget)
    layout.addStretch()
    return row


# ── the window ────────────────────────────────────────────────────────────────

class RoasterCheckDialog(QDialog):
    """Walks the operator through the check."""

    def __init__(self, parent: QWidget | None, aw: ApplicationWindow) -> None:
        super().__init__(parent)
        self.aw = aw
        self._check = RoasterCheck(aw, self)
        self._leaving = False
        self._comparing = False
        self._drag_pos: Any = None
        self.setWindowFlags(Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint
                            | Qt.WindowType.Dialog)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        self.setModal(True)
        self.setStyleSheet(base_qss(ground=False) + config_dialog_qss())
        self._build()
        self._listen()
        self.resize(860, 620)
        no_enter_default(self)
        self._redraw()

    def _listen(self) -> None:
        self._check.changed.connect(self._redraw)
        self._check.ended.connect(self._on_ended)

    # ── construction ─────────────────────────────────────────────────────────

    def _build(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        card, layout = config_card()
        outer.addWidget(card)
        head = QHBoxLayout()
        head.addWidget(dialog_title(QApplication.translate('tilauscope_devices', 'ROASTER CHECK')))
        head.addStretch()
        head.addWidget(_label(str(getattr(self.aw, 'tilau_roaster', '') or ''), 13, 'SUBTEXT', wrap=False))
        close = close_button()
        close.clicked.connect(self.reject)
        head.addWidget(close)
        layout.addLayout(head)
        layout.addWidget(separator())

        body = QHBoxLayout()
        body.setSpacing(28)
        body.addWidget(self._build_rail())
        main = QVBoxLayout()
        main.setSpacing(6)
        self._title = _label('', 24, weight=700)
        self._lede = _label('', 14, 'SUBTEXT')
        main.addWidget(self._title)
        main.addWidget(self._lede)
        self._pages = QStackedWidget()
        self._build_pages()
        main.addWidget(self._pages, 1)
        body.addLayout(main, 1)
        layout.addLayout(body, 1)
        layout.addWidget(separator())
        layout.addLayout(self._build_footer())

    def _build_rail(self) -> QWidget:
        rail = QWidget()
        rail.setFixedWidth(170)
        column = QVBoxLayout(rail)
        column.setContentsMargins(0, 8, 0, 0)
        column.setSpacing(6)
        self._rail: list[tuple[QFrame, _Badge, QLabel]] = []
        for text in (QApplication.translate('tilauscope_devices', 'Link'),
                     QApplication.translate('tilauscope_devices', 'Temperatures'),
                     QApplication.translate('tilauscope_devices', 'Controls'),
                     QApplication.translate('tilauscope_devices', 'Heat')):
            frame = QFrame()
            frame.setObjectName('railRow')
            row = QHBoxLayout(frame)
            row.setContentsMargins(10, 9, 10, 9)
            row.setSpacing(10)
            badge, label = _Badge(), _label(text, 14, 'SUBTEXT', wrap=False)
            row.addWidget(badge)
            row.addWidget(label, 1)
            column.addWidget(frame)
            self._rail.append((frame, badge, label))
        column.addStretch()
        return rail

    def _build_pages(self) -> None:
        has_et = self._has_et = self._probe_et()
        self._page_of: dict[str, int] = {}

        def add(page: QWidget, *steps: str) -> None:
            index = self._pages.addWidget(page)
            for step in steps:
                self._page_of[step] = index

        # start, link and the way out
        self._chain: list[tuple[QWidget, _Badge]] = []
        for text in (QApplication.translate('tilauscope_devices', 'Roaster answers'),
                     QApplication.translate('tilauscope_devices', 'Burner off')):
            badge = _Badge()
            self._chain.append((_row(badge, _label(text, 14, wrap=False), spacing=8), badge))
        self._chain_row = _row(*(w for w, _ in self._chain))
        add(_centred(_Picture('roaster'), self._chain_row), 'prep', 'link', 'closing')

        # readings
        self._bt = _Figure(QApplication.translate('tilauscope_devices', 'Beans'), _BT_COLOUR)
        self._et = _Figure(QApplication.translate('tilauscope_devices', 'Drum'), _ET_COLOUR)
        self._room = _Figure(QApplication.translate('tilauscope_devices', 'Room'), 'TEXT', 30)
        self._et.setVisible(has_et)
        self._room.setVisible(False)
        self._read_bar = self._bar('ACCENT')
        self._bt_count, self._et_count = _label('', 14, 'SUBTEXT', wrap=False), _label('', 14, 'SUBTEXT', wrap=False)
        self._et_count.setVisible(has_et)
        add(_centred(_row(self._bt, self._et, self._room), self._read_bar,
                     _row(self._bt_count, self._et_count)), 'readings')

        # air and drum share one layout, each with its own picture
        self._lever_parts: dict[str, tuple[_Picture, _Figure, _Figure]] = {}
        for name, kind, question in (
                ('air', 'fan', QApplication.translate('tilauscope_devices', 'Do you hear it speed up?')),
                ('drum', 'roaster', QApplication.translate('tilauscope_devices', 'Does it turn faster?'))):
            picture = _Picture(kind)
            sent = _Figure(QApplication.translate('tilauscope_devices', 'Sent'))
            reported = _Figure(QApplication.translate('tilauscope_devices', 'Roaster reports'), 'SUBTEXT')
            self._lever_parts[name] = (picture, sent, reported)
            add(_centred(picture, _row(sent, reported), _label(question, 16, weight=600, wrap=False)), name)

        # heat
        add(_centred(_Picture('flame')), 'heat_ask')
        self._heat_bt = _Figure(QApplication.translate('tilauscope_devices', 'Beans'), _BT_COLOUR)
        self._heat_et = _Figure(QApplication.translate('tilauscope_devices', 'Drum'), _ET_COLOUR)
        self._heat_et.setVisible(has_et)
        self._curve = _Curve()
        self._heat_bar = self._bar('WARNING')
        add(_centred(_row(self._heat_bt, self._heat_et), self._curve, self._heat_bar), 'heat')

        # verdict
        self._end_page = QWidget()
        self._end_layout = QVBoxLayout(self._end_page)
        self._end_layout.setContentsMargins(0, 10, 0, 0)
        self._end_layout.setSpacing(7)
        add(self._end_page, 'end')

    def _probe_et(self) -> bool:
        from tilauscope.probe_visibility import et_available_for
        return et_available_for(self.aw)

    @staticmethod
    def _bar(token: str) -> QProgressBar:
        bar = QProgressBar()
        bar.setRange(0, 1000)
        bar.setTextVisible(False)
        bar.setFixedHeight(8)
        bar.setStyleSheet(f"QProgressBar {{ background: {THEME['BORDER']}; border: none; border-radius: 4px; }}"
                          f"QProgressBar::chunk {{ background: {THEME[token]}; border-radius: 4px; }}")
        return bar

    def _build_footer(self) -> QHBoxLayout:
        footer = QHBoxLayout()
        footer.setSpacing(12)
        self._cancel = _button(QApplication.translate('Button', 'Cancel'), 'ghost')
        self._stop = _button(QApplication.translate('tilauscope_devices', 'Stop the check'), 'danger-outline')
        self._compare = _button(QApplication.translate('tilauscope_devices', 'Compare with last time'), 'ghost')
        self._start = _button(QApplication.translate('tilauscope_devices', 'Start the check'), 'primary')
        self._no = _button(QApplication.translate('tilauscope_devices', 'No'), 'outline')
        self._yes = _button('', 'primary')
        self._skip = _button(QApplication.translate('tilauscope_devices', 'Skip heat'), 'outline')
        self._warm = _button(QApplication.translate('tilauscope_devices', 'Warm it up'), 'primary')
        self._save = _button(QApplication.translate('tilauscope_devices', 'Save the report'), 'outline')
        self._again = _button(QApplication.translate('tilauscope_devices', 'Test again'), 'outline')
        self._done = _button(QApplication.translate('tilauscope_common', 'Done'), 'primary')
        for button in (self._cancel, self._stop, self._compare):
            footer.addWidget(button)
        footer.addStretch()
        for button in (self._skip, self._no, self._save, self._again, self._start, self._warm, self._yes, self._done):
            footer.addWidget(button)
        self._cancel.clicked.connect(self.reject)
        self._stop.clicked.connect(self._check_stop)
        self._compare.clicked.connect(self._on_compare)
        self._start.clicked.connect(self._on_start)
        self._no.clicked.connect(lambda _checked=False: self._check.answer(False))
        self._yes.clicked.connect(lambda _checked=False: self._check.answer(True))
        self._skip.clicked.connect(lambda _checked=False: self._check.skip_heat())
        self._warm.clicked.connect(lambda _checked=False: self._check.warm_up())
        self._save.clicked.connect(self._on_save)
        self._again.clicked.connect(self._on_again)
        self._done.clicked.connect(self.accept)
        return footer

    # ── gestures ─────────────────────────────────────────────────────────────

    @pyqtSlot()
    def _on_start(self) -> None:
        why = self._check.start()
        if why:
            show_styled_message(self, QApplication.translate('tilauscope_devices', 'Roaster check'),
                                refusal_text(why), QMessageBox.Icon.Information)

    @pyqtSlot()
    def _check_stop(self) -> None:
        self._check.stop()

    @pyqtSlot()
    def _on_again(self) -> None:
        self._check.deleteLater()
        self._check = RoasterCheck(self.aw, self)
        self._comparing = False
        self._listen()
        self._redraw()

    @pyqtSlot()
    def _on_compare(self) -> None:
        self._comparing = not self._comparing
        self._fill_end()

    @pyqtSlot()
    def _on_save(self) -> None:
        report = self._check.report
        if report is None:
            return
        target, _ = QFileDialog.getSaveFileName(
            self, QApplication.translate('tilauscope_devices', 'Save the report'),
            str(Path.home() / f'{report.stem}.txt'), 'Text (*.txt)')
        if not target:
            return
        try:
            from tilauscope.tilau_exceptions import _runtime_sensitive_values, sanitize_log_text
            text = sanitize_log_text(report.read_text(encoding='utf-8'), _runtime_sensitive_values())
            Path(target).write_text(text, encoding='utf-8')
        except OSError:
            _log.exception('roaster check: saving the report failed')
            show_styled_message(self, QApplication.translate('tilauscope_devices', 'Roaster check'),
                                QApplication.translate('tilauscope_devices',
                                                       'The report could not be saved there. Choose another folder.'),
                                QMessageBox.Icon.Warning)

    def reject(self) -> None:
        """Leaving never leaves the burner on: a running check stops first, then the window closes."""
        if self._check.step in ('prep', 'end'):
            super().reject()
            return
        self._leaving = True
        self._check.stop()

    def closeEvent(self, event: Any) -> None:  # noqa: N802
        if self._check.step not in ('prep', 'end'):
            event.ignore()
            self.reject()
            return
        super().closeEvent(event)

    def mousePressEvent(self, event: Any) -> None:  # noqa: N802
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_pos = event.globalPosition().toPoint() - self.pos()
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: Any) -> None:  # noqa: N802
        if self._drag_pos is not None and event.buttons() & Qt.MouseButton.LeftButton:
            self.move(event.globalPosition().toPoint() - self._drag_pos)
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: Any) -> None:  # noqa: N802
        self._drag_pos = None
        super().mouseReleaseEvent(event)

    # ── drawing ──────────────────────────────────────────────────────────────

    @pyqtSlot()
    def _on_ended(self) -> None:
        if self._leaving:
            super().reject()
            return
        self._fill_end()
        self._redraw()

    @pyqtSlot()
    def _redraw(self) -> None:
        step = self._check.step
        self._pages.setCurrentIndex(self._page_of[step])
        title, lede = self._heading(step)
        self._title.setText(title)
        self._lede.setText(lede)
        self._draw_rail(step)
        running = step not in ('prep', 'closing', 'end')
        self._stop.setText(QApplication.translate('tilauscope_devices', 'Stop heating')
                           if step == 'heat' else QApplication.translate('tilauscope_devices', 'Stop the check'))
        lever = self._check.record.levers.get(step)
        for button, shown in (
                (self._cancel, step == 'prep'), (self._start, step == 'prep'), (self._stop, running),
                (self._no, lever is not None), (self._yes, lever is not None),
                (self._skip, step == 'heat_ask'), (self._warm, step == 'heat_ask'),
                (self._compare, step == 'end' and self._check.previous is not None),
                (self._save, step == 'end' and self._check.report is not None),
                (self._again, step == 'end'), (self._done, step == 'end')):
            button.setVisible(shown)
        if lever is not None:
            self._draw_lever(step, lever)
        elif step in ('prep', 'link', 'closing'):
            self._chain_row.setVisible(step == 'link')
            answers, burner_off = self._check.link_progress()
            self._chain[0][1].show_level(core.OK if answers else 'run')
            self._chain[1][1].show_level(core.OK if burner_off else 'run' if answers else '')
        elif step == 'readings':
            self._draw_readings()
        elif step == 'heat':
            self._draw_heat()

    def _draw_rail(self, step: str) -> None:
        findings = {f.part: f.level for f in core.judge(self._check.record)} if step != 'prep' else {}
        at = _ORDER.index(step)
        for (steps, parts), (frame, badge, label) in zip(_RAIL, self._rail, strict=True):
            here = step in steps
            past = at > _ORDER.index(steps[-1])
            levels = [findings[p] for p in parts if p in findings]
            level = next((x for x in (core.BAD, core.WARN, core.OK) if x in levels), '') if past else ''
            badge.show_level('run' if here else level)
            label.setStyleSheet(f"color: {THEME['TEXT' if here else 'SUBTEXT']}; font-size: 14px;"
                                f" font-weight: {600 if here else 400}; background: transparent;")
            frame.setStyleSheet(f"#railRow {{ background: {THEME['BORDER'] if here else 'transparent'};"
                                " border-radius: 10px; }")

    def _shown(self, celsius: float | None) -> str:
        if celsius is None:
            return '—'
        fahrenheit = self.aw.qmc.mode == 'F'
        return f'{celsius * 1.8 + 32 if fahrenheit else celsius:.1f} °{"F" if fahrenheit else "C"}'

    def _gap(self, celsius: float | None, signed: bool = False) -> str:
        """A difference of temperatures, in the operator's unit."""
        if celsius is None:
            return '—'
        fahrenheit = self.aw.qmc.mode == 'F'
        value = celsius * 1.8 if fahrenheit else celsius
        return f'{value:{"+" if signed else ""}.1f} °{"F" if fahrenheit else "C"}'

    def _draw_readings(self) -> None:
        check, latest = self._check, self._check.latest()
        if latest is not None:
            self._bt.value.setText(self._shown(latest.bt))
            self._et.value.setText(self._shown(latest.et))
        room = check.record.room_c
        self._room.setVisible(room is not None)
        self._room.value.setText(self._shown(room))
        target = check.readings_target()
        self._read_bar.setValue(int(1000 * min(1.0, check.record.expected_readings / target)))
        self._bt_count.setText(QApplication.translate('tilauscope_devices', 'Bean probe: {0} of {1}').format(
            min(target, check.readings_got('bt')), target))
        self._et_count.setText(QApplication.translate('tilauscope_devices', 'Drum probe: {0} of {1}').format(
            min(target, check.readings_got('et')), target))

    def _draw_lever(self, name: str, lever: core.LeverResult) -> None:
        picture, sent, reported = self._lever_parts[name]
        raised = self._check.raised()
        unit = self._check.unit({'air': 0, 'drum': 1}[name])
        picture.turns = 1.6 if raised else 0.4
        sent.value.setText(f'{lever.target if raised else lever.start}{unit}')
        if lever.took_s is not None:
            reported.value.setText(f'{lever.target}{unit}')
        else:
            reported.value.setText('—' if lever.reported is None else f'{lever.reported:g}{unit}')
        reported.set_colour('SUCCESS' if lever.took_s is not None else 'SUBTEXT')
        waiting = raised and not lever.answer
        self._yes.setText(QApplication.translate('tilauscope_devices', 'Yes, I hear it') if name == 'air'
                          else QApplication.translate('tilauscope_devices', 'Yes, it does'))
        self._yes.setEnabled(waiting)
        self._no.setEnabled(waiting)

    def _draw_heat(self) -> None:
        latest = self._check.latest()
        if latest is not None:
            self._heat_bt.value.setText(self._shown(latest.bt))
            self._heat_et.value.setText(self._shown(latest.et))
        self._curve.samples = [s for s in self._check.record.samples if s.step == 'heat']
        self._curve.update()
        self._heat_bar.setValue(int(1000 * min(1.0, self._check.elapsed() / (HEAT_S + SETTLE_S))))

    def _heading(self, step: str) -> tuple[str, str]:
        check = self._check
        if step == 'prep':
            return (QApplication.translate('tilauscope_devices', 'Empty the drum, switch the roaster on'),
                    QApplication.translate('tilauscope_devices',
                       'The check takes about three minutes. The burner stays off until you say so.'))
        if step == 'link':
            return (QApplication.translate('tilauscope_devices', 'Reaching the roaster'),
                    QApplication.translate('tilauscope_devices', 'The burner is switched off before anything else.'))
        if step == 'readings':
            return (QApplication.translate('tilauscope_devices', 'Leave the roaster alone for a moment'),
                    QApplication.translate('tilauscope_devices', 'TilauScope checks that every reading arrives and makes sense.'))
        if step in ('air', 'drum'):
            lever = check.record.levers[step]
            unit = check.unit({'air': 0, 'drum': 1}[step])
            start, target = f'{lever.start}{unit}', f'{lever.target}{unit}'
            if step == 'air':
                return (QApplication.translate('tilauscope_devices', 'Listen to the fan'),
                        QApplication.translate('tilauscope_devices', 'TilauScope raises the air from {0} to {1}, then puts it back.'
                           ).format(start, target))
            return (QApplication.translate('tilauscope_devices', 'Watch the drum'),
                    QApplication.translate('tilauscope_devices', 'TilauScope speeds the drum up from {0} to {1}, then puts it back.'
                       ).format(start, target))
        if step == 'heat_ask':
            return (QApplication.translate('tilauscope_devices', 'Warm the roaster for one minute?'),
                    QApplication.translate('tilauscope_devices',
                       'The only way to be sure that the burner heats and that each probe follows. '
                       'Keep the drum empty and stay beside the roaster.'))
        if step == 'heat':
            if check.heating():
                return (QApplication.translate('tilauscope_devices', 'Stay beside the roaster'),
                        QApplication.translate('tilauscope_devices', 'Burner at {0}, drum empty.').format(
                            f'{check.record.heat_pct}{check.unit(3)}'))
            return (QApplication.translate('tilauscope_devices', 'Burner off, a last look'),
                    QApplication.translate('tilauscope_devices', 'The probes keep climbing for a few seconds.'))
        if step == 'closing':
            return (QApplication.translate('tilauscope_devices', 'Letting go of the roaster'),
                    QApplication.translate('tilauscope_devices', 'Burner off. The link is closing.'))
        return self._verdict(), QApplication.translate('tilauscope_devices', 'Burner off, link closed.')

    # ── verdict ──────────────────────────────────────────────────────────────

    def _verdict(self) -> str:
        record, findings = self._check.record, self._check.findings
        result = core.outcome(findings)
        if result == core.BAD:
            return QApplication.translate('tilauscope_devices', 'Not ready yet')
        if record.stopped:
            return QApplication.translate('tilauscope_devices', 'Check stopped')
        if result == core.WARN:
            return QApplication.translate('tilauscope_devices', 'It works, one thing to check')
        if record.read_only:
            return QApplication.translate('tilauscope_devices', 'Your roaster is read correctly')
        if result == 'partial':
            return QApplication.translate('tilauscope_devices', 'It works, heat not tested')
        return QApplication.translate('tilauscope_devices', 'Your roaster is ready')

    def _fill_end(self) -> None:
        while self._end_layout.count():
            item = self._end_layout.takeAt(0)
            widget = item.widget() if item is not None else None
            if widget is not None:
                widget.hide()
                widget.deleteLater()
        self._compare.setText(QApplication.translate('tilauscope_devices', 'Back to the result') if self._comparing
                              else QApplication.translate('tilauscope_devices', 'Compare with last time'))
        self._end_layout.addStretch()
        if self._comparing:
            self._end_layout.addWidget(self._comparison())
        else:
            main = core.main_finding(self._check.findings)
            if main is not None:
                self._end_layout.addWidget(self._advice_box(main))
            for finding in self._check.findings:
                self._end_layout.addWidget(self._finding_row(finding))
        self._end_layout.addStretch()

    def _advice_box(self, finding: core.Finding) -> QFrame:
        token = _COLOUR[finding.level]
        box = QFrame()
        box.setObjectName('advice')
        box.setStyleSheet(f'#advice {{ background: {tint(token, 0.10)}; border: 1px solid {THEME[token]};'
                          ' border-radius: 12px; }')
        layout = QVBoxLayout(box)
        layout.setContentsMargins(16, 12, 16, 12)
        layout.setSpacing(3)
        gesture, why = advice(finding, self._gap)
        layout.addWidget(_label(gesture, 16, weight=600))
        layout.addWidget(_label(why, 13))
        if finding.code == 'old_box':
            how = QPushButton(QApplication.translate('tilauscope_devices', 'See how'))
            how.setStyleSheet(f"QPushButton {{ color: {THEME['ACCENT']}; background: transparent; border: none;"
                              ' font-weight: 600; padding: 4px 0; text-align: left; }')
            how.setCursor(Qt.CursorShape.PointingHandCursor)
            how.clicked.connect(open_box_help)
            layout.addWidget(how, alignment=Qt.AlignmentFlag.AlignLeft)
        return box

    def _finding_row(self, finding: core.Finding) -> QFrame:
        row = QFrame()
        row.setObjectName('finding')
        row.setStyleSheet(f"#finding {{ background: {THEME['SURFACE']}; border-radius: 10px; }}")
        layout = QHBoxLayout(row)
        layout.setContentsMargins(14, 8, 14, 8)
        layout.setSpacing(12)
        badge = _Badge()
        badge.show_level(finding.level)
        name = _label(part_name(finding.part), 14, weight=600, wrap=False)
        name.setMinimumWidth(110)
        layout.addWidget(badge)
        layout.addWidget(name)
        layout.addWidget(_label(detail(finding, self._gap), 13, 'SUBTEXT'), 1)
        return row

    def _comparison(self) -> QWidget:
        table = QWidget()
        grid = QGridLayout(table)
        grid.setHorizontalSpacing(24)
        grid.setVerticalSpacing(9)
        previous = self._check.previous or {}
        before = previous.get('measures', {})
        for column, text in enumerate(('', QApplication.translate('tilauscope_devices', 'Today'),
                                       QApplication.translate('tilauscope_devices', 'Last good check ({0})').format(
                                           str(previous.get('started', ''))[:10]))):
            grid.addWidget(_label(text, 13, 'SUBTEXT', wrap=False), 0, column)
        seconds = lambda v: '—' if v is None else f'{v:g} s'  # noqa: E731
        count = lambda v: '—' if v is None else f'{v:g}'  # noqa: E731
        gap = lambda v: self._gap(v, signed=True)  # noqa: E731
        now = core.measures(self._check.record)
        row = 1
        for key, name, shown in (
                ('connect_s', QApplication.translate('tilauscope_devices', 'Time to connect'), seconds),
                ('lost', QApplication.translate('tilauscope_devices', 'Readings lost'), count),
                ('bt_minus_et', QApplication.translate('tilauscope_devices', 'Beans minus drum, at rest'), gap),
                ('bt_minus_room', QApplication.translate('tilauscope_devices', 'Beans minus room, at rest'), gap),
                ('et_minus_room', QApplication.translate('tilauscope_devices', 'Drum minus room, at rest'), gap),
                ('air_s', QApplication.translate('tilauscope_devices', 'Air order to report'), seconds),
                ('bt_rise', QApplication.translate('tilauscope_devices', 'Beans, rise when heated'), gap),
                ('et_rise', QApplication.translate('tilauscope_devices', 'Drum, rise when heated'), gap),
                ('first_move_s', QApplication.translate('tilauscope_devices', 'Burner on to first rise'), seconds)):
            if now.get(key) is None and before.get(key) is None:
                continue
            grid.addWidget(_label(name, 14, wrap=False), row, 0)
            grid.addWidget(_label(shown(now.get(key)), 14, weight=600, wrap=False), row, 1)
            grid.addWidget(_label(shown(before.get(key)), 14, 'SUBTEXT', wrap=False), row, 2)
            row += 1
        grid.setColumnStretch(2, 1)
        return table


# ── words ─────────────────────────────────────────────────────────────────────

def refusal_text(why: str) -> str:
    if why == 'monitoring':
        return QApplication.translate('tilauscope_devices', 'Turn monitoring off first: the check starts and stops it itself.')
    if why == 'simulator':
        return QApplication.translate('tilauscope_devices', 'Turn the simulator off first: the check needs the real roaster.')
    if why == 'no_meter':
        return QApplication.translate('tilauscope_devices', 'No roaster is set up yet. Choose what reads it in Devices, then check it.')
    return QApplication.translate('tilauscope_devices', 'Monitoring did not start. Save or discard the open roast, then try again.')


def part_name(part: str) -> str:
    return {'link': QApplication.translate('tilauscope_devices', 'Link'), 'bt': QApplication.translate('tilauscope_devices', 'Bean probe'),
            'et': QApplication.translate('tilauscope_devices', 'Drum probe'), 'air': QApplication.translate('tilauscope_devices', 'Air'),
            'drum': QApplication.translate('tilauscope_devices', 'Drum'), 'heat': QApplication.translate('tilauscope_devices', 'Heat')}[part]


def detail(f: core.Finding, gap: Any) -> str:
    """What was seen of one part, on one line."""
    v = f.values
    if f.code == 'not_tested':
        return QApplication.translate('tilauscope_devices', 'not tested')
    if f.part == 'link':
        if f.code == 'dropped':
            return QApplication.translate('tilauscope_devices', 'answered, then went silent')
        if f.code == 'burner_not_off':
            return QApplication.translate('tilauscope_devices', 'answers, but its burner does not go to 0')
        if v.get('box'):
            return QApplication.translate('tilauscope_devices', 'answers in {0} s, box version {1}').format(v['took'], v['box'])
        if f.code == 'ok':
            return QApplication.translate('tilauscope_devices', 'answers in {0} s, burner off confirmed').format(v['took'])
        if f.code == 'ok_unconfirmed':
            return QApplication.translate('tilauscope_devices', 'answers in {0} s').format(v['took'])
        return QApplication.translate('tilauscope_devices', 'no answer')
    if f.part in ('bt', 'et'):
        count = QApplication.translate('tilauscope_devices', '{0} of {1} readings').format(v['got'], v['expected'])
        extra = {
            'zeros': QApplication.translate('tilauscope_devices', 'all at zero'),
            'twin': QApplication.translate('tilauscope_devices', 'always equal to the other probe'),
            'no_rise': QApplication.translate('tilauscope_devices', 'does not follow the heat'),
            'warm': QApplication.translate('tilauscope_devices', 'roaster still warm'),
        }.get(f.code, '')
        if f.code == 'off_room':
            extra = QApplication.translate('tilauscope_devices', '{0} from the room').format(gap(v['off'], True))
        elif f.code == 'apart':
            extra = QApplication.translate('tilauscope_devices', '{0} from the drum probe').format(gap(v['off'], True))
        return f'{count}, {extra}' if extra else count
    if f.part in ('air', 'drum'):
        if f.code == 'ok':
            return QApplication.translate('tilauscope_devices', 'received in {0} s, noticed by you').format(v['took'])
        if f.code == 'noticed':
            return QApplication.translate('tilauscope_devices', 'noticed by you')
        if f.code == 'not_noticed':
            return QApplication.translate('tilauscope_devices', 'received in {0} s, not noticed').format(v['took'])
        if f.code == 'not_reported':
            return QApplication.translate('tilauscope_devices', 'noticed by you, the roaster still reports {0}').format(f"{v['reported']:g}")
        return QApplication.translate('tilauscope_devices', 'no change')
    if f.code == 'skipped':
        return QApplication.translate('tilauscope_devices', 'skipped')
    if f.code == 'stopped':
        return QApplication.translate('tilauscope_devices', 'stopped before the end')
    if f.code == 'too_hot':
        return QApplication.translate('tilauscope_devices', 'not tested, the roaster is already hot')
    if v.get('et') is None:
        return QApplication.translate('tilauscope_devices', 'beans {0}').format(gap(v['bt'], True))
    return QApplication.translate('tilauscope_devices', 'beans {0}, drum {1}').format(gap(v['bt'], True), gap(v['et'], True))


def advice(f: core.Finding, gap: Any) -> tuple[str, str]:
    """(the gesture, why) for the finding the operator acts on."""
    v = f.values
    key = (f.part, f.code)
    if f.part == 'link':
        if f.code == 'bluetooth_off':
            return (QApplication.translate('tilauscope_devices', 'Turn Bluetooth on, then test again'),
                    QApplication.translate('tilauscope_devices', 'This roaster is linked by Bluetooth and this computer has it off.'))
        if f.code == 'not_paired':
            return (QApplication.translate('tilauscope_devices', 'Choose the roaster in TilauScope Config › Sensors'),
                    QApplication.translate('tilauscope_devices', 'No Bluetooth box is chosen yet for this roaster.'))
        if f.code == 'not_found':
            return (QApplication.translate('tilauscope_devices', 'Switch the roaster on, close to this computer'),
                    QApplication.translate('tilauscope_devices', 'Bluetooth works but the roaster did not answer. Close any other app, '
                                             'phone or tablet using it, then test again.'))
        if f.code == 'port_missing':
            return (QApplication.translate('tilauscope_devices', 'Plug the USB cable in, or choose its port in Devices'),
                    QApplication.translate('tilauscope_devices', 'The USB port chosen for this roaster is not on this computer now.'))
        if f.code == 'old_box':
            return (QApplication.translate('tilauscope_devices', 'Update the box, then test again'),
                    QApplication.translate('tilauscope_devices', 'Your box runs version {0}. On newer Skywalker V1 roasters, '
                                             'versions before {1} can make the heat cut out.').format(v['box'], v['needed']))
        if f.code == 'dropped':
            return (QApplication.translate('tilauscope_devices', 'Bring the roaster and the computer closer, then test again'),
                    QApplication.translate('tilauscope_devices', 'The link was lost during the check. In a roast, the temperatures would stop.'))
        if f.code == 'burner_not_off':
            return (QApplication.translate('tilauscope_devices', 'Switch the roaster off now, then on again'),
                    QApplication.translate('tilauscope_devices', 'It still reports heat after the order to stop heating. '
                                             'Do not roast until this check passes.'))
        return (QApplication.translate('tilauscope_devices', 'Switch the roaster off and on, then test again'),
                QApplication.translate('tilauscope_devices', 'No temperature came. If it happens again, check the port and the roaster '
                                         'chosen in Devices.'))
    if f.code == 'zeros':
        return (QApplication.translate('tilauscope_devices', 'Check the cable between the box and the roaster'),
                QApplication.translate('tilauscope_devices', 'The box answers but every temperature reads zero: no roaster behind it. '
                                         'The roaster must be on, and the cable of the box must carry power and data.'))
    if key == ('bt', 'silent'):
        return (QApplication.translate('tilauscope_devices', 'Check the bean probe and its cable'),
                QApplication.translate('tilauscope_devices', 'The roaster answers but no bean temperature comes. If the probe is fine, '
                                         'check the channel chosen for it in Devices.'))
    if key == ('et', 'silent'):
        return (QApplication.translate('tilauscope_devices', 'Check the drum probe and its cable'),
                QApplication.translate('tilauscope_devices', 'This roaster has a drum probe but no value came from it. If the probe is '
                                         'fine, check the channel chosen for it in Devices.'))
    if f.code in ('lost', 'some_lost'):
        return (QApplication.translate('tilauscope_devices', 'Check the cable, or bring the roaster closer'),
                QApplication.translate('tilauscope_devices', 'Only {0} readings of {1} arrived: the curve would have holes.'
                   ).format(v['got'], v['expected']))
    if f.code == 'twin':
        return (QApplication.translate('tilauscope_devices', 'Check the channels of the two probes in Devices'),
                QApplication.translate('tilauscope_devices', 'Beans and drum always read the same: one probe is probably read twice.'))
    if f.code == 'no_rise':
        return (QApplication.translate('tilauscope_devices', 'Check that this probe is in place and connected'),
                QApplication.translate('tilauscope_devices', 'The other probe climbed with the heat, this one moved by {0}.'
                   ).format(gap(v['rise'])))
    if f.code == 'off_room':
        return (QApplication.translate('tilauscope_devices', 'Was the roaster used in the last hour?'),
                QApplication.translate('tilauscope_devices', 'If so, let it cool and test again. If not, this probe reads {0} away '
                                         'from the room temperature.').format(gap(v['off'], True)))
    if f.code == 'apart':
        return (QApplication.translate('tilauscope_devices', 'Was the roaster used in the last hour?'),
                QApplication.translate('tilauscope_devices', 'If so, let it cool and test again. If not, one of the two probes is off: '
                                         'at rest, beans read {0} from the drum.').format(gap(v['off'], True)))
    if f.part in ('air', 'drum'):
        if f.code == 'not_reported':
            return (QApplication.translate('tilauscope_devices', 'Test again, and watch the value the roaster reports'),
                    QApplication.translate('tilauscope_devices', 'You noticed the change but the roaster still reports the old level.'))
        return (QApplication.translate('tilauscope_devices', 'Switch the roaster off and on, then test again'),
                QApplication.translate('tilauscope_devices', 'The order went out but nothing changed for you. '
                                         'Heat was not tested: never heat without air and a turning drum.'))
    return (QApplication.translate('tilauscope_devices', 'Check that the burner is allowed to heat on the roaster'),
            QApplication.translate('tilauscope_devices', 'The burner was on for a minute and no temperature climbed.'))


def open_roaster_check(parent: QWidget | None, aw: ApplicationWindow) -> RoasterCheckDialog | None:
    """Open the check, or say why it cannot run now."""
    why = refusal(aw)
    if why:
        show_styled_message(parent, QApplication.translate('tilauscope_devices', 'Roaster check'),
                            refusal_text(why), QMessageBox.Icon.Information)
        return None
    dialog = RoasterCheckDialog(parent, aw)
    dialog.show()
    dialog.raise_()
    return dialog
