# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (c) 2026 Tilau
# This file is part of TilauScope.

"""The link to a roaster that keeps heating without it is down: said on top of the curve.

Validated mockup 2026-12-25. The Trident and Cubean boxes keep heat, drum and air when
Bluetooth drops, so the operator is told to stay beside the roaster, then to switch it
off by hand. Nothing is ever blocked: the banner takes neither focus nor clicks, and
goes away by itself once the link is back. Monitoring switched off meanwhile, nothing will
tell any more: the banner stays until the operator says the roaster is off.
"""

from __future__ import annotations

import time
from collections.abc import Callable
from typing import Any, Final

from PyQt6.QtCore import QEvent, QObject, QPointF, QRectF, Qt, QTimer, pyqtSignal, pyqtSlot
from PyQt6.QtGui import QColor, QPainter, QPainterPath, QPen, QPolygonF
from PyQt6.QtWidgets import QApplication, QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from tilauscope.tilauscope_types import THEME

SWITCH_OFF_S: Final[float] = 30.0   # link still down: the operator switches the roaster off
_BACK_S: Final[float] = 10.0        # how long the return stays said
_MAX_WIDTH: Final[int] = 860
_MARGIN: Final[int] = 24
_TOP: Final[int] = 48               # under the roast title


class _Icon(QWidget):
    """A broken link, or a tick once it is back."""

    def __init__(self) -> None:
        super().__init__()
        self._token = 'WARNING'
        self.setFixedSize(48, 48)

    def set_token(self, token: str) -> None:
        self._token = token
        self.update()

    def paintEvent(self, _event: Any) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(QColor(THEME[self._token]), 3.5, Qt.PenStyle.SolidLine,
                            Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        if self._token == 'SUCCESS':
            painter.drawPolyline(QPolygonF([QPointF(10, 26), QPointF(20, 36), QPointF(39, 13)]))
        else:
            painter.translate(24, 24)
            painter.rotate(-45)
            for side in (-1, 1):
                half = QPainterPath(QPointF(side * 6, -7))
                half.lineTo(side * 13, -7)
                half.arcTo(QRectF(side * 13 - 7, -7, 14, 14), 90, -180 * side)
                half.lineTo(side * 6, 7)
                painter.drawPath(half)
            for x in (-4, 4):
                painter.drawLine(QPointF(x * 0.4, -12), QPointF(x, -18))
                painter.drawLine(QPointF(x * 0.4, 12), QPointF(x, 18))
        painter.end()


class LinkLostBanner(QFrame):
    """Down, then waiting for the box's first echo, then back, then gone."""

    changed = pyqtSignal()   # the status line follows

    def __init__(self, curve: QWidget, beans_inside: Callable[[], bool | None], burner: Callable[[], float]) -> None:
        super().__init__(curve)
        self._beans_inside = beans_inside   # None when nothing is being recorded
        self._beans = False         # the last answer: a recording stopped meanwhile leaves the beans in
        self._burner = burner       # the level the box itself reports, -1 when unknown
        self._state = ''            # '', 'lost', 'waiting', 'back' or 'off'
        self._since = 0.0
        self._lost_since = 0.0      # start of the outage 'waiting' may still belong to
        self._preheat = False       # the outage stopped a preheat
        self._token = ''
        self.setObjectName('linkLost')
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)

        root = QHBoxLayout(self)
        root.setContentsMargins(20, 14, 20, 14)
        root.setSpacing(18)
        self._icon = _Icon()
        root.addWidget(self._icon)
        words = QVBoxLayout()
        words.setSpacing(4)
        self._title = QLabel()
        self._title.setObjectName('linkTitle')
        self._title.setWordWrap(True)
        self._text = QLabel()
        self._text.setWordWrap(True)
        words.addWidget(self._title)
        words.addWidget(self._text)
        root.addLayout(words, 1)
        self._count_box = QWidget()
        count = QVBoxLayout(self._count_box)
        count.setContentsMargins(0, 0, 0, 0)
        count.setSpacing(0)
        caption = QLabel(QApplication.translate('tilauscope_devices', 'Link lost for'))
        caption.setObjectName('linkCaption')
        self._count = QLabel()
        self._count.setObjectName('linkCount')
        for label in (caption, self._count):
            label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            count.addWidget(label)
        root.addWidget(self._count_box)
        self._is_off = QPushButton(QApplication.translate('tilauscope_devices', 'It is off'))
        self._is_off.setObjectName('linkIsOff')
        self._is_off.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self._is_off.setCursor(Qt.CursorShape.PointingHandCursor)
        self._is_off.clicked.connect(self.clear)
        root.addWidget(self._is_off)

        self._timer = QTimer(self)
        self._timer.setInterval(1000)
        self._timer.timeout.connect(self._refresh)
        self.hide()
        curve.installEventFilter(self)

    @property
    def active(self) -> bool:
        """An outage is being told, its end included."""
        return bool(self._state)

    @property
    def lost(self) -> bool:
        return self._state == 'lost'

    @property
    def token(self) -> str:
        """The theme colour of what is said now."""
        return self._token

    def show_lost(self, preheat: bool) -> None:
        if self.lost:
            return   # the same outage: its count goes on
        self._preheat = preheat or (self.active and self._preheat)
        self._beans = self.active and self._beans
        # gone again before the box answered: still the same outage, its count goes on
        same = self._state == 'waiting' and time.monotonic() - self._since < _BACK_S
        self._enter('lost', self._lost_since if same else None)

    def link_up(self) -> None:
        """The link is back, but what the box does is not known before its first echo."""
        if self.lost:
            self._lost_since = self._since
            self._enter('waiting')

    def show_back(self) -> None:
        if self._state == 'waiting':
            self._enter('back')

    def monitoring_off(self) -> None:
        """Nothing reconnects any more, and the last orders never reached a roaster out of reach."""
        if self.lost:
            self._read_beans()
            self._lost_since = self._since
            self._enter('off')
        elif self._state != 'off':
            self.clear()

    def monitoring_on(self) -> None:
        """Reconnecting again: the same outage goes on."""
        if self._state == 'off':
            self._enter('lost', self._lost_since)

    @pyqtSlot()
    def clear(self) -> None:
        if self.active:
            self._enter('')

    def _enter(self, state: str, since: float | None = None) -> None:
        self._state = state
        self._since = time.monotonic() if since is None else since
        # the curve under the banner stays usable, except while its button waits for a click
        self.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents, state != 'off')
        if state == 'off':
            self._timer.stop()
            self._refresh()
        elif state in ('lost', 'back'):
            self._timer.start()
            self._refresh()
        else:
            self._token = ''
            self.hide()
            if state:
                self._timer.start()   # a box that never answers ends the outage too
            else:
                self._timer.stop()
        self.changed.emit()

    @pyqtSlot()
    def _refresh(self) -> None:
        elapsed = time.monotonic() - self._since
        before = self._token
        if self._state in ('waiting', 'back') and elapsed >= _BACK_S:
            self.clear()
            return
        if self._state == 'waiting':
            return   # nothing is claimed before the box answers
        if self._state == 'back':
            self._token = 'SUCCESS'
            title, text = self._back_words()
        elif self._state == 'off':
            self._token = 'CRITICAL'
            title, text = self._switch_off_words(), QApplication.translate(
                'tilauscope_devices', 'Monitoring is off, but the roaster may still be heating.')
        else:
            self._read_beans()
            self._token = 'CRITICAL' if elapsed >= SWITCH_OFF_S else 'WARNING'
            title, text = self._lost_words(elapsed >= SWITCH_OFF_S)
            self._count.setText(f'{int(elapsed) // 60}:{int(elapsed) % 60:02d}')
        self._count_box.setVisible(self.lost)
        self._is_off.setVisible(self._state == 'off')
        self._title.setText(title)
        self._text.setText(text)
        if self._token != before:
            self._paint_state()
            self.changed.emit()
        self._place()
        if self.isHidden():
            self.show()
            self.raise_()

    def _read_beans(self) -> None:
        beans = self._beans_inside()
        if beans is not None:
            self._beans = beans

    def _switch_off_words(self) -> str:
        return (QApplication.translate('tilauscope_devices', 'Empty the drum, then switch the roaster off by hand')
                if self._beans else QApplication.translate('tilauscope_devices', 'Switch the roaster off by hand'))

    def _lost_words(self, late: bool) -> tuple[str, str]:
        if late:
            return self._switch_off_words(), QApplication.translate(
                'tilauscope_devices', 'The link has not come back and the roaster may still be heating.')
        title = QApplication.translate('tilauscope_devices', 'The roaster may still be heating: stay beside it')
        if self._preheat:
            return title, QApplication.translate(
                'tilauscope_devices', 'TilauScope is reconnecting on its own. The preheat has stopped.')
        if self._beans_inside():
            return title, QApplication.translate(
                'tilauscope_devices', 'TilauScope is reconnecting on its own; recording goes on.')
        return title, QApplication.translate('tilauscope_devices', 'TilauScope is reconnecting on its own.')

    def _back_words(self) -> tuple[str, str]:
        burner = round(self._burner())
        title = (QApplication.translate('tilauscope_devices', 'Link back: the burner is at {0} %').format(burner)
                 if burner > 0 else QApplication.translate('tilauscope_devices', 'Link back: the burner is off'))
        return title, (QApplication.translate(
            'tilauscope_devices', 'The preheat has stopped. Start it again when you are ready.')
            if self._preheat else QApplication.translate('tilauscope_devices', 'The levers work again.'))

    def _paint_state(self) -> None:
        ground = {'WARNING': '#2B2530', 'CRITICAL': '#3A1E2A', 'SUCCESS': '#1F2D2A'}[self._token]
        colour = THEME[self._token]
        self.setStyleSheet(f"""
            #linkLost {{ background: {ground}; border: 2px solid {colour}; border-radius: 16px; }}
            QWidget {{ background: transparent; border: none; border-radius: 0; color: {THEME['TEXT']}; font-size: 15px; }}
            #linkTitle {{ color: {colour}; font-size: 20px; font-weight: 700; }}
            #linkIsOff {{ background: {colour}; color: {THEME['BG']}; border-radius: 12px; padding: 12px 22px; font-weight: 700; }}
            #linkIsOff:hover {{ background: {THEME['TEXT']}; }}
            #linkCaption {{ color: {THEME['SUBTEXT']}; font-size: 12px; }}
            #linkCount {{ color: {colour}; font-family: 'JetBrains Mono'; font-size: 26px; font-weight: 700; }}""")
        self._icon.set_token(self._token)

    def _place(self) -> None:
        curve = self.parentWidget()
        layout = self.layout()
        if curve is None or layout is None:
            return
        width = max(0, min(_MAX_WIDTH, curve.width() - 2 * _MARGIN))
        layout.activate()
        self.setGeometry((curve.width() - width) // 2, _TOP, width, max(76, layout.totalHeightForWidth(width)))

    def eventFilter(self, watched: QObject | None, event: QEvent | None) -> bool:  # noqa: N802
        if event is not None and event.type() == QEvent.Type.Resize and self.isVisible():
            self._place()
        return super().eventFilter(watched, event)
