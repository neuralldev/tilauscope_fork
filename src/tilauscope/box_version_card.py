# SPDX-License-Identifier: AGPL-3.0-or-later
# Copyright (c) 2026 Tilau
# This file is part of TilauScope.

"""The box of the roaster is too old for some roasters: said on the curve, before CHARGE only.

Validated mockup 2026-12-25 (wiki/SkywalkerV1-Box-Spec.md). Nothing is ever blocked: the
card takes no focus, and the operator can put it off until the next launch, or for good
for this version of the box.
"""

from __future__ import annotations

import logging
from typing import Any, Final

from PyQt6.QtCore import QEvent, QObject, QRectF, QSettings, QSize, Qt, QUrl
from PyQt6.QtGui import QColor, QDesktopServices, QPainter, QPen
from PyQt6.QtWidgets import QApplication, QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from tilaucore.box_version import HELP_URL, box_number, box_outdated
from tilauscope.roasters import roast_context_for
from tilauscope.tilauscope_types import THEME

_log: Final[logging.Logger] = logging.getLogger(__name__)

_ACCEPTED_KEY: Final[str] = 'tilauscope/box_version_accepted'   # the version the operator keeps as it is
_WIDTH: Final[int] = 380
_MARGIN: Final[int] = 18


def box_state(aw: Any, text: str) -> tuple[str, str]:
    """(the box's version, the version it needs); the second is '' when there is nothing to say."""
    number = box_number(text)
    minimum = getattr(roast_context_for(aw), 'box_min_version', None)
    if not box_outdated(number, minimum) or QSettings().value(_ACCEPTED_KEY, '', type=str) == number:
        return number, ''
    return number, str(minimum)


def open_box_help() -> None:
    QDesktopServices.openUrl(QUrl(HELP_URL))


class _Picture(QWidget):
    """The box, its pins and its cable; or the arrow from one version to the next."""

    def __init__(self, arrow: bool = False) -> None:
        super().__init__()
        self._arrow = arrow
        self.setFixedSize(QSize(28, 16) if arrow else QSize(58, 44))

    def paintEvent(self, _event: Any) -> None:  # noqa: N802
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(QPen(QColor(THEME['SUBTEXT' if self._arrow else 'WARNING']), 2, Qt.PenStyle.SolidLine,
                            Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
        if self._arrow:
            lines = ((2, 8, 25, 8), (19, 2, 25, 8), (25, 8, 19, 14))
        else:
            painter.drawRoundedRect(QRectF(8, 8, 34, 28), 5, 5)
            painter.drawRoundedRect(QRectF(18, 16, 14, 12), 2, 2)
            lines = (*((x, 8, x, 3) for x in (15, 25, 35)), *((x, 41, x, 36) for x in (15, 25, 35)), (42, 22, 54, 22))
        for line in lines:
            painter.drawLine(*line)
        painter.end()


class BoxVersionCard(QFrame):
    """The card in the top right corner of the curve."""

    def __init__(self, curve: QWidget) -> None:
        super().__init__(curve)
        self._later = False   # until TilauScope is opened again
        self._version = ''
        self.setObjectName('boxCard')
        self.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        self.setFixedWidth(_WIDTH)
        self.setStyleSheet(f"""
            #boxCard {{ background: #2B2530; border: 1px solid {THEME['WARNING']}; border-radius: 14px; }}
            QWidget {{ background: transparent; border: none; border-radius: 0; color: {THEME['TEXT']}; font-size: 14px; }}
            QPushButton {{ border-radius: 10px; padding: 8px 14px; font-weight: 600; }}
            #boxHow {{ background: {THEME['ACCENT']}; color: {THEME['BG']}; font-weight: 700; }}
            #boxHow:hover {{ background: {THEME['TEXT']}; }}
            #boxLater {{ border: 1px solid {THEME['SURFACE2']}; }}
            #boxNever {{ color: {THEME['SUBTEXT']}; font-weight: 400; padding: 8px 6px; }}
            #boxLater:hover, #boxNever:hover {{ background: {THEME['SURFACE1']}; }}""")
        root = QVBoxLayout(self)
        root.setContentsMargins(18, 16, 18, 16)
        root.setSpacing(12)
        title = QLabel(QApplication.translate('tilauscope_devices', 'Update the box on your roaster'))
        title.setWordWrap(True)
        title.setStyleSheet('font-size: 16px; font-weight: 700;')
        root.addWidget(title)

        versions = QHBoxLayout()
        versions.setSpacing(16)
        versions.addWidget(_Picture())
        self._yours = self._number(versions, QApplication.translate('tilauscope_devices', 'Your box'), 'WARNING')
        versions.addWidget(_Picture(arrow=True))
        self._needed = self._number(versions, QApplication.translate('tilauscope_devices', 'Needed'), 'SUCCESS')
        versions.addStretch(1)
        root.addLayout(versions)

        why = QLabel(QApplication.translate(
            'tilauscope_devices', 'On newer Skywalker V1 roasters, this version can make the heat cut out.'))
        why.setWordWrap(True)
        root.addWidget(why)

        buttons = QHBoxLayout()
        buttons.setSpacing(8)
        for name, text, action in (
                ('boxHow', QApplication.translate('tilauscope_devices', 'See how'), open_box_help),
                ('boxLater', QApplication.translate('tilauscope_devices', 'Later'), self._put_off),
                ('boxNever', QApplication.translate('tilauscope_devices', "Don't show again"), self._accept)):
            button = QPushButton(text)
            button.setObjectName(name)
            button.setFocusPolicy(Qt.FocusPolicy.NoFocus)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.clicked.connect(action)
            buttons.addWidget(button)
        buttons.addStretch(1)
        root.addLayout(buttons)
        self.hide()
        curve.installEventFilter(self)

    @staticmethod
    def _number(row: QHBoxLayout, caption: str, token: str) -> QLabel:
        column = QVBoxLayout()
        column.setSpacing(0)
        head = QLabel(caption)
        head.setStyleSheet(f"color: {THEME['SUBTEXT']}; font-size: 13px;")
        value = QLabel()
        value.setStyleSheet(f"color: {THEME[token]}; font-size: 24px; font-weight: 700;")
        column.addWidget(head)
        column.addWidget(value)
        row.addLayout(column)
        return value

    def show_for(self, version: str, needed: str) -> None:
        if self._later or not needed:
            self.hide()
            return
        self._version = version
        self._yours.setText(version)
        self._needed.setText(needed)
        self.adjustSize()
        self._place()
        self.show()
        self.raise_()

    def _place(self) -> None:
        curve = self.parentWidget()
        if curve is not None:
            self.move(max(0, curve.width() - self.width() - _MARGIN), _MARGIN)

    def eventFilter(self, watched: QObject | None, event: QEvent | None) -> bool:  # noqa: N802
        if event is not None and event.type() == QEvent.Type.Resize and self.isVisible():
            self._place()
        return super().eventFilter(watched, event)

    def _put_off(self) -> None:
        self._later = True
        self.hide()

    def _accept(self) -> None:
        QSettings().setValue(_ACCEPTED_KEY, self._version)
        _log.info('box version %s kept by the operator', self._version)
        self.hide()
