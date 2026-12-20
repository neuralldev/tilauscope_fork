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

"""The blend label's dialog: how much of each roast went into the blend, the label
as it will print, the copies.

The shares are one bar split by handles, one segment per roast in its comparison
colour: dragging a handle moves the share between its two neighbours, so the
total is always 100 %. Any split from 1 % to 99 % is allowed.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence

from PyQt6.QtCore import QRect, QRectF, QSize, Qt, pyqtSignal
from PyQt6.QtGui import (QColor, QFont, QFontMetrics, QKeyEvent, QMouseEvent, QPainter, QPainterPath, QPaintEvent, QPen,
                         QPixmap)
from PyQt6.QtWidgets import QApplication, QDialog, QFrame, QHBoxLayout, QLabel, QPushButton, QVBoxLayout, QWidget

from tilauscope.tilauscope_types import THEME

MIN_SHARE = 1
MAX_COPIES = 50
# Quick splits, per number of roasts.
PRESETS: dict[int, tuple[tuple[int, ...], ...]] = {
    2: ((50, 50), (60, 40), (70, 30)),
    3: ((34, 33, 33), (50, 25, 25), (40, 30, 30)),
}


def even_shares(n: int) -> list[int]:
    """n shares adding up to 100, the first ones taking the rest of the division."""
    return [100 // n + (1 if i < 100 % n else 0) for i in range(n)]


def move_handle(shares: Sequence[int], handle: int, position: int) -> list[int]:
    """The shares once handle `handle` (between roast `handle` and the next) sits at
    `position` % from the left of the bar: only its two neighbours change, and each
    keeps at least MIN_SHARE."""
    out = list(shares)
    left = sum(out[:handle])
    pair = out[handle] + out[handle + 1]
    a = max(MIN_SHARE, min(pair - MIN_SHARE, int(round(position)) - left))
    out[handle], out[handle + 1] = a, pair - a
    return out


class BlendSplitBar(QWidget):
    """The bar of shares. Drag a handle, or pick one with Tab and move it with the arrows."""

    changed = pyqtSignal(list)

    _HANDLE_W = 6

    def __init__(self, names: Sequence[str], colours: Sequence[str], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._names = list(names)
        self._colours = [QColor(c) for c in colours]
        self._shares = even_shares(len(names))
        self._drag: int | None = None
        self._focus_handle = 0
        self.setMinimumSize(QSize(420, 76))
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setCursor(Qt.CursorShape.SizeHorCursor)
        self.setAccessibleName(QApplication.translate("tilauscope_beancave", "Share of each roast in the blend"))

    def shares(self) -> list[int]:
        return list(self._shares)

    def set_shares(self, shares: Sequence[int]) -> None:
        self._shares = list(shares)
        self.update()
        self.changed.emit(self.shares())

    # ── geometry ─────────────────────────────────────────────────────────────

    def _x_of(self, percent: float) -> int:
        return int(round(self.width() * percent / 100.0))

    def _handle_x(self, handle: int) -> int:
        return self._x_of(sum(self._shares[:handle + 1]))

    def _nearest_handle(self, x: int) -> int:
        return min(range(len(self._shares) - 1), key=lambda h: abs(self._handle_x(h) - x))

    # ── painting ─────────────────────────────────────────────────────────────

    def paintEvent(self, event: QPaintEvent | None) -> None:  # noqa: N802, ARG002
        try:
            p = QPainter(self)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            big, small = QFont(self.font()), QFont(self.font())
            big.setPixelSize(26)
            big.setWeight(QFont.Weight.ExtraBold)
            small.setPixelSize(13)
            small.setWeight(QFont.Weight.DemiBold)
            h = self.height()
            # Rounded ends, as the presets and the Print button
            outline = QPainterPath()
            outline.addRoundedRect(QRectF(self.rect()), 12, 12)
            p.setClipPath(outline)
            x = 0
            for i, share in enumerate(self._shares):
                right = self._x_of(sum(self._shares[:i + 1]))
                rect = QRect(x, 0, right - x, h)
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(self._colours[i % len(self._colours)])
                p.drawRect(rect)
                p.setPen(QColor(THEME['CRUST']))
                text = f"{share} %"
                inner = rect.adjusted(12, 0, -12, 0)
                align = Qt.AlignmentFlag.AlignRight if i == len(self._shares) - 1 else Qt.AlignmentFlag.AlignLeft
                if QFontMetrics(big).horizontalAdvance(text) <= inner.width():
                    p.setFont(big)
                    p.drawText(inner.adjusted(0, 10, 0, -h // 2 + 6), align | Qt.AlignmentFlag.AlignBottom, text)
                    name = QFontMetrics(small).elidedText(self._names[i], Qt.TextElideMode.ElideRight, inner.width())
                    p.setFont(small)
                    p.drawText(inner.adjusted(0, h // 2 + 4, 0, -8), align | Qt.AlignmentFlag.AlignTop, name)
                elif QFontMetrics(small).horizontalAdvance(text) <= rect.width() - 4:
                    p.setFont(small)
                    p.drawText(rect, Qt.AlignmentFlag.AlignCenter, text)
                x = right
            # the handles: white grips between the segments, the focused one outlined
            for handle in range(len(self._shares) - 1):
                hx = self._handle_x(handle)
                grip = QRect(hx - self._HANDLE_W // 2, 8, self._HANDLE_W, h - 16)
                p.setBrush(QColor(THEME['TEXT']))
                focused = self.hasFocus() and handle == self._focus_handle
                p.setPen(QPen(QColor(THEME['SAPPHIRE']), 3) if focused else QPen(QColor(THEME['CRUST']), 1))
                p.drawRoundedRect(grip, 3, 3)
            p.end()
        except Exception:  # pylint: disable=broad-except
            pass   # an exception in a virtual closes the app

    # ── input ────────────────────────────────────────────────────────────────

    def _move_to(self, handle: int, x: float) -> None:
        shares = move_handle(self._shares, handle, 100.0 * x / max(1, self.width()))
        if shares != self._shares:
            self.set_shares(shares)

    def mousePressEvent(self, event: QMouseEvent | None) -> None:  # noqa: N802
        try:
            if event is not None and len(self._shares) > 1:
                x = int(event.position().x())
                self._drag = self._focus_handle = self._nearest_handle(x)
                self._move_to(self._drag, x)
        except Exception:  # pylint: disable=broad-except
            pass

    def mouseMoveEvent(self, event: QMouseEvent | None) -> None:  # noqa: N802
        try:
            if event is not None and self._drag is not None:
                self._move_to(self._drag, event.position().x())
        except Exception:  # pylint: disable=broad-except
            pass

    def mouseReleaseEvent(self, event: QMouseEvent | None) -> None:  # noqa: N802, ARG002
        self._drag = None

    def keyPressEvent(self, event: QKeyEvent | None) -> None:  # noqa: N802
        try:
            if event is None:
                return
            key = event.key()
            if key in (Qt.Key.Key_Left, Qt.Key.Key_Right):
                step = -1 if key == Qt.Key.Key_Left else 1
                position = sum(self._shares[:self._focus_handle + 1]) + step
                shares = move_handle(self._shares, self._focus_handle, position)
                if shares != self._shares:
                    self.set_shares(shares)
                return
            if key == Qt.Key.Key_Tab and self._focus_handle < len(self._shares) - 2:
                self._focus_handle += 1
                self.update()
                return
            if key == Qt.Key.Key_Backtab and self._focus_handle > 0:
                self._focus_handle -= 1
                self.update()
                return
            super().keyPressEvent(event)
        except Exception:  # pylint: disable=broad-except
            pass

    def focusNextPrevChild(self, forward: bool) -> bool:  # noqa: N802
        # Tab walks the handles first, then leaves the bar.
        last = len(self._shares) - 2
        if (forward and self._focus_handle < last) or (not forward and self._focus_handle > 0):
            return False
        return super().focusNextPrevChild(forward)


def _pill_qss(selected: bool) -> str:
    border = THEME['MAUVE'] if selected else THEME['SURFACE2']
    background = THEME['SURFACE'] if selected else 'transparent'
    return (f"QPushButton {{ border: 1px solid {border}; background: {background}; color: {THEME['TEXT']};"
            f" border-radius: 15px; padding: 6px 14px; font-size: 13px; font-weight: 600; }}"
            f"QPushButton:hover {{ border-color: {THEME['MAUVE']}; }}")


class BlendLabelDialog(QDialog):
    """Shares, live label, copies, Print. `render(shares)` gives the label image (PIL)."""

    def __init__(self, parent: QWidget | None, names: Sequence[str], colours: Sequence[str],
                 render: Callable[[list[int]], object]) -> None:
        super().__init__(parent)
        self._render = render
        self._copies = 1
        self.setWindowTitle(QApplication.translate("tilauscope_beancave", "Blend label"))
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setWindowFlags(Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint)

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        card = QFrame()
        card.setObjectName("BlendLabelCard")
        card.setStyleSheet(f"#BlendLabelCard {{ background-color: {THEME['BG']};"
                           f" border: 2px solid {THEME['YELLOW']}; border-radius: 18px; }}")
        outer.addWidget(card)
        root = QVBoxLayout(card)
        root.setContentsMargins(26, 22, 26, 22)
        root.setSpacing(20)

        title = QLabel(QApplication.translate("tilauscope_beancave", "Your blend"))
        title.setStyleSheet(f"color: {THEME['TEXT']}; font-size: 20px; font-weight: 800;")
        root.addWidget(title)

        body = QHBoxLayout()
        body.setSpacing(26)
        left = QVBoxLayout()
        left.setSpacing(14)
        self.bar = BlendSplitBar(names, colours)
        left.addWidget(self.bar)
        presets_row = QHBoxLayout()
        presets_row.setSpacing(8)
        self._preset_buttons: list[tuple[QPushButton, tuple[int, ...]]] = []
        for preset in PRESETS.get(len(names), ()):
            button = QPushButton(" / ".join(str(v) for v in preset))
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.clicked.connect(lambda _c=False, v=preset: self.bar.set_shares(v))
            presets_row.addWidget(button)
            self._preset_buttons.append((button, preset))
        presets_row.addStretch(1)
        left.addLayout(presets_row)
        left.addStretch(1)
        body.addLayout(left, 1)

        self.preview = QLabel()
        self.preview.setFixedSize(360, 225)
        self.preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview.setStyleSheet(f"background: {THEME['SURFACE']}; border-radius: 10px;")
        body.addWidget(self.preview)
        root.addLayout(body)

        footer = QHBoxLayout()
        footer.setSpacing(10)
        stepper = QFrame()
        stepper.setStyleSheet(f"QFrame {{ background: {THEME['SURFACE']}; border-radius: 20px; }}")
        stepper.setFixedHeight(40)   # radius = half the height: a pill, as Print
        step_row = QHBoxLayout(stepper)
        step_row.setContentsMargins(4, 2, 4, 2)
        step_qss = (f"QPushButton {{ border: 0; background: transparent; color: {THEME['TEXT']};"
                    f" font-size: 18px; min-width: 32px; min-height: 32px; border-radius: 16px; }}"
                    f"QPushButton:hover {{ background: {THEME['SURFACE1']}; }}")
        less, more = QPushButton("−"), QPushButton("+")
        less.setAccessibleName(QApplication.translate("tilauscope_beancave", "One copy less"))
        more.setAccessibleName(QApplication.translate("tilauscope_beancave", "One copy more"))
        self._copies_lbl = QLabel()
        self._copies_lbl.setMinimumWidth(44)
        self._copies_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._copies_lbl.setStyleSheet(f"color: {THEME['TEXT']}; font-size: 15px; font-weight: 700;")
        for widget in (less, self._copies_lbl, more):
            if isinstance(widget, QPushButton):
                widget.setStyleSheet(step_qss)
                widget.setCursor(Qt.CursorShape.PointingHandCursor)
            step_row.addWidget(widget)
        less.clicked.connect(lambda: self._set_copies(self._copies - 1))
        more.clicked.connect(lambda: self._set_copies(self._copies + 1))
        footer.addWidget(stepper)
        footer.addStretch(1)
        cancel = QPushButton(QApplication.translate("Button", "Cancel"))
        cancel.setStyleSheet(f"QPushButton {{ border: 0; background: transparent; color: {THEME['SUBTEXT']};"
                             f" font-size: 14px; font-weight: 600; padding: 10px 16px; }}"
                             f"QPushButton:hover {{ color: {THEME['TEXT']}; }}")
        print_btn = QPushButton("🖨  " + QApplication.translate("tilauscope_beancave", "Print"))
        print_btn.setDefault(True)
        # Qt drops border-radius altogether when it exceeds half the height: the
        # height is fixed so the 19 px radius always rounds the ends.
        print_btn.setFixedHeight(38)
        print_btn.setStyleSheet(f"QPushButton {{ border: 0; background: {THEME['YELLOW']}; color: {THEME['CRUST']};"
                                f" font-size: 14px; font-weight: 700; padding: 0 22px; border-radius: 19px; }}"
                                f"QPushButton:hover {{ background: {THEME['TEXT']}; }}")
        for button in (cancel, print_btn):
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            footer.addWidget(button)
        cancel.clicked.connect(self.reject)
        print_btn.clicked.connect(self.accept)
        root.addLayout(footer)

        self.bar.changed.connect(self._refresh)
        self._set_copies(1)
        self._refresh(self.bar.shares())

    def _set_copies(self, n: int) -> None:
        self._copies = max(1, min(MAX_COPIES, n))
        self._copies_lbl.setText(f"{self._copies} ×")

    def _refresh(self, shares: list[int]) -> None:
        for button, preset in self._preset_buttons:
            button.setStyleSheet(_pill_qss(list(preset) == shares))
        try:
            from PIL.ImageQt import ImageQt  # noqa: PLC0415
            pixmap = QPixmap.fromImage(ImageQt(self._render(shares)))
            self.preview.setPixmap(pixmap.scaled(self.preview.size(), Qt.AspectRatioMode.KeepAspectRatio,
                                                 Qt.TransformationMode.SmoothTransformation))
        except Exception:  # pylint: disable=broad-except
            self.preview.clear()

    def result_choice(self) -> tuple[list[int], int]:
        return self.bar.shares(), self._copies


def ask_blend(parent: QWidget | None, names: Sequence[str], colours: Sequence[str],
              render: Callable[[list[int]], object]) -> tuple[list[int], int] | None:
    """(shares in %, copies), or None when the operator cancels."""
    dialog = BlendLabelDialog(parent, names, colours, render)
    try:
        if dialog.exec() != QDialog.DialogCode.Accepted:
            return None
        return dialog.result_choice()
    finally:
        dialog.deleteLater()
