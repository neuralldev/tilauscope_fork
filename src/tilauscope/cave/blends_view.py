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

"""BeanCave › Roasts › Blends: the list of the saved blends, one blend beside it, and the
windows that taste it, rename it and choose the roasts to make it again with.

These widgets show and ask; what they ask for is done by cave.blends.BlendsMixin.
"""

from __future__ import annotations

import logging
from collections.abc import Callable, Sequence
from dataclasses import dataclass

from PyQt6.QtCore import QDate, QLocale, QModelIndex, QRect, QRectF, QSize, Qt, pyqtSignal
from PyQt6.QtGui import (QAction, QColor, QFont, QFontMetrics, QIcon, QPainter, QPainterPath, QPixmap)
from PyQt6.QtWidgets import (QAbstractItemView, QApplication, QButtonGroup, QDialog, QFrame, QHBoxLayout, QLabel,
                             QLineEdit, QListWidget, QListWidgetItem, QPlainTextEdit, QPushButton, QScrollArea,
                             QSizePolicy, QStackedWidget, QStyle, QStyledItemDelegate, QStyleOptionViewItem,
                             QVBoxLayout, QWidget)

from tilaucore.beans import Blend, BlendMade
from tilaucore.blends import NAME_MAX, Candidate, suggested_name
from tilaucore.roast_colour import get_agtron_color
from tilaucore.tasting_log import VERDICT_WORDS, flavour_notes
from tilauscope.beancave_catalogue import svg_pixmap
from tilauscope.cave.blend_dialog import NAME_QSS, QUIET_QSS, SAVE_QSS, BlendSplitBar
from tilauscope.cave.roast_list import SVG_SEARCH, RoastSearchField, fold
from tilauscope.cave.tasting_dialog import verdict_labels
from tilauscope.cave.viewer_detail import PaletteIconButton, PrinterPaletteButton, palette_group
from tilauscope.header_icons import make_icon
from tilauscope.theme_qss import apply_tilau_theme, tint
from tilauscope.tilauscope_types import THEME
from tilauscope.widgets.flow_layout import FlowLayout

_log = logging.getLogger(__name__)

SVG_BLEND = "M11.7 4.5A5 8 20 1 1 6.3 19.5A5 8 20 1 1 11.7 4.5zM17.7 4.5A5 8 20 1 1 12.3 19.5A5 8 20 1 1 17.7 4.5z"
_SVG_PRINT = "M7 9V4h10v5M7 17H5a1 1 0 0 1-1-1v-6a1 1 0 0 1 1-1h14a1 1 0 0 1 1 1v6a1 1 0 0 1-1 1h-2M7 14h10v6H7z"
_SVG_CUP = "M5 9h12v4a6 6 0 0 1-12 0zM17 10h1.5a2.5 2.5 0 0 1 0 5H17M8 3.5v2.5M11 3.5v2.5M14 3.5v2.5"
_SVG_PEN = "M5 19l1-4L16 5l3 3L9 18z"
_SVG_BIN = "M5 7h14M10 7V4h4v3M7 7l1 13h8l1-13"
_SVG_AGAIN = "M20 12a8 8 0 1 1-2.34-5.66M20 4v4h-4"


def day_text(iso: str, locale: QLocale, *, name: bool = False) -> str:
    """'12 Dec 2026', or 'Saturday 12 December 2026' with `name`; '' without a date."""
    day = QDate.fromString((iso or '')[:10], Qt.DateFormat.ISODate)
    if not day.isValid():
        return ''
    text = locale.toString(day, 'dddd d MMMM yyyy' if name else 'd MMM yyyy')
    return text[:1].upper() + text[1:]


def thumb(verdict: str) -> str:
    return VERDICT_WORDS[verdict][0] if verdict in VERDICT_WORDS else ''


def _dot(colour: str, size: int = 11) -> QPixmap:
    pixmap = QPixmap(size * 2, size * 2)
    pixmap.setDevicePixelRatio(2)
    pixmap.fill(Qt.GlobalColor.transparent)
    p = QPainter(pixmap)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor(colour))
    p.drawEllipse(0, 0, size, size)
    p.end()
    return pixmap


def _colour_text(colour: float) -> str:
    return str(round(colour)) if colour > 0 else QApplication.translate("tilauscope_beancave", "no colour")


def _label(text: str, style: str = '') -> QLabel:
    """Names and notes are typed by hand: shown as written, never read as HTML."""
    label = QLabel(text)
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setStyleSheet(f"background: transparent; border: none; {style}")
    return label


def _empty(layout: QVBoxLayout) -> None:
    while layout.count():
        item = layout.takeAt(0)
        widget = item.widget() if item is not None else None
        if widget is not None:
            widget.hide()
            widget.deleteLater()


def _roast_line(layout: QHBoxLayout, hue: str, name: str, second: str, colour: float | None, *, warn: bool = False) -> None:
    """A roast of a blend: its place in the bar, its coffee and date, its colour."""
    place = _label('')
    place.setPixmap(_dot(hue))
    layout.addWidget(place)
    texts = QVBoxLayout()
    texts.setSpacing(1)
    title = _label(name, "font-size: 13px; font-weight: 600;")
    title.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
    texts.addWidget(title)
    if second:
        texts.addWidget(_label(second, f"font-size: 12px; color: {THEME['TODAY'] if warn else THEME['SUBTEXT']};"))
    layout.addLayout(texts, 1)
    if colour is not None:
        if colour > 0:
            swatch = _label('')
            swatch.setPixmap(_dot(get_agtron_color(colour)))
            layout.addWidget(swatch)
        layout.addWidget(_label(_colour_text(colour), f"font-size: 12px; color: {THEME['SUBTEXT']};"))


# ── The list ─────────────────────────────────────────────────────────────────

class _BlendRowDelegate(QStyledItemDelegate):
    """A blend's name over its split as a thin bar, its coffees and date, its thumb."""

    ROW_H = 66

    def __init__(self, colours: Callable[[int], str], parent: QWidget) -> None:
        super().__init__(parent)
        self._colours = colours

    def sizeHint(self, option: QStyleOptionViewItem, index: QModelIndex) -> QSize:  # noqa: N802, ARG002
        return QSize(120, self.ROW_H)

    def paint(self, p: QPainter | None, option: QStyleOptionViewItem, index: QModelIndex) -> None:
        if p is None:
            return
        p.save()
        try:
            name, second, shares, said = index.data(Qt.ItemDataRole.UserRole + 1)
            p.setRenderHint(QPainter.RenderHint.Antialiasing)
            card = option.rect.adjusted(2, 2, -2, -2)
            chosen = bool(option.state & QStyle.StateFlag.State_Selected)
            if chosen or option.state & QStyle.StateFlag.State_MouseOver:
                p.setPen(QColor(THEME['ACCENT']) if chosen else Qt.PenStyle.NoPen)
                p.setBrush(QColor(137, 180, 250, 40) if chosen else QColor(THEME['SURFACE1']))
                p.drawRoundedRect(QRectF(card).adjusted(.5, .5, -.5, -.5), 8, 8)
            inner = card.adjusted(12, 8, -12, -8)
            big, small = QFont(option.font), QFont(option.font)
            big.setPixelSize(14)
            big.setWeight(QFont.Weight.DemiBold)
            small.setPixelSize(12)
            if said:
                face = QFont(option.font)
                face.setPixelSize(18)
                p.setFont(face)
                p.setPen(QColor(THEME['TEXT']))
                p.drawText(inner, Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, said)
            inner.setRight(inner.right() - 32)   # the thumb's place, tasted or not: the bars line up
            p.setFont(big)
            p.setPen(QColor(THEME['TEXT']))
            p.drawText(inner, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignTop,
                       QFontMetrics(big).elidedText(name, Qt.TextElideMode.ElideRight, inner.width()))
            p.setFont(small)
            p.setPen(QColor(THEME['SUBTEXT']))
            p.drawText(inner, Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignBottom,
                       QFontMetrics(small).elidedText(second, Qt.TextElideMode.ElideRight, inner.width()))
            strip = QRect(inner.left(), inner.top() + 23, inner.width(), 5)
            clip = QPainterPath()
            clip.addRoundedRect(QRectF(strip), 2.5, 2.5)
            p.setClipPath(clip)
            at = 0
            for i, share in enumerate(shares):
                left, right = (strip.left() + round(strip.width() * v / 100) for v in (at, at + share))
                p.fillRect(QRect(left, strip.top(), right - left - (2 if at + share < 100 else 0), strip.height()),
                           QColor(self._colours(i)))
                at += share
        except Exception:  # pylint: disable=broad-except
            _log.exception("blend row")   # an exception in a virtual closes the app
        finally:
            p.restore()


class BlendList(QWidget):
    """The saved blends, latest first, and their search."""

    chosen = pyqtSignal(str)

    def __init__(self, colours: Callable[[int], str], parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._rows: list[tuple[str, str, tuple]] = []   # uuid, folded text, what the row shows
        self._current = ''   # the blend beside the list, even while the search hides its row
        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)
        self.search = RoastSearchField()
        self.search.setPlaceholderText(QApplication.translate("tilauscope_beancave", "Search a blend, a coffee…"))
        self.search.setClearButtonEnabled(True)
        self.search.addAction(make_icon(SVG_SEARCH, THEME['SUBTEXT'], QSize(14, 14)), QLineEdit.ActionPosition.LeadingPosition)
        self.search.textChanged.connect(lambda _text: self._fill())
        layout.addWidget(self.search)
        self.view = QListWidget()
        self.view.setMouseTracking(True)
        self.view.setVerticalScrollMode(QAbstractItemView.ScrollMode.ScrollPerPixel)
        self.view.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.view.setItemDelegate(_BlendRowDelegate(colours, self.view))
        self.view.currentItemChanged.connect(self._on_current)
        self.search.move_to_list.connect(self.view.setFocus)
        layout.addWidget(self.view, 1)

    def current(self) -> str:
        return self._current

    def show_blends(self, blends: Sequence[Blend], select: str, locale: QLocale) -> None:
        """Fill the list and light `select`, else the first."""
        self._rows = []
        for blend in blends:
            if not blend.made:
                continue
            last = blend.made[0]
            coffees = [r.name for m in blend.made for r in m.roasts]
            second = ' · '.join(t for t in (suggested_name([r.name for r in last.roasts]), day_text(last.iso_date, locale)) if t)
            self._rows.append((blend.uuid, fold(' '.join([blend.name, *coffees])),
                               (blend.name, second, [r.share for r in last.roasts], thumb(last.verdict))))
        uuids = [uuid for uuid, _text, _shown in self._rows]
        self._current = select if select in uuids else uuids[0] if uuids else ''
        self._fill()

    def _fill(self) -> None:
        tokens = fold(self.search.text()).split()
        self.view.blockSignals(True)
        try:
            self.view.clear()
            for uuid, text, shown in self._rows:
                if not all(token in text for token in tokens):
                    continue
                item = QListWidgetItem()
                item.setData(Qt.ItemDataRole.UserRole, uuid)
                item.setData(Qt.ItemDataRole.UserRole + 1, shown)
                item.setData(Qt.ItemDataRole.AccessibleTextRole, f"{shown[0]}, {shown[1]}")
                self.view.addItem(item)
                if uuid == self._current:
                    self.view.setCurrentItem(item)
        finally:
            self.view.blockSignals(False)

    def _on_current(self, item: QListWidgetItem | None, _before: QListWidgetItem | None) -> None:
        if item is not None:
            self._current = str(item.data(Qt.ItemDataRole.UserRole))
            self.chosen.emit(self._current)


# ── One blend ────────────────────────────────────────────────────────────────

class _ClickCard(QPushButton):
    """A card that is one button: its labels let the click through."""

    def __init__(self, name: str, *, selected: bool = False) -> None:
        super().__init__()
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setAccessibleName(name)
        self.setAutoDefault(False)
        self.setStyleSheet(
            f"QPushButton {{ text-align: left; border: 1px solid {THEME['ACCENT'] if selected else THEME['BORDER']};"
            f" border-radius: 10px; background: {tint('ACCENT', 30) if selected else THEME['SURFACE']}; padding: 0; }}"
            f"QPushButton:hover, QPushButton:focus {{ border-color: {THEME['ACCENT']}; }}")
        self.row = QHBoxLayout(self)
        self.row.setContentsMargins(14, 9, 14, 9)
        self.row.setSpacing(10)
        # As a plain button it would keep its hint: long notes would push the label out of view, or be cut.
        policy = QSizePolicy(QSizePolicy.Policy.Preferred, QSizePolicy.Policy.Minimum)
        policy.setHeightForWidth(True)
        self.setSizePolicy(policy)

    def settle(self) -> None:
        for label in self.findChildren(QLabel):
            label.setAttribute(Qt.WidgetAttribute.WA_TransparentForMouseEvents)

    def sizeHint(self) -> QSize:  # noqa: N802
        return self.row.sizeHint()

    def minimumSizeHint(self) -> QSize:  # noqa: N802
        return self.row.minimumSize()

    def hasHeightForWidth(self) -> bool:  # noqa: N802
        return self.row.hasHeightForWidth()

    def heightForWidth(self, width: int) -> int:  # noqa: N802
        return self.row.heightForWidth(width) if self.row.hasHeightForWidth() else -1


class BlendDetail(QWidget):
    """One blend: its split, how it tasted, its roasts, its label, and each time it was made."""

    again_requested = pyqtSignal()
    made_chosen = pyqtSignal(str)
    pick_requested = pyqtSignal()

    def __init__(self, colours: Callable[[int], str], printer: PrinterPaletteButton,
                 on_print: Callable[[], object], on_taste: Callable[[], object],
                 on_rename: Callable[[], object], on_delete: Callable[[], object]) -> None:
        super().__init__()
        self._colours = colours

        def action(text: str, slot: Callable[[], object]) -> QAction:
            act = QAction(text, self)
            act.triggered.connect(lambda _checked=False: slot())
            return act

        self.print_action = action(QApplication.translate("tilauscope_beancave", "Print label"), on_print)
        self.taste_action = action(QApplication.translate("tilauscope_beancave", "Taste…"), on_taste)
        print_button = PrinterPaletteButton(self.print_action, _SVG_PRINT, QApplication.translate(
            "tilauscope_beancave", "The label of this blend, on the label printer"))
        printer.follow_me(print_button)

        pages = self._pages = QStackedWidget()
        outer = QVBoxLayout(self)
        outer.setContentsMargins(6, 0, 0, 0)
        outer.addWidget(pages)

        empty = QWidget()
        lay = QVBoxLayout(empty)
        lay.setSpacing(12)
        lay.addStretch(1)
        glyph = QLabel()
        glyph.setPixmap(svg_pixmap(SVG_BLEND, THEME['YELLOW'], 56, 1.4))
        text = _label(QApplication.translate("tilauscope_beancave", "No blend yet"), "font-size: 18px; font-weight: 600;")
        pick = QPushButton(QApplication.translate("tilauscope_beancave", "Pick 2 or 3 roasts"))
        pick.setProperty('variant', 'outline')
        pick.setCursor(Qt.CursorShape.PointingHandCursor)
        pick.clicked.connect(lambda _checked=False: self.pick_requested.emit())
        hint = _label(QApplication.translate("tilauscope_beancave", "Select the roasts together in the list, then the blend icon."),
                      f"color: {THEME['SUBTEXT']};")
        for widget in (glyph, text, hint, pick):
            lay.addWidget(widget, 0, Qt.AlignmentFlag.AlignHCenter)
        lay.addStretch(1)
        pages.addWidget(empty)

        page = QWidget()
        root = QVBoxLayout(page)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(12)
        head = QHBoxLayout()
        head.setSpacing(8)
        self.title = _label('', "font-size: 18px; font-weight: 600;")
        self.title.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.again_button = QPushButton(" " + QApplication.translate("tilauscope_beancave", "Make it again"))
        self.again_button.setIcon(QIcon(svg_pixmap(_SVG_AGAIN, THEME['ACCENT'], 16, 2.0)))
        self.again_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self.again_button.setFixedHeight(36)
        self.again_button.setStyleSheet(
            f"QPushButton {{ color: {THEME['ACCENT']}; background: {tint('ACCENT', 40)}; border: 1px solid {tint('ACCENT', 100)};"
            f" border-radius: 18px; padding: 0 16px; font-weight: 700; }} QPushButton:hover {{ background: {tint('ACCENT', 70)}; }}")
        self.again_button.clicked.connect(lambda _checked=False: self.again_requested.emit())
        head.addWidget(self.title, 1)
        head.addWidget(self.again_button)
        head.addWidget(palette_group([
            print_button,
            PaletteIconButton(self.taste_action, _SVG_CUP, QApplication.translate("tilauscope_beancave", "How this blend is in the cup")),
            PaletteIconButton(action(QApplication.translate("tilauscope_beancave", "Rename the blend"), on_rename), _SVG_PEN,
                              QApplication.translate("tilauscope_beancave", "Give it another name")),
            PaletteIconButton(action(QApplication.translate("tilauscope_beancave", "Delete the blend"), on_delete), _SVG_BIN,
                              QApplication.translate("tilauscope_beancave", "Its tastings go with it. The roasts stay.")),
        ]))
        root.addLayout(head)
        self._bar_host = QVBoxLayout()
        root.addLayout(self._bar_host)

        body = QWidget()
        lay = QVBoxLayout(body)
        lay.setContentsMargins(0, 0, 6, 0)
        lay.setSpacing(12)
        middle = QHBoxLayout()
        middle.setSpacing(12)
        left = QVBoxLayout()
        left.setSpacing(12)
        self._taste_host = QVBoxLayout()
        left.addLayout(self._taste_host)
        roasts = QFrame()
        roasts.setProperty('variant', 'card')
        self._roasts = QVBoxLayout(roasts)
        self._roasts.setContentsMargins(14, 10, 14, 10)
        self._roasts.setSpacing(10)
        left.addWidget(roasts)
        left.addStretch(1)
        middle.addLayout(left, 1)
        self.preview = QLabel()
        self.preview.setFixedSize(360, 225)
        self.preview.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.preview.setStyleSheet(f"background: {THEME['SURFACE']}; border-radius: 10px;")
        middle.addWidget(self.preview, 0, Qt.AlignmentFlag.AlignTop)
        lay.addLayout(middle)
        self.times = _label('', f"color: {THEME['SUBTEXT']}; font-weight: 600;")
        lay.addWidget(self.times)
        self._history = QVBoxLayout()
        self._history.setSpacing(6)
        lay.addLayout(self._history)
        lay.addStretch(1)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        scroll.setWidget(body)
        root.addWidget(scroll, 1)
        pages.addWidget(page)

    def show_none(self) -> None:
        self._pages.setCurrentIndex(0)

    def show_blend(self, blend: Blend, made: BlendMade, label: QPixmap | None, locale: QLocale) -> None:
        self._pages.setCurrentIndex(1)
        self.title.setText(blend.name)
        self.title.setToolTip(blend.name)
        _empty(self._bar_host)
        bar = BlendSplitBar([r.name for r in made.roasts], [self._colours(i) for i in range(len(made.roasts))], fixed=True)
        bar.set_shares([r.share for r in made.roasts])
        self._bar_host.addWidget(bar)

        _empty(self._taste_host)
        card = _ClickCard(self.taste_action.text())
        card.clicked.connect(lambda _checked=False: self.taste_action.trigger())
        if made.verdict or made.tasted_notes or made.notes:
            card.row.addWidget(_label(thumb(made.verdict), "font-size: 28px;"))
            said = QVBoxLayout()
            said.setSpacing(3)
            for text, style in ((' · '.join(made.tasted_notes), "font-size: 13px; font-weight: 600;"),
                                (made.notes, f"font-size: 13px; color: {THEME['SUBTEXT']};")):
                if text:
                    line = _label(text, style)
                    line.setWordWrap(True)
                    said.addWidget(line)
            card.row.addLayout(said, 1)
        else:
            card.row.addWidget(_label(QApplication.translate("tilauscope_beancave", "How did it taste?"), "font-size: 13px;"), 1)
            card.row.addWidget(_label(self.taste_action.text(), f"color: {THEME['ACCENT']}; font-weight: 700;"))
        card.settle()
        self._taste_host.addWidget(card)

        _empty(self._roasts)
        for i, roast in enumerate(made.roasts):
            holder = QWidget()
            row = QHBoxLayout(holder)
            row.setContentsMargins(0, 0, 0, 0)
            row.setSpacing(10)
            day = day_text(roast.roast_date, locale)
            _roast_line(row, self._colours(i), roast.name,
                        QApplication.translate("tilauscope_beancave", "Roasted {0}").format(day) if day else '', roast.colour)
            self._roasts.addWidget(holder)
        if label is None:
            self.preview.clear()
        else:
            self.preview.setPixmap(label.scaled(self.preview.size(), Qt.AspectRatioMode.KeepAspectRatio,
                                                Qt.TransformationMode.SmoothTransformation))
        self.times.setText(QApplication.translate("tilauscope_beancave", "Made once") if len(blend.made) == 1 else
                           QApplication.translate("tilauscope_beancave", "Made {0} times").format(len(blend.made)))
        _empty(self._history)
        for mix in blend.made:
            day = day_text(mix.iso_date, locale, name=True)
            line = _ClickCard(day, selected=mix is made and len(blend.made) > 1)
            line.row.addWidget(_label(day, "font-size: 13px; font-weight: 600;"), 1)
            line.row.addWidget(_label(' / '.join(str(r.share) for r in mix.roasts), f"color: {THEME['SUBTEXT']};"))
            face = _label(thumb(mix.verdict), "font-size: 17px;")
            face.setFixedWidth(28)
            line.row.addWidget(face)
            line.clicked.connect(lambda _checked=False, uuid=mix.uuid: self.made_chosen.emit(uuid))
            line.settle()
            self._history.addWidget(line)


# ── The roasts to make it again with ─────────────────────────────────────────

@dataclass
class _Pick:
    wanted: str                     # the coffee of the recipe
    choices: list[Candidate]
    roast: Candidate | None


class BlendPicks(QWidget):
    """One line per coffee with the roast proposed; a click on it lists the others."""

    changed = pyqtSignal()

    def __init__(self, wanted: Sequence[str], proposed: Sequence[Candidate | None], choices: Sequence[list[Candidate]],
                 colours: Callable[[int], str], locale: QLocale) -> None:
        super().__init__()
        self._picks = [_Pick(w, c, p) for w, p, c in zip(wanted, proposed, choices, strict=True)]
        self._colours, self._locale = colours, locale
        self._open = self._missing()
        self._layout = QVBoxLayout(self)
        self._layout.setContentsMargins(0, 0, 0, 0)
        self._layout.setSpacing(6)
        self._draw()

    def _missing(self) -> int:
        return next((i for i, pick in enumerate(self._picks) if pick.roast is None), -1)

    def complete(self) -> bool:
        return self._missing() < 0

    def names(self) -> list[str]:
        return [pick.roast.name if pick.roast is not None else pick.wanted for pick in self._picks]

    def keys(self) -> list[str]:
        return [pick.roast.key for pick in self._picks if pick.roast is not None]

    def _roasted(self, roast: Candidate) -> str:
        if roast.epoch <= 0:
            return ''
        from datetime import datetime  # noqa: PLC0415
        day = datetime.fromtimestamp(roast.epoch).date().isoformat()
        return QApplication.translate("tilauscope_beancave", "Roasted {0}").format(day_text(day, self._locale))

    def _draw(self) -> None:
        _empty(self._layout)
        for i, pick in enumerate(self._picks):
            line = _ClickCard(self.names()[i], selected=i == self._open)
            roast = pick.roast
            _roast_line(line.row, self._colours(i), self.names()[i],
                        self._roasted(roast) if roast is not None else
                        QApplication.translate("tilauscope_beancave", "No roast left. Choose another one."),
                        roast.colour if roast is not None else None, warn=roast is None)
            line.row.addWidget(_label('⌃' if i == self._open else '⌄', f"color: {THEME['SUBTEXT']};"))
            line.clicked.connect(lambda _checked=False, at=i: self._toggle(at))
            line.settle()
            self._layout.addWidget(line)
            if i == self._open:
                self._layout.addWidget(self._others(pick))

    def _others(self, pick: _Pick) -> QListWidget:
        box = QListWidget()
        box.setFixedHeight(150)
        box.setIconSize(QSize(11, 11))
        box.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        box.setTextElideMode(Qt.TextElideMode.ElideRight)
        taken = {p.roast.key for p in self._picks if p.roast is not None and p is not pick}
        for roast in pick.choices:
            if roast.key in taken:
                continue
            item = QListWidgetItem(' · '.join(t for t in (self._roasted(roast), _colour_text(roast.colour), roast.name) if t))
            item.setData(Qt.ItemDataRole.UserRole, roast)
            if roast.colour > 0:
                item.setIcon(QIcon(_dot(get_agtron_color(roast.colour))))
            box.addItem(item)
            if roast is pick.roast:
                box.setCurrentItem(item)
        box.itemClicked.connect(lambda item: self._choose(pick, item.data(Qt.ItemDataRole.UserRole)))
        return box

    def _toggle(self, at: int) -> None:
        self._open = -1 if self._open == at else at
        self._draw()

    def _choose(self, pick: _Pick, roast: Candidate) -> None:
        pick.roast = roast
        self._open = self._missing()
        self._draw()
        self.changed.emit()


# ── Taste and rename ─────────────────────────────────────────────────────────

class _BlendWindow(QDialog):
    """A rounded card with a title, its content, Cancel and Save."""

    def __init__(self, parent: QWidget | None, title: str) -> None:
        super().__init__(parent)
        apply_tilau_theme(self, ground=False)
        self.setWindowTitle(title)
        self.setMinimumWidth(500)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setWindowFlags(Qt.WindowType.Dialog | Qt.WindowType.FramelessWindowHint)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        card = QFrame()
        card.setObjectName("BlendWindowCard")
        card.setStyleSheet(f"#BlendWindowCard {{ background: {THEME['BG']}; border: 2px solid {THEME['ACCENT']}; border-radius: 14px; }}")
        outer.addWidget(card)
        root = QVBoxLayout(card)
        root.setContentsMargins(24, 20, 24, 20)
        root.setSpacing(12)
        root.addWidget(_label(title, "font-size: 18px; font-weight: 700;"))
        self.content = QVBoxLayout()
        self.content.setSpacing(10)
        root.addLayout(self.content)
        foot = QHBoxLayout()
        foot.addStretch(1)
        cancel = QPushButton(QApplication.translate("Button", "Cancel"))
        cancel.setStyleSheet(QUIET_QSS)
        cancel.setAutoDefault(False)
        cancel.clicked.connect(self.reject)
        self.save_button = QPushButton("✓  " + QApplication.translate("Message", "Save"))
        self.save_button.setFixedHeight(38)
        self.save_button.setStyleSheet(SAVE_QSS)
        self.save_button.setDefault(True)
        self.save_button.clicked.connect(self.accept)
        for button in (cancel, self.save_button):
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            foot.addWidget(button)
        root.addLayout(foot)


class BlendNameDialog(_BlendWindow):
    def __init__(self, parent: QWidget | None, name: str) -> None:
        super().__init__(parent, QApplication.translate("tilauscope_beancave", "Rename the blend"))
        self.name_edit = QLineEdit(name)
        self.name_edit.setMaxLength(NAME_MAX)
        self.name_edit.setAccessibleName(QApplication.translate("tilauscope_beancave", "Name of the blend"))
        self.name_edit.setStyleSheet(NAME_QSS)
        self.name_edit.selectAll()
        self.content.addWidget(self.name_edit)


class BlendTastingDialog(_BlendWindow):
    """How one mix was in the cup. It stays with the blend: no coffee's roast plan reads it."""

    def __init__(self, parent: QWidget | None, blend: Blend, made: BlendMade, locale: QLocale) -> None:
        super().__init__(parent, blend.name)
        self._tasted = list(made.tasted_notes)
        self.content.addWidget(_label(day_text(made.iso_date, locale, name=True), f"color: {THEME['SUBTEXT']}; font-size: 12px;"))
        self.content.addWidget(self._question(QApplication.translate("tilauscope_beancave", "Would you make it again?")))
        row = QHBoxLayout()
        self.verdicts = QButtonGroup(self)
        for key, text in verdict_labels().items():
            button = QPushButton(text)
            button.setCheckable(True)
            button.setAutoDefault(False)
            button.setCursor(Qt.CursorShape.PointingHandCursor)
            button.setProperty('key', key)
            button.setChecked(made.verdict == key)
            button.setStyleSheet(
                f"QPushButton {{ color: {THEME['SUBTEXT']}; background: transparent; border: 1px solid {THEME['BORDER']};"
                f" border-radius: 12px; padding: 10px; font-size: 13px; font-weight: 600; }}"
                f"QPushButton:checked {{ color: {THEME['TEXT']}; border-color: {THEME['SUCCESS']}; background: rgba(166,227,161,0.10); }}")
            self.verdicts.addButton(button)
            row.addWidget(button)
        self.verdicts.buttonToggled.connect(lambda *_: self._refresh_save())
        self.content.addLayout(row)
        self.content.addWidget(self._question(QApplication.translate("tilauscope_beancave", "What did you taste?")))
        host = QWidget()
        self._flow = FlowLayout(host, margin=0, spacing=6)
        self.content.addWidget(host)
        self._wheel = QPushButton("🎡 " + QApplication.translate("tilauscope_common", "Flavors"))
        self._wheel.setAutoDefault(False)
        self._wheel.setCursor(Qt.CursorShape.PointingHandCursor)
        self._wheel.setStyleSheet(f"QPushButton {{ color: {THEME['ACCENT']}; background: transparent; border: 1px solid {THEME['BORDER']};"
                                  f" border-radius: 12px; padding: 4px 12px; font-size: 12px; }}")
        self._wheel.clicked.connect(self._open_wheel)
        self._draw_notes()
        self.notes = QPlainTextEdit(made.notes)
        self.notes.setPlaceholderText(QApplication.translate("tilauscope_beancave", "Notes"))
        self.notes.setMaximumHeight(72)
        self.content.addWidget(self.notes)
        self._refresh_save()

    @staticmethod
    def _question(text: str) -> QLabel:
        return _label(text, "font-size: 13.5px; font-weight: 600;")

    def verdict(self) -> str:
        button = self.verdicts.checkedButton()
        return str(button.property('key')) if button is not None else ''

    def tasted_notes(self) -> list[str]:
        return list(self._tasted)

    def _refresh_save(self) -> None:
        self.save_button.setEnabled(bool(self.verdict()))

    def _draw_notes(self) -> None:
        while self._flow.count():
            item = self._flow.takeAt(0)
            widget = item.widget() if item is not None else None
            if widget is not None and widget is not self._wheel:
                widget.deleteLater()
        for note in self._tasted:
            self._flow.addWidget(_label(note, f"color: {THEME['TEXT']}; border: 1px solid {THEME['MAUVE']}; border-radius: 11px;"
                                              " padding: 3px 10px; font-size: 12px;"))
        self._flow.addWidget(self._wheel)

    def _open_wheel(self) -> None:
        # Reached from a click slot: an escape here would close the application.
        try:
            from tilauscope.tilau_wheel import FlavorSelectorDialog  # noqa: PLC0415
            wheel = FlavorSelectorDialog(", ".join(self._tasted), self)
            if wheel.exec():
                self._tasted = flavour_notes(wheel.get_notes())
                self._draw_notes()
        except Exception:  # noqa: BLE001  pylint: disable=broad-except
            _log.exception("blend tasting: flavour wheel failed")
