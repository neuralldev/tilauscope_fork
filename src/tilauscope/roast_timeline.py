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
# TiLau 2025

import html
import re
import threading
from pathlib import Path
from datetime import date, datetime, timedelta
from typing import Final
import logging

from PyQt6.QtGui import (QPainter, QColor, QPen, QBrush, QFont, QWheelEvent, QLinearGradient,
                         QImage, QPainterPath, QRegion)
from PyQt6.QtWidgets import (
    QVBoxLayout, QHBoxLayout, QLabel, QFrame,
    QPushButton, QGraphicsView, QGraphicsScene, QGraphicsRectItem,
    QGraphicsTextItem, QGraphicsProxyWidget, QGraphicsPathItem,
    QDialog, QApplication, QWidget, QSizePolicy,
)
from PyQt6.QtCore import (
    Qt, QTimer, QPoint, QBuffer, QByteArray, QIODevice,
    QRunnable, QThreadPool, QObject, pyqtSignal,
    QT_TRANSLATE_NOOP,   # declares strings the extractor must see when translate() is fed a variable
)

from tilauscope.tilauscope_types import THEME
from tilauscope.alogmanager import AlogMetadata
from tilaucore.rest_window import (DEGASSING_BANDS, FREEZE_HINT_DAYS,  # noqa: F401
                                   PRESSURE_REST_SHIFT_DAYS, FreezeAdvice, brew_methods,
                                   degassing_band, destination_of, freeze_advice,
                                   pack_lanes as _pack_lanes, plannable, rest_window)
from tilaucore.roast_colour import get_agtron_color, roast_agtron
from tilauscope.theme_qss import apply_tilau_theme

_log: Final[logging.Logger] = logging.getLogger(__name__)

# ── constants ──────────────────────────────────────────────────────────────────
DAY_W: Final[int] = 44          # pixels per day
ROW_H: Final[int] = 64          # height of each roast row (its card and the gap under it)
ROW_GAP: Final[int] = 8         # vertical gap between rows
HEADER_H: Final[int] = 36       # date axis height
LABEL_H: Final[int] = 18        # roast name label height above bar
BAR_H: Final[int] = 28          # bar height
CARD_GUTTER: Final[int] = 30    # the card's edge before the roast day: room for each line's filter or cup
SCENE_W_DAYS: Final[int] = 730  # total scene width in days (±1 year each side)
ORIGIN_DAY: Final[int] = 365    # index of "today" in the scene (day 0 = today-365)


# ── degassing window ───────────────────────────────────────────────────────────
def _window_geom(agtron: float, pressure: bool = False) -> tuple[int, int, int, int]:
    """Return (ready, peak, peak_end, tail_end) day-offsets for a roast's degassing
    window, from the shared core. *pressure* (espresso) applies the pressure rest
    shift, so an espresso roast's bar matches the Brew Advisor."""
    w = rest_window(agtron, 0, pressure)
    return w.ready_day, w.peak_day, w.peak_end_day, w.tail_end_day


# What a roast was roasted for, as the card names it, and the colour of its line's icon.
_METHOD_COLOUR: Final[dict[str, str]] = {"filter": "#89B4FA", "espresso": "#CBA6F7"}   # blue, mauve: as the tablet


def _method_path(method: str, x: float, top: float, size: float) -> QPainterPath:
    """The filter (funnel) or the cup, drawn in a size-square whose top-left is (x, top)."""
    k = size / 12.0
    path = QPainterPath()
    if method == "filter":
        for i, (px, py) in enumerate(((0, 1), (12, 1), (7.5, 6.5), (7.5, 10), (4.5, 11.5), (4.5, 6.5), (0, 1))):
            (path.moveTo if i == 0 else path.lineTo)(x + px * k, top + py * k)
    else:
        path.moveTo(x + 1 * k, top + 3 * k)
        path.lineTo(x + 9 * k, top + 3 * k)
        path.lineTo(x + 9 * k, top + 7 * k)
        path.quadTo(x + 9 * k, top + 11.5 * k, x + 5 * k, top + 11.5 * k)
        path.quadTo(x + 1 * k, top + 11.5 * k, x + 1 * k, top + 7 * k)
        path.closeSubpath()
        path.moveTo(x + 9 * k, top + 4.5 * k)
        path.quadTo(x + 12 * k, top + 4.5 * k, x + 12 * k, top + 6.5 * k)
        path.quadTo(x + 12 * k, top + 8.5 * k, x + 9 * k, top + 8.5 * k)
    return path


def _method_pen(method: str, width: float = 1.5) -> QPen:
    pen = QPen(QColor(_METHOD_COLOUR[method]), width)
    pen.setJoinStyle(Qt.PenJoinStyle.RoundJoin)
    pen.setCapStyle(Qt.PenCapStyle.RoundCap)
    return pen


def _method_glyph(method: str, x: float, y: float, h: float) -> QGraphicsPathItem:
    """The filter or the cup ahead of a line, stroked in its colour on no background,
    centred in an h-high line whose left edge is x."""
    size = min(h, 13.0)
    item = QGraphicsPathItem(_method_path(method, x, y + (h - size) / 2, size))
    item.setPen(_method_pen(method))
    item.setBrush(QBrush(Qt.BrushStyle.NoBrush))
    item.setZValue(6)
    return item


_METHOD_IMG: dict[str, str] = {}


def _method_img(method: str) -> str:
    """The same filter or cup as the bars, as an inline image for the card's text: both
    drawn alike, where a ☕ emoji beside a ⚙ glyph did not match (Tilau, 2026-12-05)."""
    if method not in _METHOD_IMG:
        scale, size = 3, 12   # drawn at 3x, shown at 12 px: sharp on Retina
        image = QImage(size * scale, size * scale, QImage.Format.Format_ARGB32_Premultiplied)
        image.fill(Qt.GlobalColor.transparent)
        painter = QPainter(image)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(_method_pen(method, 1.5 * scale))
        pad = 1.5 * scale / 2
        painter.drawPath(_method_path(method, pad, pad, size * scale - 2 * pad))
        painter.end()
        data = QByteArray()
        buffer = QBuffer(data)
        buffer.open(QIODevice.OpenModeFlag.WriteOnly)
        image.save(buffer, "PNG")
        _METHOD_IMG[method] = (f'<img src="data:image/png;base64,{bytes(data.toBase64()).decode()}"'
                               f' width="{size}" height="{size}" align="middle">')
    return _METHOD_IMG[method]


_DESTINATION_LABEL: Final[dict[str, str]] = {
    "filter": QT_TRANSLATE_NOOP("tilauscope_roast_review", "Filter"),
    "espresso": QT_TRANSLATE_NOOP("tilauscope_roast_review", "Espresso"),
    "omni": QT_TRANSLATE_NOOP("tilauscope_roast_review", "Omni · filter and espresso"),
}


def _freeze_hint(today_off: int, peak_end: int, tail_end: int) -> str:
    """The freezing advice for a roast *today_off* days old, or "" when none applies."""
    advice = freeze_advice(today_off, peak_end, tail_end)
    if advice is FreezeAdvice.NEXT_TIME:
        return QApplication.translate(
            "tilauscope_roast_review",
            "Flat from here. Next time, freeze what you can't drink within the window.")
    if advice is FreezeAdvice.NOW:   # past the ❄ mark: no later date to offer, freeze what is left
        return QApplication.translate(
            "tilauscope_roast_review",
            "❄ Freeze what's left now, in sealed portions.")
    if advice is None:
        return ""
    days_left = peak_end - today_off
    if days_left == 0:
        return QApplication.translate(
            "tilauscope_roast_review",
            "❄ Won't finish it today? Freeze it now in sealed portions.")
    if days_left == 1:
        return QApplication.translate(
            "tilauscope_roast_review",
            "❄ Won't finish it by tomorrow? Freeze it now in sealed portions.")
    return QApplication.translate(
        "tilauscope_roast_review",
        "❄ Won't finish it in {0} days? Freeze it now in sealed portions.").format(days_left)


# A .alog keeps its scalars at the head and its series at the tail, so the few
# fields the planning needs sit near the top — but a long field ahead of them (an
# over-escaped bean sheet) pushes them down. Read a generous window and widen to
# the whole file only when the block is not in it: reading every roast whole
# costs a quarter of a megabyte a file on a working corpus, and cutting blindly
# loses the colour and the roast date.
_HEAD_CHARS: Final[int] = 32_768


def _has_key(text: str, key: str) -> bool:
    return f"'{key}'" in text or f'"{key}"' in text


def _read_head(filepath: Path, *keys: str) -> str:
    """Head of *filepath*, extended to the whole file when none of *keys* is in it."""
    with filepath.open(encoding='utf-8', errors='replace') as fh:
        text = fh.read(_HEAD_CHARS)
        if len(text) >= _HEAD_CHARS and not any(_has_key(text, k) for k in keys):
            text += fh.read()
    return text


def _num_field(text: str, key: str) -> float:
    m = re.search(rf"['\"]{key}['\"]\s*:\s*([\d.]+)", text)
    try:
        return float(m.group(1)) if m else 0.0
    except ValueError:
        return 0.0


def _band_range(index: int) -> str:
    """Agtron bracket of a degassing band, worded as the legend states it."""
    band  = DEGASSING_BANDS[index]
    upper = DEGASSING_BANDS[index - 1].min_agtron if index else None
    if upper is None:
        return f">{band.min_agtron:g}"
    if band.min_agtron <= 0:
        return f"<{upper:g}"
    return f"{band.min_agtron:g}-{upper:g}"


def _get_agtron(filepath: Path) -> float:
    """Agtron reading of a roast, or 0.0 when there is none.

    Ground colour when it was measured, else whole — never the lighter of the
    two: that is the colour policy the whole app follows. Meters with no valid
    Agtron mapping give 0.0, same colour-family policy as brew_advisor.to_agtron."""
    try:
        text   = _read_head(filepath, 'ground_color', 'whole_color')
        scale  = re.search(r"['\"]color_system['\"]\s*:\s*['\"]([^'\"]+)['\"]", text)
        ground = _num_field(text, 'ground_color')
        whole  = _num_field(text, 'whole_color')
        return roast_agtron(ground, whole, scale.group(1) if scale else "")[0]
    except Exception:
        return 0.0


def _get_roast_epoch(filepath: Path) -> int:
    """Roast timestamp of a .alog. 0 if not found."""
    try:
        m = re.search(r"['\"]roastepoch['\"]\s*:\s*(\d+)",
                      _read_head(filepath, 'roastepoch'))
        return int(m.group(1)) if m else 0
    except Exception:
        return 0


# ── background scan worker ─────────────────────────────────────────────────────
class _ScanSignals(QObject):
    results_ready = pyqtSignal(list)
    error         = pyqtSignal(str)


class _TimelineScanWorker(QRunnable):
    """Reads Agtron from each .alog file off the main thread. Uses cache for
    metadata but falls back to a direct directory scan if the cache is stale."""

    def __init__(
        self,
        alog_directory: str,
        cache: dict[str, AlogMetadata],
        stop_event: threading.Event,
        coffee_destinations: dict[str, str] | None = None,
    ) -> None:
        super().__init__()
        self.setAutoDelete(True)
        self._directory  = Path(alog_directory)
        self._cache      = cache          # filepath_str → AlogMetadata
        self._stop       = stop_event
        self._coffee_destinations = dict(coffee_destinations or {})   # bean uuid → destination
        self.signals     = _ScanSignals()

    def run(self) -> None:
        try:
            results = self._scan()
            if not self._stop.is_set():
                self.signals.results_ready.emit(results)
        except Exception as exc:
            _log.error("TimelineScanWorker error: %s", exc)
            if not self._stop.is_set():
                self.signals.error.emit(str(exc))

    def _scan(self) -> list[dict]:
        rows: list[dict] = []

        # Ground truth: all .alog files on disk — not limited to cache snapshot
        try:
            all_files = sorted(
                self._directory.glob("*.alog"),
                key=lambda f: f.stat().st_mtime,
                reverse=True,
            )
        except Exception:
            all_files = []

        _log.debug("TimelineScanWorker: %s — %d .alog files",
                   self._directory, len(all_files))

        for fpath in all_files:
            if self._stop.is_set():
                _log.debug("TimelineScanWorker: stop requested after %d rows", len(rows))
                break
            try:
                fpath_str  = str(fpath)
                meta       = self._cache.get(fpath_str)
                if meta is not None and not plannable(meta.shared):
                    continue   # a roast of the community library: a background curve, never brewed here
                mtime      = fpath.stat().st_mtime
                # Roast date must come from the .alog roastepoch, NOT the file mtime
                # (mtime shifts on copy/sync and clusters all bars near today).
                epoch      = meta.roastepoch if (meta is not None and meta.roastepoch > 0) else _get_roast_epoch(fpath)
                roast_date = datetime.fromtimestamp(epoch if epoch > 0 else mtime).date()
                agtron     = _get_agtron(fpath)

                if meta is not None:
                    title      = meta.title or meta.filename or fpath.name
                    bean_field = meta.bean_field or ""
                else:
                    # Cache miss — use filename as title, no bean info
                    title      = fpath.stem
                    bean_field = ""

                # Brewable = colour reading (valid Agtron) AND a linked green bean
                # (uuid in the beans field). Non-brewable roasts are drawn dimmed.
                brewable = agtron > 0 and ("uuid" in bean_field.lower())

                # Collapse any run of backslashes-before-n (over-escaped beans field)
                # and real newlines into a single <br>.
                beans = re.sub(r"\\+n", "<br>", bean_field).replace("\n", "<br>")
                # What it was roasted for: recorded in the roast, else its coffee's today
                destination, destination_from = destination_of(
                    meta.destination if meta is not None else "",
                    self._coffee_destinations.get(meta.uuid, "") if meta is not None else "")
                rows.append({
                    "name":      title,
                    "filename":  fpath.name,
                    "filepath":  fpath_str,
                    "date":      roast_date,
                    "agtron":    agtron,
                    "brewable":  brewable,
                    "beans":     beans,
                    "destination":      destination,
                    "destination_from": destination_from,
                })
                _log.debug("TimelineScanWorker: added %s date=%s agtron=%.1f",
                           fpath.name, roast_date, agtron)
            except Exception as exc:
                _log.warning("TimelineScanWorker: skipped %s — %s", fpath.name, exc)
                continue

        _log.debug("TimelineScanWorker: scan complete, %d rows", len(rows))
        return rows


# ── tooltip widget (QGraphicsProxyWidget) ─────────────────────────────────────

# Bean-sheet fields the card shows, in display order. They are matched against
# the English keys written into the record, so the list must stay English; only
# what reaches the screen is translated. QT_TRANSLATE_NOOP is what puts these in
# the catalogue — the extractor cannot see a translate() call fed a variable.
_CARD_META_KEYS: tuple[str, ...] = (
    QT_TRANSLATE_NOOP("tilauscope_roast_review", "Origin"),
    QT_TRANSLATE_NOOP("tilauscope_roast_review", "Process"),
    QT_TRANSLATE_NOOP("tilauscope_roast_review", "SCA"),
    QT_TRANSLATE_NOOP("tilauscope_roast_review", "Altitude"),
    QT_TRANSLATE_NOOP("tilauscope_roast_review", "Density"),
    QT_TRANSLATE_NOOP("tilauscope_roast_review", "Water activity"),
    QT_TRANSLATE_NOOP("tilauscope_roast_review", "Flavour notes"),
)


class _ClickableFrame(QFrame):
    """A frame that reports a left click. Used for the card header, which opens
    the roast rather than merely naming it."""

    clicked = pyqtSignal()

    def mousePressEvent(self, event) -> None:
        if event.button() == Qt.MouseButton.LeftButton:
            self.clicked.emit()
            event.accept()
            return
        super().mousePressEvent(event)


class _TooltipWidget(QFrame):
    """
    Native Qt tooltip card rendered via QGraphicsProxyWidget.
    No HTML limitations — full control over colors, spacing, fonts.
    """

    # ── color constants (Catppuccin Mocha) ────────────────────────────────────
    _C_TEXT   = THEME['TEXT']   # primary — title, values
    _C_LABEL  = THEME['SUBTEXT']   # secondary — data row labels
    _C_META_K = THEME['OVERLAY2']   # tertiary — meta keys
    _C_BG     = THEME['BG']
    _C_BORDER = THEME['SURFACE1']
    _C_DIV    = THEME['BORDER']

    # status colors
    _C_IN_WIN  = THEME['SUCCESS']   # in window
    _C_NEAR    = THEME['YELLOW']   # near peak · drink soon
    _C_PAST    = THEME['WARNING']   # past window
    _C_NOT_YET = THEME['ACCENT']   # not ready yet
    _C_ACCENT  = THEME['ACCENT']

    # Emitted when the "brew this coffee" CTA is clicked; carries the .alog path.
    prepare_requested = pyqtSignal(str)
    # Emitted when the card title is clicked; carries the .alog path.
    observe_requested = pyqtSignal(str)
    pointer_entered = pyqtSignal()
    pointer_left = pyqtSignal()

    def __init__(self, parent=None):
        super().__init__(parent)
        self._filepath = ""
        self.setObjectName("TooltipCard")
        self.setStyleSheet(f"""
            QFrame#TooltipCard {{
                background: {self._C_BG};
                border: 1px solid {self._C_BORDER};
                border-radius: 10px;
            }}
        """)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self._build_layout()

    def resizeEvent(self, e) -> None:
        # Clip to the rounded shape (corners transparent, body opaque); plain
        # translucency would make the whole card see-through.
        super().resizeEvent(e)
        path = QPainterPath()
        path.addRoundedRect(0.0, 0.0, float(self.width()), float(self.height()), 10.0, 10.0)
        self.setMask(QRegion(path.toFillPolygon().toPolygon()))

    def enterEvent(self, event) -> None:
        self.pointer_entered.emit()
        super().enterEvent(event)

    def leaveEvent(self, event) -> None:
        self.pointer_left.emit()
        super().leaveEvent(event)

    def _lbl(self, text: str = "", color: str = _C_TEXT,
             size: int = 11, bold: bool = False, italic: bool = False) -> QLabel:
        w = QLabel(text)
        w.setStyleSheet(
            f"color:{color}; font-size:{size}px;"
            + ("font-weight:500;" if bold else "")
            + ("font-style:italic;" if italic else "")
            + "background:transparent; border:none; padding:0;"
        )
        return w

    def _divider(self) -> QFrame:
        line = QFrame()
        line.setFrameShape(QFrame.Shape.HLine)
        line.setFixedHeight(1)
        line.setStyleSheet(f"background:{self._C_DIV}; border:none;")
        return line

    def _build_layout(self):
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        outer.setSpacing(0)

        # ── header ────────────────────────────────────────────────────────────
        self._header = _ClickableFrame()
        self._header.setObjectName("TtHeader")
        self._header.setCursor(Qt.CursorShape.PointingHandCursor)
        self._header.setToolTip(QApplication.translate(
            "tilauscope_roast_review", "Open this roast in TilauScope"))
        self._header.clicked.connect(
            lambda: self.observe_requested.emit(self._filepath))
        self._header_lbl = self._lbl("", self._C_TEXT, 12, bold=True)
        self._header_lbl.setWordWrap(True)
        hdr_layout = QVBoxLayout(self._header)
        hdr_layout.setContentsMargins(12, 8, 12, 7)
        hdr_layout.addWidget(self._header_lbl)
        outer.addWidget(self._header)

        # ── data rows ─────────────────────────────────────────────────────────
        body = QWidget()
        self._body_layout = QVBoxLayout(body)
        self._body_layout.setContentsMargins(12, 7, 12, 0)
        self._body_layout.setSpacing(1)

        self._row_roasted = self._make_data_row(
            QApplication.translate("tilauscope_roast_review", "Roasted"), "roasted")
        self._row_agtron  = self._make_data_row(
            QApplication.translate("tilauscope_roast_review", "Agtron"), "agtron")
        self._row_peak    = self._make_data_row(
            QApplication.translate("tilauscope_roast_review", "Best day"), "peak")
        self._row_window  = self._make_data_row(
            QApplication.translate("tilauscope_roast_review", "Window"), "window")
        for row_w in (self._row_roasted, self._row_agtron, self._row_peak, self._row_window):
            self._body_layout.addWidget(row_w)

        # ── divider + status ──────────────────────────────────────────────────
        self._body_layout.addSpacing(4)
        self._body_layout.addWidget(self._divider())
        self._body_layout.addSpacing(3)

        status_row = QWidget()
        self._status_layout = QHBoxLayout(status_row)
        self._status_layout.setContentsMargins(0, 0, 0, 0)
        self._status_layout.setSpacing(6)
        self._dot = QFrame()
        self._dot.setFixedSize(7, 7)
        self._dot.setStyleSheet("border-radius:3px; background:#888;")
        self._status_lbl = self._lbl("", bold=True)
        self._status_layout.addWidget(self._dot)
        self._status_layout.addWidget(self._status_lbl)
        self._status_layout.addStretch()
        self._body_layout.addWidget(status_row)
        self._hint_lbl = self._lbl("", self._C_TEXT, 11)
        self._hint_lbl.setWordWrap(True)
        self._hint_lbl.setVisible(False)
        self._body_layout.addSpacing(3)
        self._body_layout.addWidget(self._hint_lbl)

        # ── divider + meta ────────────────────────────────────────────────────
        self._div_meta   = self._divider()
        self._meta_widget = QWidget()
        self._meta_layout = QVBoxLayout(self._meta_widget)
        self._meta_layout.setContentsMargins(0, 3, 0, 0)
        self._meta_layout.setSpacing(0)

        self._body_layout.addSpacing(3)
        self._body_layout.addWidget(self._div_meta)
        self._body_layout.addWidget(self._meta_widget)

        # ── brew hand-off CTA ─────────────────────────────────────────────────
        self._body_layout.addSpacing(8)
        self._cta = QPushButton("")
        self._cta.setCursor(Qt.CursorShape.PointingHandCursor)
        self._cta.clicked.connect(lambda: self.prepare_requested.emit(self._filepath))
        self._body_layout.addWidget(self._cta)
        self._body_layout.addSpacing(7)

        outer.addWidget(body)

    def _make_data_row(self, label_text: str, key: str) -> QWidget:
        row = QWidget()
        hl = QHBoxLayout(row)
        hl.setContentsMargins(0, 0, 0, 0)
        hl.setSpacing(4)
        lbl = self._lbl(label_text, self._C_LABEL, 11)
        val = self._lbl("", self._C_TEXT, 11, bold=True)
        # Named after the English key, not the shown label: an object name that
        # changes with the interface language is not a name.
        val.setObjectName(f"val_{key.lower()}")
        hl.addWidget(lbl)
        hl.addStretch()
        hl.addWidget(val)
        row._val_lbl = val   # type: ignore[attr-defined]
        return row

    def _set_row_value(self, row: QWidget, text: str, color: str | None = None):
        lbl = row._val_lbl   # type: ignore[attr-defined]
        lbl.setText(text)
        if color:
            lbl.setStyleSheet(
                f"color:{color}; font-size:11px; font-weight:500;"
                "background:transparent; border:none; padding:0;"
            )

    def _clear_meta(self):
        while self._meta_layout.count():
            item = self._meta_layout.takeAt(0)
            if item.widget():
                item.widget().deleteLater()

    def _add_meta_pair(self, key: str, value: str):
        row = QWidget()
        hl = QHBoxLayout(row)
        hl.setContentsMargins(0, 0, 0, 0)
        hl.setSpacing(0)
        k = self._lbl(f"{key}: ", self._C_META_K, 10, italic=True)
        v = self._lbl(value,       self._C_TEXT,   10, bold=True, italic=True)
        hl.addWidget(k)
        hl.addWidget(v)
        hl.addStretch()
        self._meta_layout.addWidget(row)

    def _rest_state(self, today_off: int, ws: int, wp: int, we: int, wt: int) -> tuple[str, str]:
        """(words, colour) of one rest window on day *today_off*."""
        if today_off < ws:
            return QApplication.translate("tilauscope_roast_review", "Not ready yet"), self._C_NOT_YET
        if today_off <= we:
            return QApplication.translate(
                "tilauscope_roast_review",
                "In window · best d+{0} · {1}d left").format(wp, we - today_off), self._C_IN_WIN
        if today_off <= wt:
            return QApplication.translate("tilauscope_roast_review", "Near peak · drink soon"), self._C_NEAR
        return QApplication.translate("tilauscope_roast_review", "Past window"), self._C_PAST

    def populate(self, data: dict, accent_color: str) -> None:
        """Fill all fields from a rect data dict."""
        # Header
        self._header.setStyleSheet(f"""
            QFrame {{
                background: {accent_color}20;
                border-bottom: 2px solid {accent_color};
                border-top-left-radius: 10px;
                border-top-right-radius: 10px;
                border-bottom-left-radius: 0px;
                border-bottom-right-radius: 0px;
            }}
        """)
        self._header_lbl.setText(data["name"])

        # Data rows
        self._set_row_value(self._row_roasted, data["date"].strftime("%d %b %Y"))
        agtron_txt = f"{data['agtron']:.1f}" if data['agtron'] > 0 else "N/A"
        self._set_row_value(self._row_agtron,  agtron_txt, accent_color)
        windows = data["windows"]   # [(method, (ready, peak, peak_end, tail_end))], filter first
        two = len(windows) > 1
        # Two windows draw their icons, which turns the labels to rich text: escape the words then.
        esc = html.escape if two else str

        def each(text_of) -> str:   # one value per way it is brewed, its icon ahead when there are two
            return "&nbsp;&nbsp;".join((f"{_method_img(m)}&nbsp;" if two else "") + esc(text_of(g)) for m, g in windows)

        self._set_row_value(self._row_peak, each(lambda g: f"d+{g[1]}"), accent_color)
        self._set_row_value(self._row_window, each(lambda g: f"d+{g[0]} → d+{g[2]}"))

        # Status — 4 states per way it is brewed, from the shared rest window.
        today_off = (date.today() - data["date"]).days   # the module's date, as the bars read it
        states = [self._rest_state(today_off, *g) for _m, g in windows]
        col = states[0][1]
        self._dot.setStyleSheet(f"border-radius:3px; background:{col}; border:none;")
        self._status_lbl.setText("<br>".join((f"{_method_img(m)}&nbsp;" if two else "") + esc(txt)
                                           for (m, _g), (txt, _c) in zip(windows, states, strict=True)))
        ws, _wp, we, wt = windows[-1][1]   # freeze by the latest window's end: espresso's for omni
        hint = _freeze_hint(today_off, we, wt) if today_off >= ws else ""
        self._hint_lbl.setText(hint)
        self._hint_lbl.setVisible(bool(hint))
        self._status_lbl.setStyleSheet(
            f"color:{col}; font-size:11px; font-weight:500;"
            "background:transparent; border:none; padding:0;"
        )

        # Brew hand-off CTA — enabled only when the advisor has what it needs.
        self._filepath = data.get("filepath", "")
        brewable = bool(data.get("brewable", False))
        if brewable:
            self._cta.setText(QApplication.translate("tilauscope_roast_review", "☕ Brew this coffee"))
            self._cta.setEnabled(True)
            self._cta.setStyleSheet(
                f"QPushButton {{ background:{self._C_ACCENT}; color:{self._C_BG};"
                f" border:none; border-radius:7px; padding:7px 10px; font-weight:700; font-size:13px; }}"
                f" QPushButton:hover {{ background:{THEME['LAVENDER']}; }}")
        else:
            self._cta.setText(QApplication.translate("tilauscope_roast_review", "Colour / bean not linked"))
            self._cta.setEnabled(False)
            self._cta.setStyleSheet(
                f"QPushButton {{ background:{self._C_DIV}; color:{self._C_META_K};"
                f" border:none; border-radius:7px; padding:7px 10px; font-size:13px; }}")

        # Meta
        self._clear_meta()
        destination = data.get("destination", "")
        if destination:
            told = QApplication.translate("tilauscope_roast_review", _DESTINATION_LABEL[destination])
            if data.get("destination_from") == "coffee":
                told = QApplication.translate(
                    "tilauscope_roast_review", "{0} (the coffee's: this roast did not record one)").format(told)
        else:
            told = QApplication.translate("tilauscope_roast_review", "Not set")
        self._add_meta_pair(QApplication.translate("tilauscope_roast_review", "Destination"), told)
        beans_raw = data.get("beans", "").replace("<br>", "\n").replace("\\n", "\n")
        meta_map: dict[str, str] = {}
        for line in beans_raw.split("\n"):
            line = line.strip()
            if ":" in line:
                k, _, v = line.partition(":")
                meta_map[k.strip()] = v.strip()
        for key in _CARD_META_KEYS:
            if key in meta_map and meta_map[key]:
                # Defensive: strip any trailing backslash / pipe / box-drawing
                # noise from over-escaped beans so the compact card stays clean.
                val = re.sub(r"[\s|｜│\\]+$", "", meta_map[key])[:50]
                if val:
                    self._add_meta_pair(
                        QApplication.translate("tilauscope_roast_review", key), val)
        has_meta = self._meta_layout.count() > 0
        self._div_meta.setVisible(has_meta)
        self._meta_widget.setVisible(has_meta)

        self.adjustSize()


# ── infinite scrollable timeline view ─────────────────────────────────────────
class _InfiniteTimelineView(QGraphicsView):
    """
    QGraphicsView with:
      - horizontal scroll only (wheel + drag)
      - click on a date label → centre that day
    """
    date_clicked = pyqtSignal(date)   # emitted when user clicks a date label

    def __init__(self, scene: QGraphicsScene, parent=None):
        super().__init__(scene, parent)
        self.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOn)
        self.setVerticalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAsNeeded)
        self.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.setDragMode(QGraphicsView.DragMode.ScrollHandDrag)
        self.setStyleSheet(
            f"background: {THEME['SURFACE']}; border-radius: 15px;"
            f" border: 1px solid {THEME['BORDER']};"
        )
        self.setMouseTracking(True)
        self.viewport().setMouseTracking(True)
        self._drag_start: QPoint | None = None

    def wheelEvent(self, event: QWheelEvent) -> None:
        # Trackpad swipes map to their axis; a plain vertical-only wheel falls
        # back to horizontal scroll (the timeline reads left-to-right).
        dx = event.angleDelta().x()
        dy = event.angleDelta().y()
        hbar = self.horizontalScrollBar()
        vbar = self.verticalScrollBar()
        if dx:
            hbar.setValue(hbar.value() - dx)
        if dy:
            if vbar.maximum() > vbar.minimum():
                vbar.setValue(vbar.value() - dy)
            else:
                hbar.setValue(hbar.value() - dy)
        event.accept()

    def scroll_to_day(self, day_index: int) -> None:
        """Centre the view on *day_index* (0 = today-ORIGIN_DAY)."""
        x_centre = day_index * DAY_W
        vp_half  = self.viewport().width() // 2
        self.horizontalScrollBar().setValue(max(0, x_centre - vp_half))


# ── main dialog ───────────────────────────────────────────────────────────────
class RoastReadyDialog(QDialog):
    """
    Brew Planning timeline dialog.
    Signature unchanged from caller in beancave.py:
        RoastReadyDialog(str(alog_directory), metadata_cache.records, parent)
    """

    # Emitted when the user clicks "brew this coffee" on a roast bar; carries the
    # .alog filepath so BeanCave can select it and open the Brew Advisor.
    brew_requested = pyqtSignal(str)
    # Emitted when the user clicks the card title; carries the .alog filepath so
    # BeanCave can load the roast in TilauScope and show it in the Roast Viewer.
    observe_requested = pyqtSignal(str)

    def __init__(
        self,
        alog_directory: str,          # kept for API compat, not used (mtime is the truth)
        alog_files: dict[str, AlogMetadata],
        parent: QWidget | None = None,
        aw: QWidget | None = None,    # ApplicationWindow — centering anchor
        coffee_destinations: dict[str, str] | None = None,   # bean uuid → its destination today
    ) -> None:
        super().__init__(None)  # No parent — avoids embedding inside BeancaveDlg on macOS
        # ground=False: the grounded base would paint the rectangle opaque and
        # square off the rounded card this window draws inside it.
        apply_tilau_theme(self, ground=False)
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint |
            Qt.WindowType.WindowStaysOnTopHint
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_DeleteOnClose)
        # Unparented → Qt treats this as a "primary" top-level window for
        # lastWindowClosed accounting; disable it so closing this sub-view
        # never fires fileQuit() while BeanCave stays open.
        self.setAttribute(Qt.WidgetAttribute.WA_QuitOnClose, False)
        self.resize(1200, 560)

        self._alog_dir   = alog_directory
        self._cache      = alog_files
        self._aw         = aw
        self._rows: list[dict] = []
        self._stop_event = threading.Event()
        self._old_pos    = QPoint()
        # A roast that recorded no destination takes its coffee's (Tilau, 2026-12-02)
        self._coffee_destinations = dict(coffee_destinations or {})
        self._hover_key: str | None = None   # filepath of the currently shown tooltip

        # tooltip — native QWidget via QGraphicsProxyWidget (added to scene after build)
        self._tooltip_widget = _TooltipWidget()
        self._tooltip_widget.prepare_requested.connect(self._on_prepare)
        self._tooltip_widget.observe_requested.connect(self._on_observe)
        self._tooltip_widget.pointer_entered.connect(self._keep_tooltip_open)
        self._tooltip_widget.pointer_left.connect(self._schedule_tooltip_hide)
        self._tooltip_proxy: QGraphicsProxyWidget | None = None
        # Let the pointer cross the small gap between a roast bar and its card.
        # If it does not enter the card, the card disappears promptly instead of
        # remaining stuck over the planning after the bar is no longer hovered.
        self._tooltip_hide_timer = QTimer(self)
        self._tooltip_hide_timer.setSingleShot(True)
        self._tooltip_hide_timer.setInterval(180)
        self._tooltip_hide_timer.timeout.connect(self._hide_tooltip)

        self._setup_ui()
        self._start_scan()
        self._center_on_screen()

    # ── lifecycle ──────────────────────────────────────────────────────────────
    def request_stop(self) -> None:
        self._stop_event.set()
        self.close()

    def closeEvent(self, event) -> None:
        self._stop_event.set()
        super().closeEvent(event)

    def _refresh_legend(self) -> None:
        """State each band's filter rest; the espresso shift is stated beside them.
        The days come from the source the bars use, so they cannot disagree."""
        for lbl, index in zip(self._legend_lbls,
                              reversed(range(len(DEGASSING_BANDS))), strict=True):
            # min_agtron floored at 1: 0 reads as "unknown colour", not as dark.
            win = rest_window(max(DEGASSING_BANDS[index].min_agtron, 1.0), 0)
            lbl.setText(QApplication.translate(
                "tilauscope_roast_review",
                "Agtron {0} · d+{1}→{2}").format(
                    _band_range(index), win.ready_day, win.peak_end_day))

    # ── brew hand-off ───────────────────────────────────────────────────────────
    def _on_prepare(self, filepath: str) -> None:
        """CTA clicked on a roast bar → ask BeanCave to open the Brew Advisor for
        this roast, then close the timeline so the advisor isn't hidden behind our
        stays-on-top window."""
        if not filepath:
            return
        self.brew_requested.emit(filepath)
        self.close()

    def _on_observe(self, filepath: str) -> None:
        """Card title clicked → ask BeanCave to load this roast in TilauScope and
        show it in the Roast Viewer, then close the timeline so the profile is
        visible behind our stays-on-top window."""
        if not filepath:
            return
        self.observe_requested.emit(filepath)
        self.close()

    # ── UI construction ────────────────────────────────────────────────────────
    def _setup_ui(self) -> None:
        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(15, 15, 15, 15)

        self._container = QFrame()
        self._container.setStyleSheet(f"""
            QFrame {{
                background-color: {THEME['BG']};
                border: 3px solid {THEME['BORDER']};
                border-radius: 20px;
            }}
        """)
        content = QVBoxLayout(self._container)
        content.setContentsMargins(25, 25, 25, 25)
        main_layout.addWidget(self._container)

        # ── header ────────────────────────────────────────────────────────────
        hdr = QHBoxLayout()
        title = QLabel(
            QApplication.translate("tilauscope_roast_review", "Brew planning - Tilauscope").upper()
        )
        title.setStyleSheet(
            "color:white; font-size:22px; font-weight:900;"
            " border:none; background:transparent;"   # a QLabel is a QFrame: the container's rule reaches it
        )
        today_btn = QPushButton(
            QApplication.translate("tilauscope_roast_review", "◎ Today")
        )
        today_btn.setFixedHeight(30)
        today_btn.clicked.connect(self._scroll_to_today)
        today_btn.setStyleSheet(f"""
            QPushButton {{
                background:{THEME['SURFACE']}; color:{THEME['ACCENT']};
                border:1px solid {THEME['ACCENT']}; border-radius:8px;
                padding:0 12px; font-size:12px;
            }}
            QPushButton:hover {{ background:{THEME['ACCENT']}; color:{THEME['BG']}; }}
        """)
        close_btn = QPushButton("✕")
        close_btn.setFixedSize(32, 32)
        close_btn.setProperty('variant', 'icon')   # fixed size: no base padding
        close_btn.clicked.connect(self.close)
        close_btn.setStyleSheet(f"""
            QPushButton {{
                background:{THEME['BORDER']}; color:{THEME['CRITICAL']};
                border-radius:16px; border:1px solid {THEME['CRITICAL']};
                font-weight:bold; font-size:14px;
            }}
            QPushButton:hover {{ background:{THEME['CRITICAL']}; color:{THEME['BG']}; }}
        """)
        hdr.addWidget(title)
        hdr.addStretch()
        hdr.addWidget(today_btn)
        hdr.addSpacing(10)
        hdr.addWidget(close_btn)
        content.addLayout(hdr)

        # ── legend ────────────────────────────────────────────────────────────
        legend_frame = QFrame()
        legend_frame.setStyleSheet(
            f"background:{THEME['SURFACE']}; border-radius:10px;"
            f" border:1px solid {THEME['BORDER']};"
        )
        leg_layout = QHBoxLayout(legend_frame)
        leg_layout.setContentsMargins(15, 8, 15, 8)
        # One entry per degassing band, darkest first. The days are stated by
        # _refresh_legend from the same window source the bars use, so the legend
        # cannot announce a rest the planning is not drawing.
        self._legend_lbls: list[QLabel] = []
        for index in reversed(range(len(DEGASSING_BANDS))):
            swatch = QFrame()
            swatch.setFixedSize(14, 14)
            swatch.setStyleSheet(
                f"background:{THEME.get(DEGASSING_BANDS[index].key,'#888')};"
                " border-radius:3px; border:none;"
            )
            lbl = QLabel()
            lbl.setStyleSheet(
                f"color:{THEME['SUBTEXT']}; font-size:11px;"
                " border:none; background:transparent;"
            )
            self._legend_lbls.append(lbl)
            leg_layout.addWidget(swatch)
            leg_layout.addWidget(lbl)
            leg_layout.addSpacing(12)
        self._refresh_legend()
        lbl_espresso = QLabel(QApplication.translate(
            "tilauscope_roast_review",
            "Espresso: {0} more days than filter · omni: both lines").format(PRESSURE_REST_SHIFT_DAYS))
        lbl_espresso.setStyleSheet(
            f"color:{THEME['SUBTEXT']}; font-size:11px;"
            " border:none; background:transparent;"
        )
        leg_layout.addWidget(lbl_espresso)
        leg_layout.addStretch()
        # Today indicator swatch
        swatch_today = QFrame()
        swatch_today.setFixedSize(14, 14)
        swatch_today.setStyleSheet(
            f"background:{THEME['TODAY']};"
            " border-radius:3px; border:none;"
        )
        lbl_today = QLabel(
            QApplication.translate("tilauscope_roast_review", "Today (dashed)")
        )
        lbl_today.setStyleSheet(
            f"color:{THEME['SUBTEXT']}; font-size:11px;"
            " border:none; background:transparent;"
        )
        lbl_freeze = QLabel(
            QApplication.translate("tilauscope_roast_review", "❄ Freeze by this day")
        )
        lbl_freeze.setStyleSheet(
            f"color:{THEME['SUBTEXT']}; font-size:11px;"
            " border:none; background:transparent;"
        )
        leg_layout.addWidget(lbl_freeze)
        leg_layout.addSpacing(12)
        leg_layout.addWidget(swatch_today)
        leg_layout.addWidget(lbl_today)
        content.addWidget(legend_frame)
        caveat = QLabel(QApplication.translate(
            "tilauscope_roast_review",
            "Windows assume an opened bag at room temperature. "
            "Frozen coffee and unopened valve bags age far more slowly."))
        caveat.setWordWrap(True)
        caveat.setStyleSheet(
            f"color:{THEME['SUBTEXT']}; font-size:11px;"
            " border:none; background:transparent;"
        )
        content.addWidget(caveat)

        # ── graphics scene + view ─────────────────────────────────────────────
        self._scene = QGraphicsScene()
        self._view  = _InfiniteTimelineView(self._scene, self._container)
        self._view.setMinimumHeight(300)
        self._view.viewport().installEventFilter(self)
        content.addWidget(self._view)

        # loading indicator (hidden once scan completes)
        self._loading_lbl = QLabel(
            QApplication.translate("tilauscope_roast_review", "⏳ Scanning roast logs…")
        )
        self._loading_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._loading_lbl.setStyleSheet(
            f"color:{THEME['SUBTEXT']}; font-size:13px;"
            " border:none; background:transparent;"
        )
        content.addWidget(self._loading_lbl)

    # ── scan ──────────────────────────────────────────────────────────────────
    def _start_scan(self) -> None:
        worker = _TimelineScanWorker(self._alog_dir, self._cache, self._stop_event,
                                     self._coffee_destinations)
        worker.signals.results_ready.connect(self._on_scan_done)
        worker.signals.error.connect(lambda msg: _log.error("Timeline scan: %s", msg))
        QThreadPool.globalInstance().start(worker)

    def _on_scan_done(self, rows: list[dict]) -> None:
        if self._stop_event.is_set():
            return
        self._rows = rows
        self._loading_lbl.hide()
        self._build_scene()
        self._scroll_to_today()

    # ── scene construction ────────────────────────────────────────────────────
    def _build_scene(self) -> None:
        self._tooltip_hide_timer.stop()
        # Detach the tooltip BEFORE clearing so scene.clear() doesn't destroy it;
        # reusing the polished widget avoids a tiny unstyled font on the first card.
        if self._tooltip_proxy is not None:
            self._scene.removeItem(self._tooltip_proxy)
        self._scene.clear()
        self._hover_key = None
        self._date_label_items: list[tuple[QGraphicsTextItem, date]] = []

        today = date.today()

        # Compute origin dynamically: oldest roast date minus 30-day margin
        if self._rows:
            oldest = min(r["date"] for r in self._rows)
            origin = oldest - timedelta(days=30)
        else:
            origin = today - timedelta(days=ORIGIN_DAY)

        # Extend scene to today + 60 days future
        total_days = (today - origin).days + 60
        # ORIGIN_DAY is now dynamic: index of "today" in scene
        today_day_idx = (today - origin).days

        scene_w = total_days * DAY_W

        # ── date axis + vertical grid ─────────────────────────────────────────
        for i in range(total_days + 1):
            curr = origin + timedelta(days=i)
            x    = i * DAY_W

            # vertical grid line
            pen = QPen(QColor(THEME["BORDER"]), 1)
            line = self._scene.addLine(x, HEADER_H, x, 9999, pen)
            line.setZValue(-1)

            # date label — show only on day-1 of each month, or every 7 days for nearby range
            days_from_today = (curr - today).days
            show_label = (curr.day == 1) or (abs(days_from_today) <= 60 and curr.weekday() == 0)
            if show_label or curr == today:
                # day without leading zero: "%-d" raises on Windows
                label_txt = f"{curr.day} {curr.strftime('%b')}" if curr.day != 1 else curr.strftime("1 %b '%y")
                txt = self._scene.addText(label_txt, QFont("JetBrains Mono", 8))
                txt.setDefaultTextColor(
                    QColor(THEME["TODAY"]) if curr == today else QColor(THEME["SUBTEXT"])
                )
                txt.setPos(x - 18, 4)
                txt.setData(0, curr)          # store date for click detection
                self._date_label_items.append((txt, curr))

        # ── today dashed vertical line ────────────────────────────────────────
        tx = today_day_idx * DAY_W
        t_pen = QPen(QColor(THEME["TODAY"]), 2, Qt.PenStyle.DashLine)
        t_line = self._scene.addLine(tx, 0, tx, 9999, t_pen)
        t_line.setZValue(10)

        # ── roast bars ────────────────────────────────────────────────────────
        # One line per way the roast is brewed, as it was roasted for: filter or
        # espresso alone, both for omni (filter above). Every window is measured
        # first, then packed in one go: the packing has to see them all (see _pack_lanes).
        geoms = [(rec, (rec["date"] - origin).days,
                  [(m, _window_geom(rec["agtron"], m == "espresso"))
                   for m in brew_methods(rec.get("destination", ""))]) for rec in self._rows]
        lanes, lane_count = _pack_lanes(   # each card, from its gutter to its last window's end
            [(off * DAY_W - CARD_GUTTER, (off + max(g[3] for _m, g in ws)) * DAY_W + 8)
             for _rec, off, ws in geoms])

        for lane_idx, (rec, day_offset, windows) in zip(lanes, geoms, strict=True):
            roast_date: date = rec["date"]
            agtron      = rec["agtron"]
            brewable    = bool(rec.get("brewable", False))
            col_key     = degassing_band(agtron).key
            col = THEME.get(col_key, THEME['OVERLAY0'])
            bar_y = HEADER_H + lane_idx * ROW_H + LABEL_H
            line_h = (BAR_H - 2) // 2   # one height per line: a filter or espresso roast is one thin line
            lines_h = len(windows) * line_h + (len(windows) - 1) * 2
            op = 1.0 if brewable else 0.4   # dim non-brewable roasts (no colour/bean)

            data = {
                "name":     rec["name"],
                "agtron":   agtron,
                "date":     roast_date,
                "beans":    rec["beans"],
                "filepath": rec.get("filepath", ""),
                "brewable": brewable,
                "col_key":  col_key,
                "destination":      rec.get("destination", ""),
                "destination_from": rec.get("destination_from", ""),
                "windows":  windows,   # [(method, (ready, peak, peak_end, tail_end))]
            }

            # the roast's card, in its colour: a stripe, then a fade (Tilau, 2026-12-02)
            card_x = day_offset * DAY_W - CARD_GUTTER - 4
            card_y = bar_y - LABEL_H - 4
            card_w = CARD_GUTTER + 4 + max(g[3] for _m, g in windows) * DAY_W + 8
            card_h = LABEL_H + lines_h + 10   # as tall as its lines: one or two
            swatch = QColor(get_agtron_color(agtron) if agtron > 0 else THEME["OVERLAY0"])
            card_path = QPainterPath()
            card_path.addRoundedRect(card_x, card_y, card_w, card_h, 8, 8)
            fade = QLinearGradient(card_x, 0.0, card_x + card_w, 0.0)
            for stop, alpha in ((0.0, 97), (0.55, 26)):
                c = QColor(swatch); c.setAlpha(alpha)
                fade.setColorAt(stop, c)
            fade.setColorAt(1.0, QColor(49, 50, 68, 140))
            card = QGraphicsPathItem(card_path)
            card.setBrush(QBrush(fade))
            card.setPen(QPen(QColor(255, 255, 255, 18), 1))
            card.setZValue(-0.5)   # above the day grid, under the bars
            card.setOpacity(op)
            card.setData(0, data)   # anywhere on the card shows the roast's card
            self._scene.addItem(card)
            stripe_path = QPainterPath()
            stripe_path.addRoundedRect(card_x, card_y, 4, card_h, 2, 2)
            stripe = QGraphicsPathItem(stripe_path)
            stripe.setBrush(QBrush(swatch))
            stripe.setPen(QPen(Qt.PenStyle.NoPen))
            stripe.setZValue(-0.4)
            stripe.setOpacity(op)
            self._scene.addItem(stripe)

            # roast name, inside its card — greyed when not brewable
            lbl = self._scene.addText(rec["name"][:32], QFont("JetBrains Mono", 8))
            lbl.setDefaultTextColor(QColor("white") if brewable else QColor(THEME["SUBTEXT"]))
            lbl.setPos(card_x + 8, card_y)
            lbl.setZValue(3)
            lbl.setOpacity(op)

            for line, (method, (ready, peak, peak_end, tail_end)) in enumerate(windows):
                y = bar_y + line * (line_h + 2)
                glyph = _method_glyph(method, day_offset * DAY_W - CARD_GUTTER + 8, y, line_h)
                glyph.setOpacity(op)
                self._scene.addItem(glyph)
                opt_x  = (day_offset + ready) * DAY_W
                opt_w  = max(1, (peak_end - ready) * DAY_W)
                tail_x = (day_offset + peak_end) * DAY_W
                tail_w = max(1, (tail_end - peak_end) * DAY_W)

                # near-peak tail (peak_end → tail_end): hatched, marks the break zone
                tail = QGraphicsRectItem(tail_x, y, tail_w, line_h)
                tail.setBrush(QBrush(QColor(col), Qt.BrushStyle.FDiagPattern))
                tail.setPen(QPen(QColor(col), 1))
                tail.setOpacity(op)
                tail.setData(0, data)
                self._scene.addItem(tail)

                # optimal window bar (ready → peak_end): luminance gradient glowing at
                # the theoretical best-drink day, fading toward both edges
                grad = QLinearGradient(opt_x, 0.0, opt_x + opt_w, 0.0)
                grad.setCoordinateMode(QLinearGradient.CoordinateMode.LogicalMode)
                faint = QColor(col); faint.setAlpha(70)
                full  = QColor(col); full.setAlpha(255)
                mid   = QColor(col); mid.setAlpha(150)
                pf = min(0.98, max(0.02, (peak - ready) / (peak_end - ready))) if peak_end > ready else 0.5
                grad.setColorAt(0.0, faint)
                grad.setColorAt(pf, full)
                grad.setColorAt(1.0, mid)
                rect = QGraphicsRectItem(opt_x, y, opt_w, line_h)
                rect.setBrush(QBrush(grad))
                rect.setPen(QPen(Qt.PenStyle.NoPen))
                rect.setOpacity(op)
                rect.setData(0, data)
                self._scene.addItem(rect)

                # peak marker — bright vertical line at the best-drink day
                peak_x = (day_offset + peak) * DAY_W
                peak_line = self._scene.addLine(peak_x, y - 3, peak_x, y + line_h + 3,
                                                QPen(QColor("white"), 2))
                peak_line.setZValue(6)
                peak_line.setOpacity(op)

                # freeze-by marker at the end of this line's own window: filter and espresso differ
                snow = QGraphicsTextItem("❄")
                snow.setDefaultTextColor(QColor("white"))
                snow.setFont(QFont(snow.font().family(), 8))
                sb = snow.boundingRect()
                snow.setPos(tail_x - sb.width() / 2, y + (line_h - sb.height()) / 2)
                snow.setZValue(7)
                snow.setOpacity(op)
                snow.setData(0, data)   # hovering the mark shows the roast's card, like the bar
                self._scene.addItem(snow)

            # roast day marker (thin dotted tick)
            tick_x = day_offset * DAY_W
            tick = self._scene.addLine(tick_x, bar_y, tick_x, bar_y + lines_h,
                                       QPen(QColor("white"), 1, Qt.PenStyle.DotLine))
            tick.setZValue(5)
            tick.setOpacity(op)

        self._today_day_idx = today_day_idx
        actual_scene_h = HEADER_H + lane_count * ROW_H + 60
        self._scene.setSceneRect(0, 0, scene_w, actual_scene_h)

        # Tooltip proxy: create once, re-attach the preserved widget on every rebuild.
        # ensurePolished() applies the stylesheet up front, before the first paint.
        if self._tooltip_proxy is None:
            self._tooltip_widget.ensurePolished()
            self._tooltip_proxy = self._scene.addWidget(self._tooltip_widget)
            self._tooltip_proxy.setZValue(100)
        else:
            self._scene.addItem(self._tooltip_proxy)
        self._tooltip_proxy.hide()

    # ── scroll helpers ────────────────────────────────────────────────────────
    def _scroll_to_today(self) -> None:
        self._view.scroll_to_day(getattr(self, "_today_day_idx", ORIGIN_DAY))

    def _scroll_to_date(self, d: date) -> None:
        # Recompute from stored today index and today date
        today = date.today()
        today_idx = getattr(self, "_today_day_idx", ORIGIN_DAY)
        delta = (d - today).days
        self._view.scroll_to_day(today_idx + delta)

    # ── tooltip lifetime ──────────────────────────────────────────────────────────────
    def _keep_tooltip_open(self) -> None:
        self._tooltip_hide_timer.stop()
        self._view.setDragMode(QGraphicsView.DragMode.NoDrag)

    def _schedule_tooltip_hide(self) -> None:
        if (self._tooltip_proxy is not None and self._tooltip_proxy.isVisible()
                and not self._tooltip_hide_timer.isActive()):
            self._tooltip_hide_timer.start()

    def _hide_tooltip(self) -> None:
        if self._tooltip_proxy is not None:
            self._tooltip_proxy.hide()
        self._hover_key = None
        self._view.setDragMode(QGraphicsView.DragMode.ScrollHandDrag)

    # ── event filter (hover tooltip + date label click) ───────────────────────
    def eventFilter(self, source, event) -> bool:
        if source is self._view.viewport():
            if event.type() == event.Type.MouseMove:
                item = self._scene.itemAt(self._view.mapToScene(event.pos()), self._view.transform())

                # Over the tooltip itself → freeze panning so its CTA button is
                # clickable, and keep the card shown.
                if self._tooltip_proxy is not None and item is self._tooltip_proxy:
                    self._keep_tooltip_open()
                    self._view.viewport().unsetCursor()
                    return False

                self._view.setDragMode(QGraphicsView.DragMode.ScrollHandDrag)

                # A bar, or the ❄ mark sitting on it: both carry the roast's data.
                if isinstance(item, (QGraphicsRectItem, QGraphicsTextItem)) and isinstance(item.data(0), dict):
                    data = item.data(0)
                    if isinstance(data, dict) and self._tooltip_proxy is not None:
                        self._tooltip_hide_timer.stop()
                        key = data.get("filepath") or data.get("name")
                        # Only (re)place the card when moving onto a DIFFERENT roast,
                        # so it stays put while the cursor travels to the CTA.
                        if key != self._hover_key:
                            self._hover_key = key
                            col_hex = THEME.get(data.get("col_key", "MED_ROAST"), THEME['OVERLAY0'])
                            self._tooltip_widget.populate(data, col_hex)
                            cursor_scene = self._view.mapToScene(event.pos())
                            self._tooltip_proxy.setPos(cursor_scene.x() + 16, cursor_scene.y() + 16)
                            self._tooltip_proxy.show()
                        return True

                if isinstance(item, QGraphicsTextItem) and isinstance(item.data(0), date):
                    self._schedule_tooltip_hide()
                    self._view.viewport().setCursor(Qt.CursorShape.PointingHandCursor)
                    return False

                # Empty space / markers: dismiss shortly. The delay is cancelled
                # by _TooltipWidget.enterEvent so its CTA remains reachable.
                self._schedule_tooltip_hide()
                self._view.viewport().unsetCursor()

            elif event.type() == event.Type.Leave:
                self._schedule_tooltip_hide()

            elif event.type() == event.Type.MouseButtonPress:
                item = self._scene.itemAt(self._view.mapToScene(event.pos()), self._view.transform())
                if isinstance(item, QGraphicsTextItem):
                    d_val = item.data(0)
                    if isinstance(d_val, date):
                        self._scroll_to_date(d_val)
                        return True

        return super().eventFilter(source, event)

    # ── drag to move dialog ───────────────────────────────────────────────────
    def mousePressEvent(self, event) -> None:
        self._old_pos = event.globalPosition().toPoint()

    def mouseMoveEvent(self, event) -> None:
        delta = event.globalPosition().toPoint() - self._old_pos
        self.move(self.x() + delta.x(), self.y() + delta.y())
        self._old_pos = event.globalPosition().toPoint()

    def _center_on_screen(self) -> None:
        # Priority: aw (Artisan main window) > parent top-level > screen
        anchor = self._aw
        if anchor is None:
            p = self.parentWidget()
            anchor = p.window() if p is not None else None

        if anchor is not None:
            # mapToGlobal is the only reliable way on macOS with native/non-native mixing
            top_left = anchor.mapToGlobal(QPoint(0, 0))
            w, h = anchor.width(), anchor.height()
            self.move(
                top_left.x() + (w - self.width())  // 2,
                top_left.y() + (h - self.height()) // 2,
            )
        else:
            geo = self.screen().availableGeometry()
            self.move(
                geo.x() + (geo.width()  - self.width())  // 2,
                geo.y() + (geo.height() - self.height()) // 2,
            )
