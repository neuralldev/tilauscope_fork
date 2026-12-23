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

"""Constants, inline glyphs and small helpers shared across the BeanCave modules.

Nothing here knows about the dialog: it is read by the widgets, the workers and
every mixin, which is why it sits below all of them."""

import logging
import json
import uuid
import sys
import os
import ctypes
from collections.abc import Callable
from typing import Final, TYPE_CHECKING

if TYPE_CHECKING:
    from PyQt6.QtGui import QIcon  # pylint: disable=unused-import
import re # For sorting alog files
from pathlib import Path

import numpy

#import matplotlib.pyplot as plt




from PyQt6.QtCore import (Qt, QByteArray, QSize) # @UnusedImport @Reimport  @UnresolvedImport QT_TRANSLATE_NOOP declares strings the extractor must see when translate() is fed a variable
from PyQt6.QtGui import ( QPixmap, QPainter) # @UnusedImport @Reimport  @UnresolvedImport
from PyQt6.QtSvg import QSvgRenderer  # icônes SVG inline pour ZoomToggleButton

# Import QWebEngineView for both PyQt6 and PyQt5

from artisanlib.util import convertTemp, float2float
from tilauscope import ror
from tilaucore.beans import GreenBean, from_json
from tilauscope.tilauscope_types import (BeanCaveContainer, THEME, _IS_WINDOWS,
                                         RoastingPhase, marked, normalize_timeindex,
                                         estimate_ror_dt, COLOR_AIR, COLOR_GRAIN, dimmed)

#: The ``tilauscope`` package directory. The JSON and font resources ship beside
#: it, one level ABOVE this package, so a module under ``cave/`` must never
#: resolve them from its own ``__file__`` — it sits one directory too deep.
PKG_DIR: Final[Path] = Path(__file__).resolve().parent.parent

_logd: Final[logging.Logger] = logging.getLogger('tilau')
_log: Final[logging.Logger] = logging.getLogger(__name__)

# ── Fixed Catppuccin-Mocha palette for curve preview plots ──────────────────
# Never read from aw.qmc.palette so Artisan theme customisation cannot pollute
# TilauScope preview rendering.
#
# The probe hues are NOT chosen here: they are the ones the roasting window
# draws with, so a roast reviewed in BeanCave is the same picture as the roast
# that was driven. One hue per PROBE — the bean and its rate are one family,
# the air and its rate another — and within a family the temperature is the
# full hue while the rate wears it one step back, never mistaken for the line
# the roast is read from. Blue and peach therefore belong to the probes: the
# machine channels take the remaining hues.
_PLOT_PALETTE: Final[dict[str, str]] = {
    "background":  "#1E1E2E",   # Mocha Base
    "canvas":      "#1E1E2E",
    "bt":          COLOR_GRAIN,                      # Mocha Blue  – bean
    "et":          COLOR_AIR,                        # Mocha Peach – air
    "deltabt":     dimmed(COLOR_GRAIN, COLOR_GRAIN), # bean hue, quieter (dashed)
    "deltaet":     dimmed(COLOR_AIR, COLOR_AIR),     # air hue, quieter (dashed)
    "grid":        "#45475A",   # Mocha Surface 1
    "title":       "#CDD6F4",   # Mocha Text
    "xlabel":      "#CDD6F4",
    "ylabel":      "#CDD6F4",
    # machine sliders (Air / Drum / Airwave / Burner)
    "slider0":     "#94E2D5",   # Teal   – Air
    "slider1":     "#A6E3A1",   # Green  – Drum
    "slider2":     "#CBA6F7",   # Mauve  – Airwave
    "slider3":     "#F38BA8",   # Red    – Burner
}

# Tailles de police du Roast Viewer — centralisées pour un rendu lisible et cohérent
_FS_TITLE:  Final[int] = 13   # titre du graphe
_FS_AXIS:   Final[int] = 12   # labels d'axe (x / y)
_FS_TICK:   Final[int] = 11   # graduations
_FS_EVENT:  Final[int] = 9    # annotations d'événement (Charge / DE / FCs / Drop)
_FS_HOVER:  Final[int] = 8    # tooltips hover sur la courbe
_FS_LEGEND: Final[int] = 9    # légendes

C0_COLOR_KEY: Final[str] = "RoastColor/C0_Interception"
C_BT_COLOR_KEY: Final[str] = "RoastColor/C_BT"
C_DTR_COLOR_KEY: Final[str] = "RoastColor/C_DTR"
C_WL_COLOR_KEY: Final[str] = "RoastColor/C_WL"
DEFAULT_C0: Final[float] = 328.67
DEFAULT_C_BT: Final[float] = -1.55
DEFAULT_C_DTR: Final[float] = -0.06
DEFAULT_C_WL: Final[float] = -3.61

# Ajout de 'Process' et 'Count' à la liste des en-têtes
greencave_headers = [
            'Name', 'Farm', 'Country', 'Supplier', 'Category', 'Process', 'Crop', 'Density',
            'Humidity', 'Water activity', 'Altitude', 'Specy', 'Variety',
            'Stock', 'Flavour Notes', 'SCA score', 'Roasts','Weight',
            'Blend?', 'Ratio 1', 'Bean 2 Name', 'Ratio 2', 'Bean 3 Name', 'Ratio 3', 'Blend Notes', 'tips', 'uuid',
        ]

# Path to the JSON file
BEANCAVE_FILE_NAME: Final[str] = "beancave.json"
#: Read with or without the byte-order mark Windows writes: a library restored or
#: shared across systems opens on both. Writing keeps each system's own encoding.
CAVE_READ_ENCODING: Final[str] = "utf-8-sig"


# ─── SVG inline : expand (état normal) ───────────────────────────────────────
_SVG_EXPAND = b"""<svg width="16" height="16" viewBox="0 0 16 16" fill="none"
  xmlns="http://www.w3.org/2000/svg">
  <path d="M2 6V2H6"      stroke="#CCCCCC" stroke-width="1.5"
    stroke-linecap="round" stroke-linejoin="round"/>
  <path d="M10 2H14V6"    stroke="#CCCCCC" stroke-width="1.5"
    stroke-linecap="round" stroke-linejoin="round"/>
  <path d="M14 10V14H10"  stroke="#CCCCCC" stroke-width="1.5"
    stroke-linecap="round" stroke-linejoin="round"/>
  <path d="M6 14H2V10"    stroke="#CCCCCC" stroke-width="1.5"
    stroke-linecap="round" stroke-linejoin="round"/>
</svg>"""

# ─── SVG inline : collapse (état actif — fenêtre maximisée) ──────────────────
_SVG_COLLAPSE = b"""<svg width="16" height="16" viewBox="0 0 16 16" fill="none"
  xmlns="http://www.w3.org/2000/svg">
  <path d="M5 1V5H1"      stroke="#7EB8FA" stroke-width="1.5"
    stroke-linecap="round" stroke-linejoin="round"/>
  <path d="M11 5H15V1"    stroke="#7EB8FA" stroke-width="1.5"
    stroke-linecap="round" stroke-linejoin="round"/>
  <path d="M15 11V15H11"  stroke="#7EB8FA" stroke-width="1.5"
    stroke-linecap="round" stroke-linejoin="round"/>
  <path d="M1 11H5V15"    stroke="#7EB8FA" stroke-width="1.5"
    stroke-linecap="round" stroke-linejoin="round"/>
</svg>"""

# Glyphe « Consistance » : courbe montante entourée d'une bande (enveloppe).
_SVG_CONSISTENCY = f"""<svg width="16" height="16" viewBox="0 0 16 16" fill="none"
  xmlns="http://www.w3.org/2000/svg">
  <path d="M1 10.5 C5 7.5 9 4.5 15 1.5 L15 4.5 C9 7.5 5 10.5 1 13.5 Z"
    fill="{THEME['TEXT']}" fill-opacity="0.30"/>
  <path d="M1 12 C5 9 9 6 15 3" stroke="{THEME['TEXT']}" stroke-width="1.4"
    stroke-linecap="round" stroke-linejoin="round"/>
</svg>""".encode()

# Glyphe « Aligné » (time-warp) : deux bornes verticales + double-flèche
# horizontale = étirer/compresser le temps pour aligner les jalons.
_SVG_ALIGN = f"""<svg width="16" height="16" viewBox="0 0 16 16" fill="none"
  xmlns="http://www.w3.org/2000/svg">
  <path d="M2.5 2V14M13.5 2V14" stroke="{THEME['TEXT']}" stroke-width="1.5"
    stroke-linecap="round"/>
  <path d="M5 8H11" stroke="{THEME['TEXT']}" stroke-width="1.3" stroke-linecap="round"/>
  <path d="M5 8L7 6M5 8L7 10" stroke="{THEME['TEXT']}" stroke-width="1.3"
    stroke-linecap="round" stroke-linejoin="round"/>
  <path d="M11 8L9 6M11 8L9 10" stroke="{THEME['TEXT']}" stroke-width="1.3"
    stroke-linecap="round" stroke-linejoin="round"/>
</svg>""".encode()


def _safe_filename(text: str, fallback: str) -> str:
    """Build a filesystem-safe base name: no separator runs, no leading/trailing dash."""
    name = re.sub(r'[^\w]+', '-', text or '')
    name = re.sub(r'-{2,}', '-', name).strip('-')
    return name or fallback


def _svg_bytes_to_icon(svg_bytes: bytes, size: int = 16) -> "QIcon":
    """
    Rend un SVG (bytes) en QIcon via QSvgRenderer.
    Sans fichier disque, sans ressource .qrc — compatible macOS/Windows/Qt 6.x.
    """
    from PyQt6.QtGui import QIcon
    renderer = QSvgRenderer(QByteArray(svg_bytes))
    pixmap = QPixmap(QSize(size, size))
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    renderer.render(painter)
    painter.end()
    return QIcon(pixmap)


# Flask icon for the density-measure button (Catppuccin ACCENT)
_SVG_DENSITY = (
    f'<svg xmlns="http://www.w3.org/2000/svg" viewBox="0 0 20 20">'
    f'<path d="M8 2 v5 L4 16 a1.2 1.2 0 0 0 1.1 1.7 h9.8 A1.2 1.2 0 0 0 16 16 L12 7 V2" '
    f'fill="none" stroke="{THEME["ACCENT"]}" stroke-width="1.4" '
    f'stroke-linejoin="round" stroke-linecap="round"/>'
    f'<line x1="7" y1="2" x2="13" y2="2" stroke="{THEME["ACCENT"]}" '
    f'stroke-width="1.4" stroke-linecap="round"/>'
    f'<path d="M6.2 12 h7.6 l2 4 a1 1 0 0 1 -0.9 1.5 H5.1 A1 1 0 0 1 4.2 16 z" '
    f'fill="{THEME["ACCENT"]}" opacity="0.45"/>'
    f'</svg>'
)

def load_cave_beans() -> list:
    """Load green beans from the beancave JSON file.

    Reads the beancave directory from QSettings and returns the bean list.
    Returns an empty list if the file is missing, unreadable, or malformed.
    Replaces BeanHelper — use this wherever only the bean list is needed.
    """
    from PyQt6.QtCore import QSettings
    settings = QSettings()
    directory = settings.value('beancaveDirectory', '', str)
    if not directory:
        return []
    cave_dir  = Path(directory).expanduser()
    cave_file = cave_dir / BEANCAVE_FILE_NAME
    try:
        if not (cave_dir.exists() and cave_dir.is_dir() and os.access(str(cave_dir), os.R_OK)):
            _logd.error(f'Beancave directory not readable: {cave_dir}')
            return []
        if not (cave_file.exists() and cave_file.is_file() and os.access(str(cave_file), os.R_OK)):
            _logd.error(f'Beancave file not readable: {cave_file}')
            return []
        content = cave_file.read_text(encoding=CAVE_READ_ENCODING)
        cave = from_json(BeanCaveContainer, content)
        return cave.green_beans or []
    except json.JSONDecodeError as e:
        _logd.error(f'load_cave_beans: JSON error in beancave.json: {e}')
    except Exception as e:
        _logd.error(f'load_cave_beans: unexpected error: {e}')
    return []

def save_bean_destination(bean_uuid: str, destination: str, beancave: object | None = None) -> bool:
    """Store one coffee's destination, and nothing else of it. True once on disk."""
    return _change_bean(bean_uuid, lambda bean: setattr(bean, 'destination', destination), beancave)


def take_bean_stock(bean_uuid: str, grams: float, beancave: object | None = None) -> bool:
    """Take one batch's green weight off a coffee's stock, floored at 0. True once on disk."""
    from tilauscope.cave.lifecycle import live_beancave
    def take(bean: GreenBean) -> None:
        bean.weight_left = max(0.0, float(bean.weight_left or 0.0) - grams)
    taken = _change_bean(bean_uuid, take, beancave)
    if taken and live_beancave(beancave):
        beancave.populate_table()  # type: ignore[union-attr]  # the open form reloads the stock, else its Save gives it back
    return taken


def _change_bean(bean_uuid: str, change: Callable[[GreenBean], None], beancave: object | None) -> bool:
    """Apply `change` to one stored coffee. True once on disk.

    An open BeanCave holds the library in memory and would write it back over the
    file, so it takes the change itself. Otherwise the file is re-read here, and
    an unreadable one is left alone.
    """
    from PyQt6.QtCore import QSettings
    from tilaucore.beans import to_json
    from tilauscope.cave.lifecycle import live_beancave
    if live_beancave(beancave):
        record = getattr(beancave, 'uuidmap', {}).get(bean_uuid)
        if record is None:
            return False
        change(record)
        return bool(beancave.save_green_beans())  # type: ignore[attr-defined]
    directory = QSettings().value('beancaveDirectory', '', str)
    if not directory or not bean_uuid:
        return False
    cave_file = Path(directory).expanduser() / BEANCAVE_FILE_NAME
    encoding = 'utf-8-sig' if _IS_WINDOWS else 'utf-8'
    try:
        cave = from_json(BeanCaveContainer, cave_file.read_text(encoding=CAVE_READ_ENCODING))
        record = next((b for b in cave.green_beans or [] if b.uuid == bean_uuid), None)
        if record is None:
            return False
        change(record)
        _atomic_write_text(cave_file, to_json(cave), encoding=encoding)
        return True
    except (OSError, ValueError) as e:
        _logd.error(f'bean {bean_uuid} not changed: {e}')
        return False


def _atomic_write_text(path: Path, content: str, encoding: str) -> None:
    """Durably replace *path* without ever exposing a partially written file."""
    tmp_path = path.with_name(f'.{path.name}.{uuid.uuid4().hex}.tmp')
    try:
        with tmp_path.open('x', encoding=encoding, newline='') as tmp_file:
            tmp_file.write(content)
            tmp_file.flush()
            os.fsync(tmp_file.fileno())
        os.replace(tmp_path, path)

        # Persist the directory entry too when the platform supports fsync on
        # directories. The replace has already succeeded if this best-effort
        # durability step is unavailable (notably on Windows).
        try:
            directory_fd = os.open(path.parent, os.O_RDONLY)
            try:
                os.fsync(directory_fd)
            finally:
                os.close(directory_fd)
        except OSError:
            pass
    finally:
        try:
            tmp_path.unlink(missing_ok=True)
        except OSError:
            _logd.warning('Unable to remove temporary BeanCave file: %s', tmp_path)


def apply_mica_acrylic_effect(window):
    """Applies Mica (Win11) or Acrylic (Win10) backdrop."""
    if not _IS_WINDOWS:
        return

    hwnd = int(window.winId())
    dwmapi = ctypes.windll.dwmapi

    # 1. Enable Immersive Dark Mode for the title bar
    dark_mode = ctypes.c_int(1)
    dwmapi.DwmSetWindowAttribute(hwnd, 20, ctypes.byref(dark_mode), ctypes.sizeof(dark_mode))

    # 2. Set Backdrop Type (38 is the attribute for backdrop type)
    # 2 = Mica (Win11), 3 = Acrylic (Win10/11)
    backdrop_type = ctypes.c_int(2 if sys.getwindowsversion().build >= 22000 else 3)
    dwmapi.DwmSetWindowAttribute(hwnd, 38, ctypes.byref(backdrop_type), ctypes.sizeof(backdrop_type))


#: Parsed profiles kept in memory. The comparison view loads up to five
#: roasts and the single view holds one more, so a cap of five evicted a
#: roast on every switch between the two.
ALOG_CACHE_MAX: Final[int] = 8

#: Columns of the green-bean table holding a number, right-aligned on display.
#: Indices follow GREEN_BEAN_COLUMNS: crop, density, humidity, water activity,
#: altitude, stock left, SCA score, roast count, roasted weight.
NUMERIC_COLUMNS: Final[tuple[int, ...]] = (6, 7, 8, 9, 10, 13, 15, 16, 17)


#: (timeindex slot, key prefix) of the milestones Artisan stamps into `computed`.
_COMPUTED_MILESTONES: Final = ((1, 'DRY'), (2, 'FCs'), (3, 'FCe'), (4, 'SCs'),
                               (5, 'SCe'), (6, 'DROP'), (7, 'COOL'))
_PHASE_TIME_KEYS: Final = ('totaltime', 'dryphasetime', 'midphasetime',
                           'finishphasetime', 'coolphasetime')


def recompute_milestone_fields(profile: dict, timeindex: list) -> dict:
    """The profile's `computed` block, its milestone fields matching `timeindex`.

    Same fields and rules as Artisan's computedProfileInformation for what
    follows from the marks alone: time, ET and BT at each mark, phase lengths.
    What needs Artisan's engine (AUC, RoR, weight loss) is kept as stored. An
    unmarked milestone has no key, as in Artisan.
    """
    computed = dict(profile.get('computed') or {})
    timex = profile.get('timex') or []
    temp1 = profile.get('temp1') or []
    temp2 = profile.get('temp2') or []

    def recorded(idx: int) -> bool:
        return 0 <= idx < min(len(timex), len(temp1), len(temp2))

    def stamp(key: str, idx: int, start: float) -> None:
        computed[f'{key}_time'] = float2float(timex[idx] - start)
        computed[f'{key}_ET'] = float2float(temp1[idx])
        computed[f'{key}_BT'] = float2float(temp2[idx])

    def drop_keys(*keys: str) -> None:
        for k in keys:
            computed.pop(k, None)

    # Artisan locates an unmarked dry end itself; keep the one it found,
    # placed on the clock from the CHARGE it was measured against.
    old_ti = profile.get('timeindex') or [-1]
    old_start = timex[old_ti[0]] if old_ti[0] > -1 and recorded(old_ti[0]) else 0.0
    old_dry = computed.get('dryphasetime')
    dry_end = old_start + float(old_dry) if old_dry else None

    start = 0.0
    if timeindex[0] > -1 and recorded(timeindex[0]):
        start = timex[timeindex[0]]
        if 'CHARGE_time' in computed:   # a saved profile usually carries none
            stamp('CHARGE', timeindex[0], 0.0)
    else:
        drop_keys('CHARGE_time', 'CHARGE_ET', 'CHARGE_BT')
    tp = int(computed.get('TP_idx') or 0)
    if tp > 0 and recorded(tp):
        computed['TP_time'] = float2float(timex[tp] - start)
    for slot, key in _COMPUTED_MILESTONES:
        if timeindex[slot] > 0 and recorded(timeindex[slot]):
            stamp(key, timeindex[slot], start)
        else:
            drop_keys(f'{key}_time', f'{key}_ET', f'{key}_BT')

    dry, fcs, drop, cool = timeindex[1], timeindex[2], timeindex[6], timeindex[7]
    drop_keys(*_PHASE_TIME_KEYS)
    if fcs > 0 and drop > 0 and recorded(fcs) and recorded(drop) and timex[drop] != start:
        if dry > 0 and recorded(dry):
            dry_end = timex[dry]
        computed['totaltime'] = float2float(timex[drop] - start, 3)
        computed['finishphasetime'] = float2float(timex[drop] - timex[fcs], 3)
        if dry_end is not None:
            computed['dryphasetime'] = float2float(dry_end - start, 3)
            computed['midphasetime'] = float2float(timex[fcs] - dry_end, 3)
        if cool > 0 and recorded(cool):
            computed['coolphasetime'] = float2float(timex[cool] - timex[drop], 3)
    return computed


def set_combo_value(combo, value: object) -> None:
    """Select ``value`` in a combo, or clear the selection when it has no entry.

    ``setCurrentText`` on a non-editable combo silently does nothing when the
    text is absent from the list, so a bean with no country, or one whose
    process the list does not carry, kept showing the previously selected bean's
    answer — and the form is what the record is written back from.
    """
    text = '' if value is None else str(value)
    idx = combo.findText(text) if text else -1
    combo.setCurrentIndex(idx)


def ror_span_samples(qmc, data: dict, deltaname: str) -> int:
    """RoR differentiation span, in samples of THIS log.

    The live counter (``qmc.deltaBTsamples``) is sized for the recording
    session, not for a stored log: differentiating a 1 Hz log over it while the
    app is set to 3 s sampling collapses a 15 s span to 5 s and invents noise
    the roast never had. Both the GUI path and the loader thread size the span
    here so they cannot drift apart.
    """
    log_dt = estimate_ror_dt(data.get('timex', []))
    span = qmc.deltaETspan if deltaname == 'temp1' else qmc.deltaBTspan
    return max(1, int(round(span / log_dt)))


def recompute_profile_deltas(qmc, data: dict, deltaname: str, ds: int):
    """The RoR series for one channel of a stored profile, or None.

    A profile carries its unit under ``mode``; ``temp_unit`` only exists in the
    report dict Artisan builds for exports. Reading the missing key defaulted
    every log to Celsius and pushed an °F roast through a C→F conversion before
    differentiating it. An absent ``mode`` now means "no conversion" rather than
    a guess.
    """
    tx = numpy.array(data.get('timex', []))
    timeindex = normalize_timeindex(data.get('timeindex', []))
    rd = timeindex[RoastingPhase.CHARGE] if marked(timeindex, RoastingPhase.CHARGE) else 0
    drop = timeindex[RoastingPhase.DROP]
    unit = str(data.get('mode', '') or '')
    temp = [convertTemp(t, unit, qmc.mode) for t in data.get(deltaname, [])]

    if len(temp) > 10 and len(tx) > 10:
        # RoR computation starts 10 readings after CHARGE to skip the initial peak
        ror_start = min(rd + 10, len(tx) - 1)
        try:
            return ror.recompute_deltas(qmc, tx, ror_start, drop, None, temp)[1]  # `ds` no longer read: the window is in seconds
        except Exception:  # noqa: BLE001
            _logd.exception('stored profile RoR not computed')
    return None
