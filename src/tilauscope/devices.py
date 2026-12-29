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
# -*- coding: utf-8 -*-


import os
import re
import logging
from pathlib import Path
from types import SimpleNamespace
from typing import Final, TYPE_CHECKING

if TYPE_CHECKING:
    from artisanlib.main import ApplicationWindow  # noqa: F401
    from tilauscope.tilauscope_types import MQTTSensorConfig  # noqa: F401
    from tilauscope.mqttbridge import MQTTConfig  # noqa: F401

_log:  Final[logging.Logger] = logging.getLogger(__name__)

#: The devices BeanCave alone connects when it starts (cave.lifecycle._start_ble_scanner);
#: the scale is not one of them, its manager takes a new one at once.
_CAVE_DEVICES: Final[tuple[str, ...]] = ('bleTilauScopeDeviceName', 'bleRoastSeeDeviceName',
                                         'bleRoastSeeAGDeviceName', 'bleNiimbotDeviceName')


# A real BLE identifier — macOS: Core Bluetooth UUID; Windows: MAC address.
_BLE_ID_PATTERN: Final[re.Pattern[str]] = re.compile(
    r'^([0-9a-fA-F]{8}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{4}-[0-9a-fA-F]{12}'
    r'|([0-9a-fA-F]{2}:){5}[0-9a-fA-F]{2})$')


def _niimbot_id(text: str) -> str | None:
    """The printer address held by the Niimbot combo text, or None."""
    m = re.search(r'\(([^)]+)\)', text)
    candidate = m.group(1) if m else text
    return candidate if _BLE_ID_PATTERN.match(candidate) else None
_logd: Final[logging.Logger] = logging.getLogger("tilau")

from PyQt6.QtCore    import Qt, pyqtSlot, QSettings, QSize, QStandardPaths, QTimer
from PyQt6.QtWidgets import (
    QApplication, QWidget, QCheckBox, QVBoxLayout, QHBoxLayout,
    QLabel, QLineEdit, QFormLayout, QPushButton, QSpinBox, QTabWidget,
    QComboBox, QGridLayout, QDialog, QGroupBox,
    QTableWidget, QTableWidgetItem, QMessageBox, QHeaderView, QDoubleSpinBox,
    QFrame, QSizeGrip, QListView, QSizePolicy, QStyledItemDelegate,
    QFileDialog, QStackedWidget, QButtonGroup, QToolButton,
)
from PyQt6.QtGui import QCursor, QPalette, QColor, QIcon, QPixmap
from PyQt6 import sip

from tilauscope import auto_marks
from tilaucore.milestones import CHARGE_MIN_BT, DROP_FALL_C, DROP_MIN_BT
from tilauscope.roasters import roast_context_for
from tilauscope.config_controls_tab import ControlsTab
from tilauscope.drop_door_status import DropDoorStatus
from tilauscope.energy_model import HEATER_FROM_ARTISAN, HEATER_FROM_CONFIG, ROASTER, SOURCE_CURVE, SOURCE_RATED
from tilauscope.energy_tap import (SETTING_EXTRACTOR_ON_ROASTER_METER, heater_estimate, resolve_sensors,
                                   set_heater_power)
from tilauscope.theme_qss import base_qss, style_combo_popup, tooltip_qss
from tilauscope.tilauscope_types import (THEME, duplicate_names, literal_ampersand, name_key,
                                         no_enter_default, resolve_crack_channel,
                                         resolve_fc_window, show_styled_message,
                                         TilauProgress, CURRENCIES, currency_code)
# Shared with the Devices window (device_setup/dialog.py): one look for both.
from tilauscope.widgets.config_parts import (
    QCollapsibleWidget,
    close_button as _close_button,
    config_card as _config_card,
    config_dialog_qss as _local_style,
    config_tabs_qss as _tabs_style,
    dialog_title as _dialog_title,
    field_label as _field_label,
    scrollable as _scrollable,
    section_label as _section_label,
    separator as _separator,
    styled_combo_view as _styled_combo_view,
    trash_button_qss as _btn_trash,
)


# ─────────────────────────────────────────────────────────────────────────────
# Stylesheet helpers  (local — mirrors roast_properties pattern)
# ─────────────────────────────────────────────────────────────────────────────

_SCAN_BTN_W: Final[int] = 90   # fixed width — status pill column


def _table_spinbox_style() -> str:
    """Explicit style for QDoubleSpinBox/QSpinBox used as QTableWidget cell widgets.
    Overrides Qt's platform selection highlight that makes text unreadable on focus."""
    return f"""
        QDoubleSpinBox, QSpinBox {{
            background-color: {THEME['SURFACE']};
            color: {THEME['TEXT']};
            border: 1px solid {THEME['BORDER']};
            border-radius: 4px;
            padding: 3px 6px;
            font-family: 'JetBrains Mono';
            font-size: 12px;
            selection-background-color: {THEME['ACCENT']};
            selection-color: {THEME['BG']};
        }}
        QDoubleSpinBox:focus, QSpinBox:focus {{
            border: 1px solid {THEME['ACCENT']};
            background-color: {THEME['BG']};
            color: {THEME['TEXT']};
        }}
        QDoubleSpinBox::up-button, QSpinBox::up-button,
        QDoubleSpinBox::down-button, QSpinBox::down-button {{
            width: 16px;
            border: none;
            background: transparent;
        }}
    """ + tooltip_qss()


# Standard broker ports; the TLS switch moves between the two as long as the
# user has not typed a port of their own.
_MQTT_PORT_PLAIN: Final[int] = 1883
_MQTT_PORT_TLS: Final[int] = 8883

# Width of the broker spin boxes: enough for five digits, a unit suffix and the
# arrows with the dialog padding — the rest of the row belongs to its label.
_MQTT_SPIN_W: Final[int] = 96

# Indicator (16 px) plus its spacing (8 px) plus a margin, added to the measured
# text width to give a check box the room its label needs.
_CHECKBOX_EXTRA_W: Final[int] = 34


# MQTT sensor units: stored code -> label shown in the table. "" means the
# reading is not a temperature and is recorded exactly as published; "W" is a
# power reading, recorded as published and used by the energy view.
_MQTT_SENSOR_UNITS: Final[tuple[tuple[str, str], ...]] = (
    ("",  "—"),
    ("C", "°C"),
    ("F", "°F"),
    ("W", "W"),
)


def _cell_editor_style() -> str:
    """Explicit style for the inline cell editor of an editable QTableWidget."""
    return f"""
        QLineEdit {{
            background-color: {THEME['BG']};
            color: {THEME['TEXT']};
            border: 1px solid {THEME['ACCENT']};
            border-radius: 3px;
            padding: 1px 3px;
            font-size: 12px;
            selection-background-color: {THEME['ACCENT']};
            selection-color: {THEME['BG']};
        }}
    """


class OpaqueCellDelegate(QStyledItemDelegate):
    """Editable table cells with an editor that actually hides the cell.

    Qt builds its own QLineEdit subclass for the default editor and leaves it
    translucent under our dialog stylesheet, so the cell text stayed visible
    through the editor while typing. Building the editor here lets us make it
    opaque (autoFillBackground + its own stylesheet), which a descendant rule
    in the dialog stylesheet does not reliably achieve.
    """

    def createEditor(self, parent, option, index):  # noqa: N802,ARG002
        editor = QLineEdit(parent)
        editor.setAutoFillBackground(True)
        editor.setFrame(True)
        pal = editor.palette()
        pal.setColor(QPalette.ColorRole.Base, QColor(THEME['BG']))
        pal.setColor(QPalette.ColorRole.Text, QColor(THEME['TEXT']))
        editor.setPalette(pal)
        editor.setStyleSheet(_cell_editor_style())
        return editor

    def updateEditorGeometry(self, editor, option, index):  # noqa: N802,ARG002
        # cover the whole cell: a smaller editor leaves a rim of the cell behind
        editor.setGeometry(option.rect)


def _table_combobox_style() -> str:
    """Explicit style for QComboBox used as QTableWidget cell widget."""
    return f"""
        QComboBox {{
            background-color: {THEME['SURFACE']};
            color: {THEME['TEXT']};
            border: 1px solid {THEME['BORDER']};
            border-radius: 4px;
            padding: 3px 6px;
            font-size: 12px;
            combobox-popup: 0;
            selection-background-color: {THEME['ACCENT']};
            selection-color: {THEME['BG']};
        }}
        QComboBox:focus {{
            border: 1px solid {THEME['ACCENT']};
            background-color: {THEME['BG']};
            color: {THEME['TEXT']};
        }}
        QComboBox::drop-down {{ border: none; }}
        QComboBox QListView {{
            background-color: {THEME['BG']};
            color: {THEME['TEXT']};
            selection-background-color: {THEME['ACCENT']};
            selection-color: {THEME['BG']};
        }}
    """ + tooltip_qss()


# ─────────────────────────────────────────────────────────────────────────────
# Sensor group descriptor  (background-detection model)
# ─────────────────────────────────────────────────────────────────────────────

class _SensorGroup:
    """One BLE sensor row in the SENSORS tab. Detection is passive: the central
    TilauBLEScanner streams advertisements, each group matches them by BLE name
    prefix and drives its own combo + status pill. The persisted assignment
    (aw.<name_attr>) is never cleared by the scanner — only an explicit trash
    click unassigns it."""

    __slots__ = (
        "label", "prefix", "combo", "status", "spinner", "name_attr", "list_attr",
        "seen", "cleared", "user_touched", "auto_done", "was_assigned",
    )

    def __init__(self, label: str, prefix: "str | tuple[str, ...]", combo: QComboBox,
                 name_attr: str, list_attr: str) -> None:
        self.label        = label       # fixed combo/label display (e.g. "Skywalker V2")
        self.prefix       = prefix      # BLE advertised-name prefix to match
        self.combo        = combo
        self.status: QLabel | None = None
        self.spinner      = None        # TilauProgress ring, alive only while scanning
        self.name_attr    = name_attr   # aw attribute holding the assigned id
        self.list_attr    = list_attr   # aw attribute holding the candidate id list
        self.seen: set[str] = set()     # addresses seen live this dialog session
        self.cleared      = False       # user pressed 🗑 → suppress auto-select
        self.user_touched = False       # user picked in the combo → stop auto-select
        self.auto_done    = False       # single detected device already auto-selected
        self.was_assigned = False       # an id was persisted when the tab opened


def apply_airwave_damper_mapping(aw: "ApplicationWindow") -> None:
    """When an AirWave is configured, map the Damper slider
    (idx 2) to the DiFluid AirWave: action 'Difluid Airwave Command'
    (stored id 20), command 'FAN {}', range 30-100, step 1, renamed
    'Airwave', and kept visible even on a read-only roaster (the AirWave is
    a separate BLE extractor). POWER ON/OFF and MODE FAN/STD/EXT stay
    alarm-driven (expert tool). Only (re)writes the mapping when it is not
    already in place; always ensures the slider stays visible."""
    DAMPER = 2
    try:
        if not getattr(aw, "bleAirwaveDeviceName", None):
            return  # no AirWave configured → nothing to map
        already = (aw.eventslideractions[DAMPER] == 20
                   and aw.eventslidervisibilities[DAMPER] == 1)
        if not already:
            aw.eventslideractions[DAMPER]  = 20          # Difluid Airwave Command
            aw.eventslidercommands[DAMPER] = "FAN {}"
            aw.eventslidermin[DAMPER]      = 30
            aw.eventslidermax[DAMPER]      = 100
            aw.eventsliderfactors[DAMPER]  = 1.0
            aw.eventslideroffsets[DAMPER]  = 0.0
            aw.eventslidercoarse[DAMPER]   = 0           # step of 1
            try:
                aw.qmc.etypes[DAMPER] = "Airwave"
            except Exception:
                pass
        # AirWave present → damper slider stays available even read-only
        aw.eventslidervisibilities[DAMPER] = 1

        # Apply per-slider visibility only; never force the Artisan dock
        # open/closed (user's own choice).
        aw.updateSlidersProperties()
        tsm = getattr(aw, "tilauscope_main", None)
        if tsm is not None and hasattr(tsm, "_apply_slider_visibility_mirror"):
            tsm._apply_slider_visibility_mirror()
    except Exception:
        _logd.exception("TilauScope: _apply_airwave_damper_mapping failed")


# ─────────────────────────────────────────────────────────────────────────────
# TilauscopeConfigDlg
# ─────────────────────────────────────────────────────────────────────────────

class TilauscopeConfigDlg(QDialog):
    """
    TilauScope configuration dialog — frameless Catppuccin Mocha.

    Tabs
    ────
    ⚙  GENERAL       Roaster model, UI features
    🎚  CONTROLS      Control names, milestone and monitoring button commands
    📡  SENSORS       All coupled devices grouped by role (BLE scan per device)
    🔬  DETECTION     FC / DE algorithm parameters & per-phase thresholds
    🌐  INTEGRATIONS  MQTT broker + AI provider
    """

    def __init__(self, parent: QWidget, aw: 'ApplicationWindow') -> None:
        super().__init__(parent)
        self.aw = aw
        # BeanCave alone (wiki/BeanCave-Standalone-Spec.md §11): only what the cellar
        # uses — its devices, its files, its integrations. Nothing of the roaster.
        self._alone = bool(getattr(aw, 'tilau_standalone', False))
        from tilauscope.roasters import RoasterManager
        self._roasters = RoasterManager()   # the roaster database, read once per opening

        # Frameless + translucent
        self.setWindowFlags(
            Qt.WindowType.FramelessWindowHint
            | Qt.WindowType.WindowStaysOnTopHint
            | Qt.WindowType.Tool
        )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setModal(True)

        # Background sensor detection, populated in _setup_sensors_tab and
        # driven by the central TilauBLEScanner while the SENSORS tab is active. See _hook_scanner().
        self._sensor_groups: list[_SensorGroup] = []
        self._seen_names: dict[str, str] = {}   # BLE address -> advertised name
        self._seen_scale_models: dict[str, int] = {}   # BLE address -> scale model id
        self._scale_logged: set[str] = set()   # addresses already logged (detection diagnostics)
        self._seen_color_models: dict[str, str] = {}   # BLE address -> colour meter model key
        self._color_logged: set[str] = set()   # addresses already logged (detection diagnostics)
        self._seen_moisture_models: dict[str, str] = {}   # BLE address -> moisture meter model key
        self._moisture_logged: set[str] = set()   # addresses already logged (detection diagnostics)
        # The moisture meter is kept in TilauScope's settings, not on aw: the sensor
        # row reads its assignment from aw, so the stored address is mirrored there.
        from tilauscope import moisturemeters
        aw.tilauMoistureMeterAddress = moisturemeters.configured_address()  # type: ignore[attr-defined]
        self._scanner = None           # scanner we are currently listening to
        self._own_scanner = None        # private scanner (only when no BeanCave shell)
        self._scanner_hooked = False
        self._bt_available = False      # cached at hook time (bluetooth_enabled)
        self._hook_attempted = False    # True once we entered the SENSORS tab

        # "Other hardware detected nearby" section (bottom of SENSORS
        # tab) — mirrors the onboarding wizard: surfaces every recognisable BLE
        # device that is NOT currently wired up, both known third-party brands
        # (Santoker / IKAWA / …) and our own sensors seen but left unassigned.
        self._other_seen: dict[str, tuple[str, str, bool]] = {}  # addr -> (label, sig, is_own)
        self._other_rows: dict[str, QWidget] = {}                # addr -> row widget
        self._other_host: QWidget | None = None
        self._other_layout: QVBoxLayout | None = None
        self._other_empty: QLabel | None = None

        # Drag state
        self._drag_pos = None

        # Snapshot for cancel
        self._snapshot()

        # Pilot window for the shared base stylesheet (theme_qss).
        # The base is laid down first and what this window still needs on top
        # of it second: at equal specificity the later rule wins.
        # See wiki/Theme-QSS-Spec.md.
        self.setStyleSheet(base_qss(ground=False) + _local_style())
        self._build_ui()

        # release the BLE scanner on any close path (Esc/reject too)
        self.finished.connect(lambda _=0: (self._unhook_scanner(), self._stop_moisture_probe()))

        # Wide enough for every tab title (translations included): card
        # margins 2×28 + border 2×2 + slack.
        self.ensurePolished()
        tabs_w = self._tabs.tabBar().sizeHint().width() + 2 * 28 + 2 * 2 + 24
        self.setMinimumSize(max(720, tabs_w), 560)
        self.resize(max(780, tabs_w), 620)

        # Return must not reach the ✕ / Cancel this dialog builds first
        # (tilauscope_types.no_enter_default).
        no_enter_default(self)

    # ── Drag-to-move ─────────────────────────────────────────────────────────

    def mousePressEvent(self, event) -> None:  # noqa: ANN001
        if event.button() == Qt.MouseButton.LeftButton:
            self._drag_pos = event.globalPosition().toPoint()
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event) -> None:  # noqa: ANN001
        if self._drag_pos is not None and event.buttons() & Qt.MouseButton.LeftButton:
            delta = event.globalPosition().toPoint() - self._drag_pos
            self.move(self.pos() + delta)
            self._drag_pos = event.globalPosition().toPoint()
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event) -> None:  # noqa: ANN001
        self._drag_pos = None
        super().mouseReleaseEvent(event)

    # ── Settings snapshot / restore ──────────────────────────────────────────

    def _snapshot(self) -> None:
        aw = self.aw
        self._org = {
            "tilau_roaster":              aw.tilau_roaster,
            "TilauScopeAnnotation":       aw.TilauScopeAnnotation,
            "TilauScopeNotification":     aw.TilauScopeNotification,
            "bleTilauScopeDeviceName":    aw.bleTilauScopeDeviceName,
            "TilauScopeFCMarkFlag":       aw.TilauScopeFCMarkFlag,
            "TilauScopeFCWindow":         aw.TilauScopeFCWindow,
            "TilauScopeFCTreshold":       aw.TilauScopeFCTreshold,
            "TilauScopeFCHalfBand":       aw.TilauScopeFCHalfBand,
            "TilauScopeDEMarkFlag":       aw.TilauScopeDEMarkFlag,
            "bleRoastSeeDeviceName":      aw.bleRoastSeeDeviceName,
            "bleRoastSeeAGDeviceName":    aw.bleRoastSeeAGDeviceName,
            "bleNiimbotDeviceName":       aw.bleNiimbotDeviceName,
            "scale1_model":               aw.scale1_model,
            "scale1_id":                  aw.scale1_id,
            "scale1_name":                aw.scale1_name,
            "bleAirwaveDeviceName":       aw.bleAirwaveDeviceName,
            "bleSkywalkerDeviceName":     aw.bleSkywalkerDeviceName,
            "bleAirwavepidRamp":          aw.bleAirwavepidRamp,
            "bleAirwaveEmulateOmniflux":  aw.bleAirwaveEmulateOmniflux,
            "bleAirwavepidparms":         aw.bleAirwavepidparms.copy(),
            "mqttConfig":                 aw.mqttConfig,
            "tilau_aiConfig":             aw.tilau_aiConfig,
        }

    # ── UI construction ──────────────────────────────────────────────────────

    def _build_ui(self) -> None:
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        # ── Card shell ────────────────────────────────────────────────────
        card, card_layout = _config_card()
        outer.addWidget(card)

        # Title bar
        title_row = QHBoxLayout()
        title_lbl = _dialog_title(
            QApplication.translate("tilauscope_devices", "BEANCAVE SETTINGS") if self._alone else
            QApplication.translate("tilauscope_devices", "TILAU CONFIGURATION")
        )
        close_btn = _close_button()
        close_btn.clicked.connect(self._on_cancel)
        title_row.addWidget(title_lbl)
        title_row.addStretch()
        title_row.addWidget(close_btn)
        card_layout.addLayout(title_row)
        card_layout.addWidget(_separator())

        # ── Tabs ──────────────────────────────────────────────────────────
        self._tabs = QTabWidget()
        self._tabs.setStyleSheet(_tabs_style())

        # A tab page is the first styled ancestor of every control it holds, so
        # its sheet is the one Qt uses for their tooltips: it carries the rule.
        # The selector is mandatory here — a bare declaration list next to a
        # rule does not parse, and Qt then wraps the whole sheet in `* { }`,
        # which paints the tooltip transparent instead of styling it.
        _tab_qss = "QWidget { background: transparent; }" + tooltip_qss()
        self._general_tab    = QWidget(); self._general_tab.setStyleSheet(_tab_qss)
        self._controls_tab   = QWidget(); self._controls_tab.setStyleSheet(_tab_qss)
        self._sensors_tab    = QWidget(); self._sensors_tab.setStyleSheet(_tab_qss)
        self._detection_tab  = QWidget(); self._detection_tab.setStyleSheet(_tab_qss)
        self._integrations_tab = QWidget(); self._integrations_tab.setStyleSheet(_tab_qss)
        self._printing_tab   = QWidget(); self._printing_tab.setStyleSheet(_tab_qss)
        self._beancave_tab   = QWidget(); self._beancave_tab.setStyleSheet(_tab_qss)

        if self._alone:
            self._tabs.addTab(self._sensors_tab,     QApplication.translate("tilauscope_devices", "📡  DEVICES"))
            self._tabs.addTab(self._beancave_tab,    QApplication.translate("tilauscope_devices", "☕  LIBRARY"))
            self._tabs.addTab(self._integrations_tab, QApplication.translate("tilauscope_devices", "🌐  INTEGRATIONS"))
            self._setup_sensors_tab()
            self._setup_beancave_tab()
            self._setup_integrations_tab()
        else:
            self._tabs.addTab(self._general_tab,     QApplication.translate("tilauscope_devices", "⚙  GENERAL"))
            self._tabs.addTab(self._controls_tab,    QApplication.translate("tilauscope_devices", "🎚  CONTROLS"))
            self._tabs.addTab(self._sensors_tab,     QApplication.translate("tilauscope_devices", "📡  SENSORS"))
            self._tabs.addTab(self._detection_tab,   QApplication.translate("tilauscope_devices", "🔬  DETECTION"))
            self._tabs.addTab(self._integrations_tab, QApplication.translate("tilauscope_devices", "🌐  INTEGRATIONS"))
            self._tabs.addTab(self._printing_tab,    QApplication.translate("tilauscope_devices", "🖨  PRINTING"))
            self._tabs.addTab(self._beancave_tab,    QApplication.translate("tilauscope_devices", "☕  BEANCAVE"))

            self._setup_general_tab()
            self._controls = ControlsTab(self._controls_tab, self.aw)
            self._setup_sensors_tab()
            self._setup_detection_tab()
            self._setup_integrations_tab()
            self._setup_printing_tab()
            self._setup_beancave_tab()

        # background sensor scan is scoped to the SENSORS tab: hook the
        # central BLE scanner on enter, release it on leave (and on close).
        self._tabs.currentChanged.connect(self._on_tab_changed)

        card_layout.addWidget(self._tabs, 1)

        # ── Footer buttons ─────────────────────────────────────────────────
        card_layout.addWidget(_separator())
        btn_row = QHBoxLayout()
        btn_row.setSpacing(12)

        cancel_btn = QPushButton(QApplication.translate("Button", "Cancel"))
        cancel_btn.setObjectName("footerBtn")
        cancel_btn.setProperty('variant', 'outline')
        cancel_btn.clicked.connect(self._on_cancel)

        ok_btn = QPushButton(QApplication.translate("tilauscope_common", "⬥  Save"))
        ok_btn.setObjectName("footerBtn")
        ok_btn.setProperty('variant', 'primary')
        ok_btn.setDefault(True)
        ok_btn.clicked.connect(self._on_ok)

        btn_row.addStretch()
        btn_row.addWidget(cancel_btn)
        btn_row.addWidget(ok_btn)
        card_layout.addLayout(btn_row)

        # Resize grip (bottom-right)
        grip_row = QHBoxLayout()
        grip_row.addStretch()
        grip = QSizeGrip(self)
        grip_row.addWidget(grip, 0, Qt.AlignmentFlag.AlignBottom | Qt.AlignmentFlag.AlignRight)
        card_layout.addLayout(grip_row)

    def _build_identity_card(self) -> QFrame:
        """Operator's name as an identity card: initials, name, edit in place.
        The name is committed on Save, like every other setting here."""
        self._operator_name = str(getattr(self.aw.qmc, 'operator_setup', '') or '')
        card = QFrame()
        card.setObjectName("IdentityCard")
        card.setStyleSheet(
            f"#IdentityCard {{ background:{THEME['SURFACE']}; border:1px solid {THEME['BORDER']};"
            f" border-radius:14px; }}")
        row = QHBoxLayout(card)
        row.setContentsMargins(14, 12, 12, 12)
        row.setSpacing(14)

        self._identity_avatar = QLabel()
        self._identity_avatar.setFixedSize(44, 44)
        self._identity_avatar.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self._identity_avatar.setStyleSheet(
            f"background:{THEME['BORDER']}; color:{THEME['ACCENT']}; border-radius:22px;"
            f" font-size:15px; font-weight:700;")
        row.addWidget(self._identity_avatar)

        self._identity_stack = QStackedWidget()
        # view page: name + what it is for, pencil to edit
        view = QWidget()
        vl = QHBoxLayout(view)
        vl.setContentsMargins(0, 0, 0, 0)
        text = QVBoxLayout()
        text.setSpacing(2)
        self._identity_name = QPushButton()
        self._identity_name.setCursor(Qt.CursorShape.PointingHandCursor)
        self._identity_name.setStyleSheet(
            f"QPushButton {{ background:transparent; border:none; text-align:left; padding:0;"
            f" color:{THEME['TEXT']}; font-size:15px; font-weight:600; }}")
        self._identity_name.clicked.connect(self._edit_identity)
        hint = QLabel(QApplication.translate("tilauscope_devices", "Signs your roast reports and roast files"))
        hint.setStyleSheet(f"color:{THEME['SUBTEXT']}; font-size:12px; background:transparent;")
        text.addWidget(self._identity_name)
        text.addWidget(hint)
        vl.addLayout(text, 1)
        pen = QPushButton("✎")
        pen.setFixedSize(30, 30)
        pen.setCursor(Qt.CursorShape.PointingHandCursor)
        pen.setToolTip(QApplication.translate("tilauscope_devices", "Edit your name"))
        pen.setStyleSheet(
            f"QPushButton {{ background:transparent; color:{THEME['SUBTEXT']}; border:none;"
            f" border-radius:15px; font-size:15px; }}"
            f"QPushButton:hover {{ background:{THEME['BORDER']}; color:{THEME['ACCENT']}; }}")
        pen.clicked.connect(self._edit_identity)
        vl.addWidget(pen)
        # edit page: field, confirm, cancel
        edit = QWidget()
        el = QHBoxLayout(edit)
        el.setContentsMargins(0, 0, 0, 0)
        el.setSpacing(6)
        self._identity_edit = QLineEdit()
        self._identity_edit.setMaxLength(64)
        self._identity_edit.setPlaceholderText(QApplication.translate("tilauscope_common", "Your name"))
        self._identity_edit.returnPressed.connect(self._commit_identity)
        el.addWidget(self._identity_edit, 1)
        for glyph, slot, colour in (("✓", self._commit_identity, THEME['SUCCESS']),
                                    ("✕", self._cancel_identity, THEME['SUBTEXT'])):
            b = QPushButton(glyph)
            b.setFixedSize(30, 30)
            b.setCursor(Qt.CursorShape.PointingHandCursor)
            b.setStyleSheet(
                f"QPushButton {{ background:transparent; color:{colour}; border:none;"
                f" border-radius:15px; font-size:15px; font-weight:700; }}"
                f"QPushButton:hover {{ background:{THEME['BORDER']}; }}")
            b.clicked.connect(slot)
            el.addWidget(b)
        self._identity_stack.addWidget(view)
        self._identity_stack.addWidget(edit)
        row.addWidget(self._identity_stack, 1)
        self._refresh_identity()
        return card

    def _refresh_identity(self) -> None:
        name = self._operator_name
        initials = ''.join(w[0] for w in name.split()[:2]).upper()
        self._identity_avatar.setText(initials or "?")
        self._identity_name.setText(
            name or QApplication.translate("tilauscope_devices", "Add your name"))
        self._identity_stack.setCurrentIndex(0)

    def _edit_identity(self) -> None:
        self._identity_edit.setText(self._operator_name)
        self._identity_stack.setCurrentIndex(1)
        self._identity_edit.setFocus()
        self._identity_edit.selectAll()

    def _commit_identity(self) -> None:
        self._operator_name = self._identity_edit.text().strip()
        self._refresh_identity()

    def _cancel_identity(self) -> None:
        self._refresh_identity()

    # ─────────────────────────────────────────────────────────────────────────
    # TAB 1 — GENERAL
    # ─────────────────────────────────────────────────────────────────────────

    def _roaster_combo(self) -> QComboBox:
        """The roaster models of TilauScope's database, the current one selected; index 0 is none."""
        combo = QComboBox()
        # macOS: the popup is a separate top-level window that does not reliably
        # inherit the dialog's descendant QSS — style the view object directly so
        # the dropdown gets the Mocha background instead of the white system one.
        _roaster_view = QListView()
        _roaster_view.setStyleSheet(
            f"""
            QListView {{
                background-color: {THEME['BG']};
                color: {THEME['TEXT']};
                border: 1px solid {THEME['ACCENT']};
                border-radius: 4px;
                outline: none;
                padding: 2px;
            }}
            QListView::item {{
                background-color: {THEME['BG']};
                color: {THEME['TEXT']};
                padding: 4px 6px;
            }}
            QListView::item:selected {{
                background-color: {THEME['ACCENT']};
                color: {THEME['CRUST']};
            }}
            """
        )
        combo.setView(_roaster_view)
        style_combo_popup(combo)
        combo.setToolTip(
            QApplication.translate("tilauscope_devices", "Select the active roaster machine profile")
        )
        items = [QApplication.translate("tilauscope_devices", "— select a roaster model —")]
        items.extend(self._roasters.get_roaster_list())
        combo.addItems(items)
        if self.aw.tilau_roaster:
            idx = combo.findText(self.aw.tilau_roaster)
            if idx >= 0:
                combo.setCurrentIndex(idx)
        return combo

    def _setup_general_tab(self) -> None:
        scroll = _scrollable(self._general_tab)
        layout = scroll.widget().layout()

        # Who roasts: identity card, name edited in place
        layout.addWidget(self._build_identity_card())

        # Roaster model
        layout.addWidget(_section_label(QApplication.translate("Label", "Roaster")))
        roaster_group = QGroupBox(QApplication.translate("tilauscope_devices", "Machine Profile"))
        rg = QFormLayout(roaster_group)
        self.tilauRoaster = self._roaster_combo()
        rg.addRow(QApplication.translate("tilauscope_devices", "Model:"), self.tilauRoaster)
        # read-only roaster: monitoring only, Artisan sends no commands
        self.tilauRoasterReadonly = QCheckBox(
            QApplication.translate("tilauscope_devices",
                "Read-only (monitoring only — Artisan does not control the machine)")
        )
        self.tilauRoasterReadonly.setToolTip(
            QApplication.translate("tilauscope_devices",
                "Tick for a roaster you drive by hand (Artisan only records ET/BT): "
                "the control sliders are hidden here and in Artisan. Untick to restore "
                "your previous slider configuration.")
        )
        self.tilauRoasterReadonly.setChecked(
            bool(getattr(self.aw, "tilau_roaster_readonly", False))
        )
        rg.addRow("", self.tilauRoasterReadonly)
        layout.addWidget(roaster_group)

        # UI features
        layout.addWidget(_section_label(QApplication.translate("tilauscope_devices", "UI Features")))
        feat_group = QGroupBox(literal_ampersand(
            QApplication.translate("tilauscope_devices", "Overlay & Notifications")))
        fg = QVBoxLayout(feat_group)
        fg.setContentsMargins(12, 14, 12, 14)
        fg.setSpacing(18)
        self.tilauScopeAnnotationCheckBox = QCheckBox(
            QApplication.translate("tilauscope_devices", "Enable floating annotations")
        )
        self.tilauScopeAnnotationCheckBox.setToolTip(
            QApplication.translate("tilauscope_devices", "Show phase-event annotations on the roast graph overlay")
        )
        if self.aw.TilauScopeAnnotation is not None:
            self.tilauScopeAnnotationCheckBox.setChecked(self.aw.TilauScopeAnnotation)

        self.tilauScopeNotificationCheckBox = QCheckBox(
            QApplication.translate("tilauscope_devices", "Show the cleaning reminder at startup")
        )
        self.tilauScopeNotificationCheckBox.setToolTip(
            QApplication.translate("tilauscope_devices", "Opens the routine check — cleaning cycle and recent roasts — when TilauScope starts.")
        )
        if self.aw.TilauScopeNotification is not None:
            self.tilauScopeNotificationCheckBox.setChecked(self.aw.TilauScopeNotification)

        fg.addWidget(self.tilauScopeAnnotationCheckBox)
        fg.addWidget(self.tilauScopeNotificationCheckBox)
        layout.addWidget(feat_group)

        # QR scan / mobile record server (spec wiki/QR-Scan-Spec.md §2.1) —
        # the port is baked into printed label QR codes, so change it knowingly.
        layout.addWidget(_section_label(QApplication.translate("tilauscope_devices", "Remote access")))
        web_group = QGroupBox(QApplication.translate("tilauscope_devices", "Record web server (phone QR scan)"))
        wg = QFormLayout(web_group)
        self.webServerCheckBox = QCheckBox(
            QApplication.translate("tilauscope_devices", "Let a phone open records by scanning a label")
        )
        self.webServerCheckBox.setToolTip(
            QApplication.translate("tilauscope_devices",
                "Run the read-only record server a phone camera talks to when scanning a "
                "printed QR code. Off by default: while it is off, labels still print but a "
                "phone scanning one reaches nothing. Takes effect after a restart.")
        )
        self.webServerCheckBox.setChecked(
            QSettings().value('tilauscope/web_enabled', False, type=bool)
        )
        self.webPortSpin = QSpinBox()
        self.webPortSpin.setRange(1024, 65535)
        self.webPortSpin.setValue(QSettings().value('tilauscope/web_port', 8123, type=int))
        self.webPortSpin.setToolTip(
            QApplication.translate("tilauscope_devices",
                "Port of the read-only record server used when scanning a label QR code "
                "with a phone (http://tilauscope.local:port). It is encoded in printed "
                "labels — change it only if it conflicts with another service. "
                "Takes effect after a restart. Default: 8123.")
        )
        wg.addRow(self.webServerCheckBox)
        wg.addRow(QApplication.translate("tilauscope_devices", "Port:"), self.webPortSpin)
        # the port only matters while the server runs
        self.webPortSpin.setEnabled(self.webServerCheckBox.isChecked())
        self.webServerCheckBox.toggled.connect(self.webPortSpin.setEnabled)
        layout.addWidget(web_group)

        # remote control (phone piloting) — opt-in, boot-time (main.py
        # start_tilau_web_host). Off by default; takes effect after a restart.
        remote_group = QGroupBox(QApplication.translate("tilauscope_devices", "Remote control (phone piloting)"))
        rgl = QFormLayout(remote_group)
        self.remoteControlCheckBox = QCheckBox(
            QApplication.translate("tilauscope_devices", "Enable remote control from a phone")
        )
        self.remoteControlCheckBox.setToolTip(
            QApplication.translate("tilauscope_devices",
                "Run the control server so a phone on the same wifi can follow the roast "
                "(and, later, pilot it). Off by default. Takes effect after a restart.")
        )
        self.remoteControlCheckBox.setChecked(
            QSettings().value('tilauscope/remote_enabled', False, type=bool)
        )
        self.remotePortSpin = QSpinBox()
        self.remotePortSpin.setRange(1024, 65535)
        self.remotePortSpin.setValue(QSettings().value('tilauscope/remote_port', 8765, type=int))
        self.remotePortSpin.setToolTip(
            QApplication.translate("tilauscope_devices",
                "Port of the remote-control server. Takes effect after a restart. Default: 8765.")
        )
        rgl.addRow(self.remoteControlCheckBox)
        rgl.addRow(QApplication.translate("tilauscope_devices", "Port:"), self.remotePortSpin)
        self.pairPhoneBtn = QPushButton(QApplication.translate("tilauscope_devices", "Pair a phone…"))
        self.pairPhoneBtn.clicked.connect(self._pair_phone)
        rgl.addRow(self.pairPhoneBtn)
        layout.addWidget(remote_group)

        layout.addStretch()

    # ─────────────────────────────────────────────────────────────────────────
    # TAB 2 — SENSORS
    # ─────────────────────────────────────────────────────────────────────────

    def _setup_sensors_tab(self) -> None:
        scroll = _scrollable(self._sensors_tab)
        layout = scroll.widget().layout()

        # BLE name prefixes for passive detection (fall back to
        # literals if a device module can't be imported). Same set the
        # onboarding wizard matches against the central scanner stream.
        self._prefixes = self._resolve_prefixes()

        # ── Ambient — TilauAmbient BLE ────────────────────────────────────
        layout.addWidget(_section_label(
            QApplication.translate("Tab", "Ambient")
        ))
        ambient_group = QGroupBox("TilauAmbient  (BME280 / BLE)")
        ambient_group.setContentsMargins(12, 18, 12, 12)
        ag = QGridLayout(ambient_group)
        ag.setVerticalSpacing(10)
        ag.setHorizontalSpacing(10)

        self.tilauscopeProbeComboBoxcList = QComboBox()
        self.tilauscopeProbeComboBoxcList.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        ambient_cell = self._sensor_cell(
            "TilauAmbient", self._prefixes["ambient"],
            self.tilauscopeProbeComboBoxcList,
            "bleTilauScopeDeviceName", "bleTilauAmbientDeviceslist",
        )

        ag.addWidget(_field_label(QApplication.translate("tilauscope_devices", "Device:")), 0, 0)
        ag.addWidget(self.tilauscopeProbeComboBoxcList, 0, 1)
        ag.addWidget(ambient_cell, 0, 2)
        if not self._alone:   # the drop door is the roaster's: BeanCave alone has none
            ag.addWidget(DropDoorStatus(self.aw), 1, 0, 1, 3)
        layout.addWidget(ambient_group)

        # ── Color & Airflow — AirWave BLE ─────────────────────────────────
        # The extractor and the roaster link are the roaster's: BeanCave alone skips them.
        if not self._alone:
            self._setup_roaster_sensors(layout)

        # ── Color Meter ───────────────────────────────────────────────────
        layout.addWidget(_section_label(
            QApplication.translate("tilauscope_devices", "Color Meter")
        ))
        self._setup_cellar_sensors(layout)

    def _setup_roaster_sensors(self, layout: QVBoxLayout) -> None:
        """AirWave, its extraction per phase, and the Skywalker roaster link."""
        layout.addWidget(_section_label(
            QApplication.translate("tilauscope_devices", "Color & Airflow")
        ))
        airwave_group = QGroupBox("Difluid AirWave  (BLE)")
        airwave_group.setContentsMargins(12, 18, 12, 12)
        aw_g = QGridLayout(airwave_group)
        aw_g.setVerticalSpacing(10)
        aw_g.setHorizontalSpacing(10)

        self.AirwaveComboBox = QComboBox()
        self.AirwaveComboBox.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        airwave_cell = self._sensor_cell(
            "AirWave", self._prefixes["airwave"], self.AirwaveComboBox,
            "bleAirwaveDeviceName", "bleAirwaveDeviceslist",
        )

        self.AirwavePidRampSpinBox = QSpinBox()
        self.AirwavePidRampSpinBox.setRange(1, 10)
        self.AirwavePidRampSpinBox.setValue(self.aw.bleAirwavepidRamp)
        self.AirwavePidRampSpinBox.setToolTip(
            QApplication.translate(
                "tilauscope_devices",
                "How fast the extractor is allowed to change speed, in fan points "
                "per second (1 = gentle, 10 = fast). Also paces the duct overheat "
                "protection.",
            )
        )

        self.AirwaveEmulateOmnifluxCheckVBox = QCheckBox(
            QApplication.translate("tilauscope_devices", "Emulate Omniflux output (Agtron channel)")
        )
        self.AirwaveEmulateOmnifluxCheckVBox.setChecked(self.aw.bleAirwaveEmulateOmniflux)

        aw_g.addWidget(_field_label(QApplication.translate("tilauscope_devices", "Device:")), 0, 0)
        aw_g.addWidget(self.AirwaveComboBox, 0, 1)
        aw_g.addWidget(airwave_cell, 0, 2)
        aw_g.addWidget(_field_label(QApplication.translate("tilauscope_devices", "Ramp speed:")), 1, 0)
        aw_g.addWidget(self.AirwavePidRampSpinBox, 1, 1, alignment=Qt.AlignmentFlag.AlignLeft)
        aw_g.addWidget(self.AirwaveEmulateOmnifluxCheckVBox, 2, 0, 1, 3)
        layout.addWidget(airwave_group)

        # ── AirWave PID — collapsible ──────────────────────────────────────
        self._airwave_pid_section = QCollapsibleWidget(
            QApplication.translate("tilauscope_devices", "AirWave extraction per phase"),
            collapsed=True,
        )
        self.pid_table = QTableWidget()
        # Slots 0, 1 (the retired controller gains), 3 (an "inlet target" no code
        # ever read) and 6 (the per-phase ramp, which paced the retired
        # controller's approach to its setpoint) are carried through unchanged so
        # an existing configuration still loads; they are no longer shown or
        # interpreted. The speed the extractor is allowed to change at is the
        # single "Ramp speed" above, which paces the duct guard.
        pid_headers = [
            QApplication.translate("tilauscope_devices", "Fan %"),
            QApplication.translate("tilauscope_devices", "Duct limit"),
            QApplication.translate("tilauscope_devices", "Mode"),
        ]
        self.pid_table.setColumnCount(len(pid_headers))
        self.pid_table.setHorizontalHeaderLabels(pid_headers)
        self.pid_table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self.pid_table.setMinimumHeight(160)
        self._populate_airwave_pid_table()
        self._airwave_pid_section.content_layout.addWidget(self.pid_table)
        layout.addWidget(self._airwave_pid_section)

        # ── SKyWALKER BLE ───────────────────────────────────────
        layout.addWidget(_section_label(
             QApplication.translate("tilauscope_devices", "Roaster Link")
        ))
        skywalker_group = QGroupBox("Skywalker V2  (TC4-BLE)")
        skywalker_group.setContentsMargins(12, 18, 12, 12)
        sw_g = QGridLayout(skywalker_group)
        sw_g.setVerticalSpacing(10); sw_g.setHorizontalSpacing(10)
        self.SkywalkerComboBox = QComboBox()
        self.SkywalkerComboBox.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        skywalker_cell = self._sensor_cell(
            "Skywalker V2", self._prefixes["skywalker"], self.SkywalkerComboBox,
            "bleSkywalkerDeviceName", "bleSkywalkerDeviceslist",
        )
        sw_g.addWidget(_field_label(QApplication.translate("tilauscope_devices", "Device:")), 0, 0)
        sw_g.addWidget(self.SkywalkerComboBox, 0, 1)
        sw_g.addWidget(skywalker_cell, 0, 2)
        layout.addWidget(skywalker_group)

    def _setup_cellar_sensors(self, layout: QVBoxLayout) -> None:
        """Colour meter, AquaGauge, scale, label printer: the devices BeanCave uses too."""
        c1_group = QGroupBox(QApplication.translate("tilauscope_devices", "Roast colour  (Bluetooth)"))
        c1_group.setContentsMargins(12, 18, 12, 12)
        c1g = QGridLayout(c1_group)
        c1g.setVerticalSpacing(10)
        c1g.setHorizontalSpacing(10)

        self.lebrewRoastSeeC1ComboBox = QComboBox()
        self.lebrewRoastSeeC1ComboBox.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        c1_cell = self._sensor_cell(
            QApplication.translate("tilauscope_common", "Colour"),
            self._prefixes["c1"], self.lebrewRoastSeeC1ComboBox,
            "bleRoastSeeDeviceName", "bleRoastSeeDeviceslist",
        )
        self._color_group = self._sensor_groups[-1]

        c1g.addWidget(_field_label(QApplication.translate("tilauscope_devices", "Device:")), 0, 0)
        c1g.addWidget(self.lebrewRoastSeeC1ComboBox, 0, 1)
        c1g.addWidget(c1_cell, 0, 2)
        layout.addWidget(c1_group)

        # ── Green beans — moisture & density meter, any registered brand ───
        layout.addWidget(_section_label(
            QApplication.translate("tilauscope_devices", "Green beans")
        ))
        # a group box title reads "&" as a shortcut marker: doubled to show it
        mm_group = QGroupBox(QApplication.translate(
            "tilauscope_devices", "Moisture & density  (Bluetooth)").replace("&", "&&"))
        mm_group.setContentsMargins(12, 18, 12, 12)
        mmg = QGridLayout(mm_group)
        mmg.setVerticalSpacing(10)
        mmg.setHorizontalSpacing(10)

        self.moistureMeterComboBox = QComboBox()
        self.moistureMeterComboBox.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        mm_cell = self._sensor_cell(
            QApplication.translate("tilauscope_devices", "Moisture & density"),
            self._prefixes["moisture"], self.moistureMeterComboBox,
            "tilauMoistureMeterAddress", "tilauMoistureMeterDeviceslist",
        )
        self._moisture_group = self._sensor_groups[-1]

        mmg.addWidget(_field_label(QApplication.translate("tilauscope_devices", "Device:")), 0, 0)
        mmg.addWidget(self.moistureMeterComboBox, 0, 1)
        mmg.addWidget(mm_cell, 0, 2)

        # The M1 encrypts its link and DiFluid publishes no SDK, so its owner pastes the key here
        # (read from the DiFluid app). It stays on this computer; it is never sent anywhere.
        from tilauscope import moisturemeters as _mm
        mmg.addWidget(_field_label(QApplication.translate("tilauscope_devices", "Key:")), 1, 0)
        self.moistureKeyEdit = QLineEdit(_mm.key_hex())
        self.moistureKeyEdit.setPlaceholderText(
            QApplication.translate("tilauscope_devices", "32 hex characters from the DiFluid app"))
        mmg.addWidget(self.moistureKeyEdit, 1, 1)
        self.moistureVerifyBtn = QPushButton(QApplication.translate("tilauscope_devices", "Verify"))
        self.moistureVerifyBtn.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.moistureVerifyBtn.clicked.connect(self._verify_moisture_key)
        mmg.addWidget(self.moistureVerifyBtn, 1, 2)
        self._moisture_key_status = QLabel()
        self._moisture_key_status.setWordWrap(True)
        self._moisture_key_status.setStyleSheet(f"color:{THEME['SUBTEXT']}; font-size:11px; background:transparent;")
        mmg.addWidget(self._moisture_key_status, 2, 1, 1, 2)
        self._mm_probe = None          # live key-verification driver, torn down on close
        self._mm_probe_timer = None

        layout.addWidget(mm_group)

        # ── Water — AquaGauge ─────────────────────────────────────────────
        layout.addWidget(_section_label(
            QApplication.translate("tilauscope_devices", "Water Quality")
        ))
        ag_group = QGroupBox("Lebrew AquaGauge  (BLE)")
        ag_group.setContentsMargins(12, 18, 12, 12)
        agg = QGridLayout(ag_group)
        agg.setVerticalSpacing(10)
        agg.setHorizontalSpacing(10)

        self.lebrewRoastSeeAGComboBox = QComboBox()
        self.lebrewRoastSeeAGComboBox.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        ag_cell = self._sensor_cell(
            "AquaGauge", self._prefixes["aquagauge"], self.lebrewRoastSeeAGComboBox,
            "bleRoastSeeAGDeviceName", "bleRoastSeeAGDeviceslist",
        )

        agg.addWidget(_field_label(QApplication.translate("tilauscope_devices", "Device:")), 0, 0)
        agg.addWidget(self.lebrewRoastSeeAGComboBox, 0, 1)
        agg.addWidget(ag_cell, 0, 2)
        layout.addWidget(ag_group)

        # ── Scale — Bluetooth, any registered brand ────────────────────────
        # Scale 1: the one every weight capture in TilauScope reads.
        layout.addWidget(_section_label(
            QApplication.translate("tilauscope_common", "Scale")
        ))
        scale_group = QGroupBox(QApplication.translate("tilauscope_devices", "Scale  (Bluetooth)"))
        scale_group.setContentsMargins(12, 18, 12, 12)
        sg = QGridLayout(scale_group)
        sg.setVerticalSpacing(10)
        sg.setHorizontalSpacing(10)

        self.scaleComboBox = QComboBox()
        self.scaleComboBox.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        scale_cell = self._sensor_cell(
            QApplication.translate("tilauscope_common", "Scale"),
            self._prefixes["scale"], self.scaleComboBox,
            "scale1_id", "bleScaleDeviceslist",
        )
        self._scale_group = self._sensor_groups[-1]

        sg.addWidget(_field_label(QApplication.translate("tilauscope_devices", "Device:")), 0, 0)
        sg.addWidget(self.scaleComboBox, 0, 1)
        sg.addWidget(scale_cell, 0, 2)
        layout.addWidget(scale_group)

        # ── Printer — Niimbot B21S / B1 ────────────────────────────────────
        layout.addWidget(_section_label(
            QApplication.translate("tilauscope_devices", "Label Printer")
        ))
        # Named after the last printer linked; "Niimbot" until one was.
        try:
            from tilauscope.niimprint import niimbot_display_name
            niimbot_name = niimbot_display_name()
        except Exception:  # pylint: disable=broad-except
            niimbot_name = "Niimbot"
        niimbot_group = QGroupBox(f"{niimbot_name}  (BLE)")
        niimbot_group.setContentsMargins(12, 18, 12, 12)
        ng = QGridLayout(niimbot_group)
        ng.setVerticalSpacing(10)
        ng.setHorizontalSpacing(10)

        self.niimbotComboBox = QComboBox()
        self.niimbotComboBox.setFocusPolicy(Qt.FocusPolicy.NoFocus)
        niimbot_cell = self._sensor_cell(
            niimbot_name, self._prefixes["niimbot"], self.niimbotComboBox,
            "bleNiimbotDeviceName", "bleNiimbotDeviceslist",
        )

        ng.addWidget(_field_label(QApplication.translate("tilauscope_devices", "Device:")), 0, 0)
        ng.addWidget(self.niimbotComboBox, 0, 1)
        ng.addWidget(niimbot_cell, 0, 2)
        layout.addWidget(niimbot_group)

        # other hardware detected nearby (identification only)
        self._build_other_section(layout)

        layout.addStretch()

    # ─────────────────────────────────────────────────────────────────────────
    # TAB 3 — DETECTION
    # ─────────────────────────────────────────────────────────────────────────

    def _setup_detection_tab(self) -> None:
        scroll = _scrollable(self._detection_tab)
        layout = scroll.widget().layout()
        auto = auto_marks.defaults(self.aw)

        # ── Charge and Drop (auto marks) ──────────────────────────────────
        layout.addWidget(_section_label(
            QApplication.translate("tilauscope_devices", "Charge and Drop")
        ))
        unit = 'F' if self.aw.qmc.mode == 'F' else 'C'
        drop_fall = getattr(roast_context_for(self.aw), 'drop_fall_c', None) or DROP_FALL_C # the selected roaster's
        cd_lbl = QLabel(
            QApplication.translate(
                "tilauscope_devices",
                "Charge is marked when bean temperature plunges as the beans go in (from above {0}). "
                "Drop is marked once bean temperature has fallen {2} from its peak and keeps falling, about 25 s after "
                "the beans come out, and placed back where they left (from 7 min and above {1}). These "
                "are the defaults for every roast; Roast Setup can change them for one roast."
            ).format(f"{CHARGE_MIN_BT[unit]:.0f} °{unit}", f"{DROP_MIN_BT[unit]:.0f} °{unit}",
                     f"{drop_fall * (1.8 if unit == 'F' else 1.0):.0f} °{unit}")
        )
        cd_lbl.setStyleSheet(
            f"color: {THEME['SUBTEXT']}; font-size: 11px; font-style: italic;"
        )
        cd_lbl.setWordWrap(True)
        layout.addWidget(cd_lbl)
        cd_group = QGroupBox()
        cd_g = QVBoxLayout(cd_group)
        self.chargeMarking = QCheckBox(literal_ampersand(
            QApplication.translate("tilauscope_devices", "Enable automatic Charge detection & marking")))
        self.chargeMarking.setChecked(auto['charge'])
        self.dropMarking = QCheckBox(literal_ampersand(
            QApplication.translate("tilauscope_devices", "Enable automatic Drop detection & marking")))
        self.dropMarking.setChecked(auto['drop'])
        cd_g.addWidget(self.chargeMarking)
        cd_g.addWidget(self.dropMarking)
        cd_g.addWidget(DropDoorStatus(self.aw, detection=True))
        layout.addWidget(cd_group)

        # ── First Crack ───────────────────────────────────────────────────
        layout.addWidget(_section_label(
            QApplication.translate("tilauscope_devices", "First Crack (FC)")
        ))

        # What the algorithm actually does: position on the FC target first, a pop
        # burst only as an advancer. Colour and RoC play no part at FC.
        src_lbl = QLabel(
            QApplication.translate(
                "tilauscope_devices",
                "TilauScope calls first crack when bean temperature reaches the first-crack "
                "target set in Artisan → Phases. A burst of cracks heard at or above that "
                "target calls it sooner."
            )
        )
        src_lbl.setStyleSheet(
            f"color: {THEME['SUBTEXT']}; font-size: 11px; font-style: italic;"
        )
        src_lbl.setWordWrap(True)
        layout.addWidget(src_lbl)

        fc_group = QGroupBox(QApplication.translate("tilauscope_devices", "FC Algorithm"))
        fc_g = QGridLayout(fc_group)

        self.fcMarking = QCheckBox(
            literal_ampersand(
                QApplication.translate("tilauscope_devices", "Enable automatic FC detection & marking"))
        )
        self.fcMarking.setChecked(auto['first_crack'])
        self.fcMarking.setToolTip(
            QApplication.translate(
                "tilauscope_devices",
                "Marks first crack on bean temperature reaching the target, with a burst "
                "of cracks able to call it sooner."
            )
        )

        # Tolerance is stored in °C and shown in the graph's own unit: an operator
        # reading ±5 °C off a Fahrenheit graph is being asked to convert in their head.
        self._fc_half_unit = 'F' if self.aw.qmc.mode == 'F' else 'C'
        self.fcHalfBandSpin = QSpinBox()
        if self._fc_half_unit == 'F':
            self.fcHalfBandSpin.setRange(4, 22)
            self.fcHalfBandSpin.setSuffix(" °F")
            self.fcHalfBandSpin.setValue(int(round(self.aw.TilauScopeFCHalfBand * 1.8)))
        else:
            self.fcHalfBandSpin.setRange(2, 12)
            self.fcHalfBandSpin.setSuffix(" °C")
            self.fcHalfBandSpin.setValue(int(round(self.aw.TilauScopeFCHalfBand)))
        # Written back only when the operator moved it, so a Fahrenheit round trip
        # cannot erode the stored °C value.
        self._fc_half_shown = self.fcHalfBandSpin.value()
        self.fcHalfBandSpin.setToolTip(
            QApplication.translate(
                "tilauscope_devices",
                "How far bean temperature may sit either side of the first-crack target. "
                "Narrower trusts the target; wider gives a missed crack burst more room "
                "before first crack is marked anyway."
            )
        )

        # The band the tolerance produces, spelled out — a tolerance on its own says
        # nothing about where the roast will be marked.
        self.fcBandLbl = QLabel()
        self.fcBandLbl.setStyleSheet(
            f"color: {THEME['SUBTEXT']}; font-size: 11px;"
        )
        self.fcBandLbl.setWordWrap(True)
        self.fcHalfBandSpin.valueChanged.connect(lambda _=0: self._refresh_fc_band_label())

        self.fcThresholdSpin = QSpinBox()
        self.fcThresholdSpin.setRange(1, 20)
        self.fcThresholdSpin.setValue(self.aw.TilauScopeFCTreshold)
        self.fcThresholdSpin.setToolTip(
            QApplication.translate(
                "tilauscope_devices",
                "How many cracks must be heard inside the listening window to call first "
                "crack early, once the target is in reach."
            )
        )

        self.fcWindowSpin = QSpinBox()
        self.fcWindowSpin.setRange(5, 120)
        self.fcWindowSpin.setSuffix(" s")
        self.fcWindowSpin.setValue(self.aw.TilauScopeFCWindow)
        self.fcWindowSpin.setToolTip(
            QApplication.translate(
                "tilauscope_devices", "How long a crack keeps counting toward that total.")
        )

        # Prerequisites the operator cannot read off the controls: the crack channel
        # the detector binds to, and the dry-end mark it waits for.
        self.fcStatusLbl = QLabel()
        self.fcStatusLbl.setWordWrap(True)

        # Enable/disable the three settings with the main toggle
        for _w in (self.fcHalfBandSpin, self.fcThresholdSpin, self.fcWindowSpin):
            self.fcMarking.toggled.connect(_w.setEnabled)
            _w.setEnabled(self.fcMarking.isChecked())

        fc_g.addWidget(self.fcMarking, 0, 0, 1, 2)
        fc_g.addWidget(_field_label(
            QApplication.translate("tilauscope_devices", "Temperature tolerance:")), 1, 0)
        fc_g.addWidget(self.fcHalfBandSpin, 1, 1, alignment=Qt.AlignmentFlag.AlignLeft)
        fc_g.addWidget(self.fcBandLbl, 2, 0, 1, 2)
        fc_g.addWidget(_field_label(
            QApplication.translate("tilauscope_devices", "Cracks to confirm:")), 3, 0)
        fc_g.addWidget(self.fcThresholdSpin, 3, 1, alignment=Qt.AlignmentFlag.AlignLeft)
        fc_g.addWidget(_field_label(
            QApplication.translate("tilauscope_devices", "Listening window:")), 4, 0)
        fc_g.addWidget(self.fcWindowSpin, 4, 1, alignment=Qt.AlignmentFlag.AlignLeft)
        fc_g.addWidget(self.fcStatusLbl, 5, 0, 1, 2)
        layout.addWidget(fc_group)

        self._refresh_fc_band_label()
        self._refresh_fc_status_label()

        # ── Dry End ───────────────────────────────────────────────────────
        layout.addWidget(_section_label(
            QApplication.translate("tilauscope_devices", "Dry End (DE)")
        ))
        de_group = QGroupBox(QApplication.translate("tilauscope_devices", "DE Algorithm"))
        de_g = QGridLayout(de_group)

        self.deMarking = QCheckBox(
            literal_ampersand(
                QApplication.translate("tilauscope_devices", "Enable automatic Dry End detection & marking"))
        )
        self.deMarking.setChecked(auto['dry_end'])
        self.deMarking.setToolTip(
            QApplication.translate(
                "tilauscope_devices",
                "Thermodynamic multi-signal detection: RoR_BT/RoR_ET ratio convergence, "
                "Δgap slope, BT progress toward Dry End target set in Phases. "
                "Agtron is used as a bonus signal when a color device is configured."
            )
        )
        de_g.addWidget(self.deMarking, 0, 0, 1, 2)
        layout.addWidget(de_group)

        layout.addStretch()

    # ─────────────────────────────────────────────────────────────────────────
    # TAB 4 — INTEGRATIONS
    # ─────────────────────────────────────────────────────────────────────────

    def _setup_integrations_tab(self) -> None:
        scroll = _scrollable(self._integrations_tab)
        layout = scroll.widget().layout()

        # ── MQTT ──────────────────────────────────────────────────────────
        layout.addWidget(_section_label("MQTT"))
        mqtt_group = QGroupBox(QApplication.translate("tilauscope_devices", "MQTT Broker"))
        mqtt_layout = QFormLayout(mqtt_group)

        self.mqttBrokerEdit  = QLineEdit(self.aw.mqttConfig.broker_url)
        self.mqttPortSpin    = QSpinBox()
        self.mqttPortSpin.setRange(1, 65535)
        self.mqttPortSpin.setValue(self.aw.mqttConfig.port)
        # A spin box expands horizontally by default and would take the whole row,
        # leaving the label next to it clipped: five digits is all it ever needs.
        self.mqttPortSpin.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self.mqttPortSpin.setMinimumWidth(_MQTT_SPIN_W)
        # TLS and protocol version are handled by the underlying transport; the
        # certificate is checked against the system CA bundle, so a self-signed
        # broker certificate is rejected — there is no "accept anyway" here.
        self.mqttTlsCheck = QCheckBox(
            QApplication.translate("tilauscope_devices", "TLS (encrypted)")
        )
        self.mqttTlsCheck.setChecked(self.aw.mqttConfig.tls)
        self.mqttTlsCheck.setToolTip(QApplication.translate(
            "tilauscope_devices",
            "Encrypts the link to the broker. The broker certificate must be issued "
            "by a recognised authority; a self-signed certificate is refused."
        ))
        self.mqttTlsCheck.toggled.connect(self._mqtt_tls_toggled)
        # A squeezed check box clips its own text rather than refusing to shrink,
        # so the width its label needs is claimed explicitly — measured, because a
        # translated label is not the same length as the English one.
        self.mqttTlsCheck.setMinimumWidth(
            self.mqttTlsCheck.fontMetrics().horizontalAdvance(self.mqttTlsCheck.text())
            + _CHECKBOX_EXTRA_W
        )
        self.mqttTlsCheck.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        port_row = QHBoxLayout()
        port_row.setContentsMargins(0, 0, 0, 0)
        port_row.addWidget(self.mqttPortSpin)
        port_row.addWidget(self.mqttTlsCheck)
        port_row.addStretch()
        self._mqtt_port_row = QWidget()
        self._mqtt_port_row.setLayout(port_row)

        self.mqttProtocolCombo = QComboBox()
        for label in ("MQTT v3.1", "MQTT v3.1.1", "MQTT v5"):
            self.mqttProtocolCombo.addItem(label)
        self.mqttProtocolCombo.setCurrentIndex(
            min(max(self.aw.mqttConfig.protocol_version, 0), 2)
        )
        # macOS draws the popup as a top-level window that ignores the dialog QSS
        self.mqttProtocolCombo.setView(_styled_combo_view())
        style_combo_popup(self.mqttProtocolCombo)
        self.mqttProtocolCombo.setToolTip(QApplication.translate(
            "tilauscope_devices",
            "Version spoken to the broker. Leave on v3.1.1 unless the broker "
            "requires otherwise."
        ))

        self.mqttTopicEdit   = QLineEdit(self.aw.mqttConfig.topic)
        self.mqttUsernameEdit = QLineEdit(self.aw.mqttConfig.username)
        self.mqttPasswordEdit = QLineEdit(self.aw.mqttConfig.password)
        self.mqttPasswordEdit.setEchoMode(QLineEdit.EchoMode.Password)

        self.mqttTimeoutSpin = QDoubleSpinBox()
        self.mqttTimeoutSpin.setRange(0.5, 30.0)
        self.mqttTimeoutSpin.setSingleStep(0.5)
        self.mqttTimeoutSpin.setDecimals(1)
        self.mqttTimeoutSpin.setValue(self.aw.mqttConfig.connect_timeout)
        self.mqttTimeoutSpin.setSuffix(QApplication.translate("tilauscope_devices", " s"))
        self.mqttTimeoutSpin.setToolTip(QApplication.translate(
            "tilauscope_devices",
            "How long the broker is given to accept the connection before it is "
            "declared unreachable. A distant or encrypted broker needs more."
        ))
        self.mqttKeepaliveSpin = QSpinBox()
        self.mqttKeepaliveSpin.setRange(5, 600)
        self.mqttKeepaliveSpin.setValue(self.aw.mqttConfig.keepalive)
        self.mqttKeepaliveSpin.setSuffix(QApplication.translate("tilauscope_devices", " s"))
        self.mqttKeepaliveSpin.setToolTip(QApplication.translate(
            "tilauscope_devices",
            "Idle time after which the connection is checked. A short value detects "
            "a lost broker sooner but talks to it more often."
        ))
        _keepalive_label = QLabel(QApplication.translate("tilauscope_devices", "Keepalive:"))
        conn_row = QHBoxLayout()
        conn_row.setContentsMargins(0, 0, 0, 0)
        for _spin in (self.mqttTimeoutSpin, self.mqttKeepaliveSpin):
            _spin.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
            _spin.setMinimumWidth(_MQTT_SPIN_W)
        conn_row.addWidget(self.mqttTimeoutSpin)
        conn_row.addSpacing(12)
        conn_row.addWidget(_keepalive_label)
        conn_row.addWidget(self.mqttKeepaliveSpin)
        conn_row.addStretch()
        self._mqtt_conn_row = QWidget()
        self._mqtt_conn_row.setLayout(conn_row)

        # Polling: some gateways publish a value only when asked, or far too
        # slowly for a roast. Left empty, nothing is ever requested.
        self.mqttPollTopicEdit = QLineEdit(self.aw.mqttConfig.poll_topic)
        self.mqttPollTopicEdit.setPlaceholderText(
            "zwave/_CLIENTS/ZWAVE_GATEWAY-<name>/api/pollValue/set"
        )
        self.mqttPollIntervalSpin = QSpinBox()
        self.mqttPollIntervalSpin.setRange(0, 600)
        self.mqttPollIntervalSpin.setValue(self.aw.mqttConfig.poll_interval)
        self.mqttPollIntervalSpin.setSuffix(
            QApplication.translate("tilauscope_devices", " s")
        )
        self.mqttPollIntervalSpin.setSpecialValueText(
            QApplication.translate("tilauscope_devices", "off")
        )
        self.mqttPollIntervalSpin.setToolTip(QApplication.translate(
            "tilauscope_devices",
            "How often a reading is requested from the gateway. Below 10 seconds "
            "the network cannot keep up, so 10 seconds is used instead."
        ))

        self.mqttTestButton  = QPushButton(
            QApplication.translate("tilauscope_devices", "Test Connection")
        )
        self.mqttTestButton.setProperty('variant', 'outline')
        self.mqttTestButton.clicked.connect(self._test_mqtt_connection)

        mqtt_layout.addRow(QApplication.translate("tilauscope_devices", "Broker URL:"), self.mqttBrokerEdit)
        mqtt_layout.addRow(QApplication.translate("tilauscope_devices", "Port:"),       self._mqtt_port_row)
        mqtt_layout.addRow(QApplication.translate("tilauscope_devices", "Protocol:"),   self.mqttProtocolCombo)
        mqtt_layout.addRow(QApplication.translate("tilauscope_devices", "Topic:"),      self.mqttTopicEdit)
        mqtt_layout.addRow(QApplication.translate("tilauscope_devices", "Username:"),   self.mqttUsernameEdit)
        mqtt_layout.addRow(QApplication.translate("tilauscope_devices", "Password:"),   self.mqttPasswordEdit)
        mqtt_layout.addRow(QApplication.translate("tilauscope_devices", "Timeout:"),    self._mqtt_conn_row)
        mqtt_layout.addRow(QApplication.translate("tilauscope_devices", "Poll request topic:"), self.mqttPollTopicEdit)
        mqtt_layout.addRow(QApplication.translate("tilauscope_devices", "Poll every:"), self.mqttPollIntervalSpin)
        mqtt_layout.addRow("", self.mqttTestButton)

        # ── MQTT sensors ──────────────────────────────────────────────────
        # Sensor list lives with the broker it depends on. Editable in place and
        # without a live broker: the connection is only needed to probe a sensor.
        self._setup_mqtt_sensors(mqtt_layout)

        layout.addWidget(mqtt_group)

        # ── AI Provider ───────────────────────────────────────────────────
        layout.addWidget(_section_label(QApplication.translate("tilauscope_devices", "AI Provider")))
        ai_group = QGroupBox(QApplication.translate("tilauscope_devices", "AI Configuration"))
        ai_layout = QVBoxLayout(ai_group)
        ai_layout.setSpacing(8)

        self._ai_status_lbl = QLabel()
        self._ai_status_lbl.setWordWrap(True)
        self._ai_update_status_label()
        ai_layout.addWidget(self._ai_status_lbl)

        self._ai_configure_btn = QPushButton(
            QApplication.translate("tilauscope_devices", "Configure AI Provider…")
        )
        self._ai_configure_btn.setProperty('variant', 'outline')
        self._ai_configure_btn.clicked.connect(self._open_ai_provider_picker)
        ai_layout.addWidget(self._ai_configure_btn)
        layout.addWidget(ai_group)

        # ── Privacy ───────────────────────────────────────────────────────
        # Sits under the AI provider it governs: the disclosure names that
        # provider, so the way to be told again belongs next to the way to
        # change who is told about.
        layout.addWidget(_section_label(QApplication.translate("tilauscope_devices", "Privacy")))
        privacy_group = QGroupBox(QApplication.translate("tilauscope_devices", "What leaves this computer"))
        privacy_layout = QVBoxLayout(privacy_group)
        privacy_layout.setSpacing(8)

        privacy_intro = QLabel(QApplication.translate(
            "tilauscope_devices",
            "What leaves this computer does so only after you have been told, "
            "once, who receives it. You can ask to be told again."))
        privacy_intro.setWordWrap(True)
        privacy_layout.addWidget(privacy_intro)

        self._privacy_ai_lbl, self._privacy_ai_btn = self._privacy_row(
            privacy_layout,
            QApplication.translate("tilauscope_devices", "AI provider disclosure"),
            self._forget_ai_disclosure)
        self._privacy_geo_lbl, self._privacy_geo_btn = self._privacy_row(
            privacy_layout,
            QApplication.translate("tilauscope_devices", "Location lookup"),
            self._forget_geo_consent)
        self._privacy_update_labels()
        layout.addWidget(privacy_group)

        layout.addStretch()

    # ─────────────────────────────────────────────────────────────────────────
    # TAB 5 — PRINTING
    # ─────────────────────────────────────────────────────────────────────────

    def _setup_printing_tab(self) -> None:
        scroll = _scrollable(self._printing_tab)
        layout = scroll.widget().layout()
        self._add_label_size(layout)
        layout.addStretch()

    def _add_label_size(self, layout: QVBoxLayout) -> None:
        layout.addWidget(_section_label(QApplication.translate("tilauscope_devices", "Labels")))
        label_group = QGroupBox(literal_ampersand(
            QApplication.translate("tilauscope_devices", "Green bean & roasted bean labels")))
        lg = QFormLayout(label_group)

        self.labelSizeCombo = QComboBox()
        _label_size_view = QListView()
        _label_size_view.setStyleSheet(
            f"""
            QListView {{
                background-color: {THEME['BG']};
                color: {THEME['TEXT']};
                border: 1px solid {THEME['ACCENT']};
                border-radius: 4px;
                outline: none;
                padding: 2px;
            }}
            QListView::item {{
                background-color: {THEME['BG']};
                color: {THEME['TEXT']};
                padding: 4px 6px;
            }}
            QListView::item:selected {{
                background-color: {THEME['ACCENT']};
                color: {THEME['CRUST']};
            }}
            """
        )
        self.labelSizeCombo.setView(_label_size_view)
        style_combo_popup(self.labelSizeCombo)
        self.labelSizeCombo.setToolTip(
            QApplication.translate("tilauscope_devices",
                "Physical size the label PDF is generated at. Print at 100% (no "
                "\"fit to page\") so it comes out the printer at this exact size.")
        )
        # value is the "WxH" string persisted to QSettings and read
        # back by label_printer's _FontMixin._load_label_size(); 100x150 is the
        # reference size the whole label layout is authored against, so it's the
        # only choice that needs no geometric scaling.
        label_size_choices = [
            ("100x150", QApplication.translate("tilauscope_devices", "10 × 15 cm (standard pochette)")),
            ("70x90",   QApplication.translate("tilauscope_devices", "7 × 9 cm (compact pochette)")),
        ]
        for value, text in label_size_choices:
            self.labelSizeCombo.addItem(text, value)
        current = QSettings().value("tilauscope/label_size_mm", "100x150", type=str)
        idx = self.labelSizeCombo.findData(current)
        self.labelSizeCombo.setCurrentIndex(idx if idx >= 0 else 0)
        lg.addRow(QApplication.translate("tilauscope_devices", "Label size:"), self.labelSizeCombo)
        layout.addWidget(label_group)
        self._add_roast_label_template(layout)

    def _add_roast_label_template(self, layout: QVBoxLayout) -> None:
        """The roasted bean's 50 × 30 mm Niimbot label: one of five templates, each shown as it prints,
        and apart the blend label, which is not a choice."""
        import io
        from tilaucore import label_30mm
        from tilauscope.label_printer import ROAST_LABEL_TEMPLATE_KEY, paint_30mm

        group = QGroupBox(QApplication.translate("tilauscope_devices", "Roasted bean label — Niimbot 50 × 30 mm"))
        row = QHBoxLayout(group)
        row.setSpacing(10)
        self.roastLabelTemplateGroup = QButtonGroup(group)
        self.roastLabelTemplateGroup.setExclusive(True)
        current = label_30mm.template_of(
            QSettings().value(ROAST_LABEL_TEMPLATE_KEY, label_30mm.DEFAULT_TEMPLATE, type=str))

        def tr(text: tuple[str, str]) -> str:
            return QApplication.translate(*text)

        for template in label_30mm.TEMPLATES:
            button = QToolButton()
            button.setCheckable(True)
            button.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
            button.setText(tr(label_30mm.TEMPLATE_NAMES[template]))
            button.setToolTip(tr(label_30mm.TEMPLATE_HINTS[template]))
            button.setProperty("template", template)
            try:
                png = io.BytesIO()   # a copy: an ImageQt view outlives the Pillow buffer it reads
                paint_30mm(label_30mm.sample(template, tr)).save(png, "PNG")
                pixmap = QPixmap()
                pixmap.loadFromData(png.getvalue(), "PNG")
                button.setIcon(QIcon(pixmap))
                button.setIconSize(QSize(160, 100))
            except Exception as exc:  # noqa: BLE001 — a thumbnail that cannot be drawn leaves the name alone
                _log.warning("Roast label thumbnail %s not drawn: %s", template, exc)
            button.setStyleSheet(
                f"QToolButton {{ background: {THEME['BORDER']}; color: {THEME['TEXT']}; border: 3px solid transparent;"
                f" border-radius: 10px; padding: 8px; font-weight: 600; }}"
                f"QToolButton:hover {{ background: {THEME['SURFACE1']}; }}"
                f"QToolButton:checked {{ border-color: {THEME['MAUVE']}; }}")
            button.setChecked(template == current)
            self.roastLabelTemplateGroup.addButton(button)
            row.addWidget(button)
        # The blend label is not a choice: it prints from the Roasts tab when 2 or 3 roasts
        # are selected. Shown apart, after a rule, so it is known to exist.
        rule = QFrame()
        rule.setFixedWidth(1)
        rule.setStyleSheet(f"background: {THEME['SURFACE2']};")
        row.addWidget(rule)
        blend = QToolButton()
        blend.setToolButtonStyle(Qt.ToolButtonStyle.ToolButtonTextUnderIcon)
        blend.setText(QApplication.translate("tilauscope_devices", "Blend"))
        blend.setToolTip(QApplication.translate(
            "tilauscope_devices",
            "2 or 3 roasts mixed after roasting: select them in the Roasts tab, then the blend icon"))
        try:
            png = io.BytesIO()
            paint_30mm(label_30mm.blend_sample(tr)).save(png, "PNG")
            pixmap = QPixmap()
            pixmap.loadFromData(png.getvalue(), "PNG")
            blend.setIcon(QIcon(pixmap))
            blend.setIconSize(QSize(160, 100))
        except Exception as exc:  # noqa: BLE001 — a thumbnail that cannot be drawn leaves the name alone
            _log.warning("Blend label thumbnail not drawn: %s", exc)
        blend.setStyleSheet(
            f"QToolButton {{ background: {THEME['BORDER']}; color: {THEME['TEXT']}; border: 3px solid transparent;"
            f" border-radius: 10px; padding: 8px; font-weight: 600; }}")
        row.addWidget(blend)
        row.addStretch()
        layout.addWidget(group)

    # ─────────────────────────────────────────────────────────────────────────
    # FC detection labels
    # ─────────────────────────────────────────────────────────────────────────

    def _fc_half_c(self) -> float:
        """Spin value back to the stored °C frame."""
        v = float(self.fcHalfBandSpin.value())
        return v / 1.8 if self._fc_half_unit == 'F' else v

    def _refresh_fc_band_label(self) -> None:
        """Spell out the band the tolerance produces. Uses the same resolver as the
        detector, so the sentence cannot drift from what the roast will do."""
        unit = self._fc_half_unit
        half = float(self.fcHalfBandSpin.value())

        def _t(value: float) -> str:
            return f"{round(value)} °{unit}"

        try:
            target = float(self.aw.qmc.phases[2])
        except (IndexError, TypeError, ValueError):
            target = 0.0
        if target > 0.0:
            self.fcBandLbl.setText(QApplication.translate(
                "tilauscope_devices",
                "Target {0} — listens from {1}, marks from {2}, no later than {3}."
            ).format(_t(target), _t(target - half), _t(target), _t(target + half)))
            return
        # No target set: the detector falls back to the profession band (°C frame).
        fc_lo, fc_hi, band_lo, band_hi = resolve_fc_window(0.0, 0.0, self._fc_half_c())
        if unit == 'F':
            fc_lo, fc_hi, band_lo, band_hi = (
                v * 9.0 / 5.0 + 32.0 for v in (fc_lo, fc_hi, band_lo, band_hi))
        self.fcBandLbl.setText(QApplication.translate(
            "tilauscope_devices",
            "No target in Artisan → Phases — falling back to {0}–{1}: listens from {2}, "
            "marks from {3}, no later than {4}."
        ).format(_t(band_lo), _t(band_hi), _t(fc_lo), _t(band_lo), _t(fc_hi)))

    def _refresh_fc_status_label(self) -> None:
        """Name the two prerequisites the controls cannot show: a crack channel to
        bind to, and the dry-end mark the detector waits for."""
        qmc = self.aw.qmc
        try:
            bound = resolve_crack_channel(
                qmc.extraname1, qmc.extraname2, qmc.extratemp1, qmc.extratemp2) is not None
        except Exception:  # pylint: disable=broad-except
            bound = False
        if bound:
            self.fcStatusLbl.setText(QApplication.translate(
                "tilauscope_devices",
                "Runs once dry end is marked, using the crack counter found in your devices."
            ))
            self.fcStatusLbl.setStyleSheet(
                f"color: {THEME['SUBTEXT']}; font-size: 11px; font-style: italic;")
        else:
            self.fcStatusLbl.setText("⚠  " + QApplication.translate(
                "tilauscope_devices",
                "No crack counter among your devices — first crack will not be marked "
                "automatically. Add an acoustic crack channel in Devices; until then, "
                "mark first crack yourself."
            ))
            self.fcStatusLbl.setStyleSheet(
                f"color: {THEME['WARNING']}; font-size: 11px;")

    # ─────────────────────────────────────────────────────────────────────────
    # Table helpers
    # ─────────────────────────────────────────────────────────────────────────

    def _populate_airwave_pid_table(self) -> None:
        keys = list(self.aw.bleAirwavepidparms.keys())
        self.pid_table.setRowCount(len(keys))
        self.pid_table.setVerticalHeaderLabels(keys)
        mode_options = ["FAN", "STD", "EXT"]
        _ss  = _table_spinbox_style()
        _css = _table_combobox_style()
        for row, key in enumerate(keys):
            params = self.aw.bleAirwavepidparms[key]
            # colonne affichée -> emplacement stocké (0, 1, 3 et 6 sont retirés
            # de l'affichage mais conservés dans le tuple)
            for col, slot in enumerate((2, 4)):
                sb = QDoubleSpinBox()
                sb.setRange(0, 500)
                sb.setDecimals(0)
                sb.setValue(float(params[slot]))
                sb.setStyleSheet(_ss)
                self.pid_table.setCellWidget(row, col, sb)
            cb = QComboBox()
            cb.addItems(mode_options)
            cb.setCurrentText(str(params[5]))
            cb.setStyleSheet(_css)
            self.pid_table.setCellWidget(row, 2, cb)

    @staticmethod
    def _kept_pid_slot(previous: tuple | list, index: int, default: float) -> float:
        """Emplacement conservé dans le tuple mais plus affiché ni interprété."""
        try:
            return float(previous[index])
        except (IndexError, TypeError, ValueError):
            return default

    def _get_airwave_pid_data(self) -> dict:
        new_params = {}
        keys = list(self.aw.bleAirwavepidparms.keys())
        for row, key in enumerate(keys):
            widgets = [self.pid_table.cellWidget(row, c) for c in range(3)]
            if all(w is not None for w in widgets):
                previous = self.aw.bleAirwavepidparms[key]
                # Emplacements masqués (gains du correcteur déposé, l'ancien
                # « inlet target » et la rampe par phase) : reconduits tels
                # quels, jamais interprétés.
                keep = self._kept_pid_slot
                new_params[key] = (
                    keep(previous, 0, 0.0),
                    keep(previous, 1, 0.0),
                    float(widgets[0].value()),   # type: ignore[union-attr]
                    keep(previous, 3, 0.0),
                    int(widgets[1].value()),     # type: ignore[union-attr]
                    widgets[2].currentText(),    # type: ignore[union-attr]
                    keep(previous, 6, 0.25),
                )
        return new_params

    # ─────────────────────────────────────────────────────────────────────────
    # Background sensor detection
    #
    # While the SENSORS tab is active, the central TilauBLEScanner streams
    # advertisements; each group matches them by BLE name prefix and drives its
    # own combo + status pill. An assigned-but-absent device is never cleared —
    # only the 🗑 button unassigns it (written as None on Save, reversible via Cancel).
    # ─────────────────────────────────────────────────────────────────────────

    @staticmethod
    def _resolve_prefixes() -> "dict[str, str | tuple[str, ...]]":
        """BLE advertised-name prefixes per sensor, with literal fallbacks."""
        prefixes = {
            "ambient":   "TLSCAM",
            "airwave":   "AirWave ",
            "skywalker": ("TD5325A", "BLE_Host_Delta"),
            "c1":        "RoastSee C1",
            "aquagauge": "RoastSee AquaGauge",
            "moisture":  ("CoffMeter M1",),
            "niimbot":   ("B21", "B1-"),
            "scale":     ("ACAIAS-P", "ACAIA", "LUNAR-", "PROCHBT", "PEARLS", "PEARL-",
                          "CINCO", "PYXIS", "UMBRA", "COSMO-10", "COSMO-100"),
        }
        try:
            from tilauscope.tilauambient import TILAUAMBIENT_PREFIX
            prefixes["ambient"] = TILAUAMBIENT_PREFIX
        except Exception:  # pylint: disable=broad-except
            pass
        try:
            from tilauscope.difluid import AIRWAVE_PREFIX
            prefixes["airwave"] = AIRWAVE_PREFIX
        except Exception:  # pylint: disable=broad-except
            pass
        try:
            from tilauscope.tc4ble import SKYWALKER_PREFIX
            prefixes["skywalker"] = SKYWALKER_PREFIX
        except Exception:  # pylint: disable=broad-except
            pass
        try:
            from tilauscope.lebrewroastsee import AG_PREFIX
            prefixes["aquagauge"] = AG_PREFIX
        except Exception:  # pylint: disable=broad-except
            pass
        try:
            from tilauscope import colormeters
            prefixes["c1"] = colormeters.all_prefixes()
        except Exception:  # pylint: disable=broad-except
            pass
        try:
            from tilauscope import moisturemeters
            prefixes["moisture"] = moisturemeters.all_prefixes()
        except Exception:  # pylint: disable=broad-except
            pass
        try:
            from tilauscope.niimprint import NIIMBOT_PREFIX
            prefixes["niimbot"] = NIIMBOT_PREFIX
        except Exception:  # pylint: disable=broad-except
            pass
        try:
            from tilauscope.scales import all_prefixes
            prefixes["scale"] = all_prefixes()
        except Exception:  # pylint: disable=broad-except
            pass
        return prefixes  # type: ignore[return-value]

    def _no_device_text(self) -> str:
        return QApplication.translate("tilauscope_devices", "— no device —")

    def _sensor_cell(self, label: str, prefix: "str | tuple[str, ...]", combo: QComboBox,
                     name_attr: str, list_attr: str) -> QWidget:
        """Build the right-hand cell (status pill + 🗑 button) for one sensor
        row, register the group for background detection, and seed the combo
        from the persisted assignment."""
        g = _SensorGroup(label, prefix, combo, name_attr, list_attr)

        # Mocha-style the popup (macOS top-level popup ignores dialog QSS)
        combo.setView(_styled_combo_view())
        style_combo_popup(combo)
        # let the combo shrink to the available width (the long UUID no
        # longer forces the row wider than the dialog → no horizontal scrollbar);
        # the current text elides and the full id stays visible in the popup.
        combo.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Fixed)
        combo.setMinimumWidth(140)

        status = QLabel()
        status.setMinimumWidth(_SCAN_BTN_W)
        g.status = status

        # A static "scanning…" says nothing about being alive. The ring does,
        # and it is the same one every long operation in the app uses.
        spinner = TilauProgress(TilauProgress.RING, 12)
        spinner.setVisible(False)
        g.spinner = spinner

        trash = QPushButton("🗑")
        trash.setStyleSheet(_btn_trash())
        trash.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        trash.setToolTip(
            QApplication.translate("tilauscope_devices", "Forget this device (unassign)")
        )
        trash.clicked.connect(lambda _=False, gg=g: self._on_trash(gg))
        combo.activated.connect(lambda _=0, gg=g: self._on_user_selected(gg))

        self._seed_sensor_combo(g)
        self._sensor_groups.append(g)
        self._update_status(g)

        cell = QWidget()
        h = QHBoxLayout(cell)
        h.setContentsMargins(0, 0, 0, 0)
        h.setSpacing(6)
        h.addWidget(spinner)
        h.addWidget(status)
        h.addWidget(trash)
        return cell

    def _seed_sensor_combo(self, g: "_SensorGroup") -> None:
        """Seed a combo from the persisted assignment. A configured-but-offline
        device stays shown and selected so it is never lost."""
        combo = g.combo
        combo.blockSignals(True)
        combo.clear()
        assigned = getattr(self.aw, g.name_attr, None)
        if assigned:
            combo.addItem(f"{g.label} ({assigned})")
            g.was_assigned = True
        else:
            combo.addItem(self._no_device_text())
            g.was_assigned = False
        combo.setCurrentIndex(0)
        combo.blockSignals(False)

    @staticmethod
    def _combo_item_ids(combo: QComboBox) -> set:
        ids: set = set()
        for i in range(combo.count()):
            m = re.search(r'\(([^)]+)\)', combo.itemText(i))
            if m:
                ids.add(m.group(1).strip())
        return ids

    def _set_pill(self, status: "QLabel | None", text: str, color: str,
                  spinner=None, busy: bool = False) -> None:
        """Single place that writes a sensor status. Text and ring move
        together, so 'searching' never reads as 'stalled'."""
        if status is not None:
            status.setText(text)
            status.setStyleSheet(
                f"color:{color}; font-size:11px; font-weight:bold;"
                f" background:transparent;"
            )
        if spinner is not None:
            if busy:
                spinner.set_indeterminate()
            spinner.setVisible(busy)

    def _update_status(self, g: "_SensorGroup") -> None:
        """Refresh the status pill from the current selection + live sightings."""
        if self._hook_attempted and not self._bt_available:
            self._set_pill(
                g.status,
                QApplication.translate("tilauscope_devices", "⚠ bluetooth off"),
                THEME['WARNING'], g.spinner, False)
            return
        txt = g.combo.currentText()
        sel_id = None
        if txt != self._no_device_text():
            m = re.search(r'\(([^)]+)\)', txt)
            if m:
                sel_id = m.group(1).strip()
        if sel_id:
            if sel_id in g.seen:
                self._set_pill(
                    g.status,
                    QApplication.translate("tilauscope_common", "detected ✓"),
                    THEME['SUCCESS'], g.spinner, False)
            else:
                # Configured but not seen: the device may simply be off, so no
                # ring — a spinner that never stops reads as a stuck app.
                self._set_pill(
                    g.status,
                    QApplication.translate("tilauscope_common", "assigned"),
                    THEME['ACCENT'], g.spinner, False)
        elif g.seen:
            self._set_pill(
                g.status,
                f"{len(g.seen)} " + QApplication.translate("tilauscope_devices", "found ✓"),
                THEME['SUCCESS'], g.spinner, False)
        else:
            self._set_pill(
                g.status,
                QApplication.translate("tilauscope_devices", "scanning…"),
                THEME['SUBTEXT'], g.spinner, True)

    # ── scanner wiring (SENSORS tab lifetime) ──────────────────────────────

    def showEvent(self, event) -> None:  # noqa: ANN001, N802
        """Alone, DEVICES opens first: no tab change would start the search."""
        super().showEvent(event)
        try:
            if self._tabs.currentWidget() is self._sensors_tab:
                self._hook_scanner()
        except Exception as e:  # pylint: disable=broad-except
            _log.exception("TilauScope config: scanner hook on show failed: %s", e)

    @pyqtSlot(int)
    def _on_tab_changed(self, index: int) -> None:
        if self._tabs.widget(index) is self._sensors_tab:
            self._hook_scanner()
        else:
            self._unhook_scanner()

    def _hook_scanner(self) -> None:
        """Subscribe to the central BLE scanner. Reuse the BeanCave shell's
        scanner when present (single CBCentralManager on macOS); otherwise spin
        up a private one for the SENSORS tab's lifetime."""
        if self._scanner_hooked:
            return
        self._hook_attempted = True

        scanner = None
        bc = getattr(self.aw, "beancaveWindow", None)
        if bc is not None:
            scanner = getattr(bc, "_ble_scanner", None)

        if scanner is not None:
            # A running BeanCave scanner implies Bluetooth is available; do not
            # probe CoreBluetooth again (avoids CBCentralManager contention).
            self._bt_available = True
        else:
            try:
                from artisanlib.ble_port import bluetooth_enabled
                self._bt_available = bluetooth_enabled()
            except Exception:  # pylint: disable=broad-except
                self._bt_available = False
            if self._bt_available:
                try:
                    from tilauscope.tilau_ble_scanner import TilauBLEScanner
                    scanner = TilauBLEScanner(self)
                    scanner.start()
                    self._own_scanner = scanner
                except Exception as e:  # pylint: disable=broad-except
                    _log.exception("TilauScope config: private scanner start failed: %s", e)
                    scanner = None

        self._scanner = scanner
        if scanner is not None and hasattr(scanner, "devices_found"):
            try:
                scanner.devices_found.connect(self._on_devices_found)
                self._scanner_hooked = True
            except Exception as e:  # pylint: disable=broad-except
                _log.exception("TilauScope config: scanner hook failed: %s", e)

        for g in self._sensor_groups:
            self._update_status(g)

    def _unhook_scanner(self) -> None:
        if self._scanner is not None and self._scanner_hooked:
            try:
                self._scanner.devices_found.disconnect(self._on_devices_found)
            except Exception:  # pylint: disable=broad-except
                pass
        self._scanner_hooked = False
        if self._own_scanner is not None:
            try:
                self._own_scanner.stop()
            except Exception:  # pylint: disable=broad-except
                pass
            self._own_scanner = None
        self._scanner = None

    @pyqtSlot(list)
    def _on_devices_found(self, devices: list) -> None:
        """Slot on TilauBLEScanner.devices_found — match advertisements to rows
        by BLE name prefix and update each combo + status pill live."""
        try:
            from tilauscope.scales import model_for_advertisement, match_rule, is_scale_candidate
            from tilauscope import colormeters, moisturemeters
            for g in self._sensor_groups:
                for bd, _ad in devices:
                    name = getattr(bd, "name", None)
                    addr = getattr(bd, "address", None)
                    if g is self._scale_group:
                        name = name or getattr(_ad, "local_name", None)
                        uuids = getattr(_ad, "service_uuids", None)
                        model = model_for_advertisement(name, uuids)
                        if addr and model is not None:
                            g.seen.add(addr)
                            self._seen_names[addr] = name or ""
                            self._seen_scale_models[addr] = model.model_id
                            self._add_detected(g, addr)
                            if addr not in self._scale_logged:
                                self._scale_logged.add(addr)
                                _logd.debug("[%s] detected name=%s address=%s services=%s rule=%s",
                                            model.key, name, addr, uuids, match_rule(model, name))
                        elif addr and is_scale_candidate(name) and addr not in self._scale_logged:
                            self._scale_logged.add(addr)
                            _logd.debug("[scales] unrecognised candidate name=%s address=%s services=%s",
                                        name, addr, uuids)
                        continue
                    if g is self._color_group:
                        name = name or getattr(_ad, "local_name", None)
                        uuids = getattr(_ad, "service_uuids", None)
                        cmodel = colormeters.model_for_advertisement(name, uuids)
                        if addr and cmodel is not None:
                            g.seen.add(addr)
                            self._seen_names[addr] = name or ""
                            self._seen_color_models[addr] = cmodel.key
                            self._add_detected(g, addr)
                            if addr not in self._color_logged:
                                self._color_logged.add(addr)
                                _logd.debug("[%s] detected name=%s address=%s services=%s rule=%s",
                                            cmodel.key, name, addr, uuids,
                                            colormeters.match_rule(cmodel, name))
                        elif (addr and colormeters.is_color_meter_candidate(name)
                              and addr not in self._color_logged):
                            self._color_logged.add(addr)
                            _logd.debug("[colormeters] unrecognised candidate name=%s address=%s services=%s",
                                        name, addr, uuids)
                        continue
                    if g is self._moisture_group:
                        name = name or getattr(_ad, "local_name", None)
                        uuids = getattr(_ad, "service_uuids", None)
                        mmodel = moisturemeters.model_for_advertisement(name, uuids)
                        if addr and mmodel is not None:
                            g.seen.add(addr)
                            self._seen_names[addr] = name or ""
                            self._seen_moisture_models[addr] = mmodel.key
                            self._add_detected(g, addr)
                            if addr not in self._moisture_logged:
                                self._moisture_logged.add(addr)
                                _logd.debug("[%s] detected name=%s address=%s services=%s rule=%s",
                                            mmodel.key, name, addr, uuids,
                                            moisturemeters.match_rule(mmodel, name))
                        elif (addr and moisturemeters.is_moisture_meter_candidate(name)
                              and addr not in self._moisture_logged):
                            self._moisture_logged.add(addr)
                            _logd.debug("[moisturemeters] unrecognised candidate name=%s address=%s services=%s",
                                        name, addr, uuids)
                        continue
                    if name and addr and g.prefix and name.startswith(g.prefix):
                        g.seen.add(addr)
                        self._seen_names[addr] = name
                        self._add_detected(g, addr)
                if g.seen:
                    # mirror the candidate id list for the picker widget
                    try:
                        setattr(self.aw, g.list_attr, sorted(g.seen))
                    except Exception:  # pylint: disable=broad-except
                        pass
                self._maybe_autoselect(g)
                self._update_status(g)
            # surface everything else recognisable but not wired up
            self._scan_other_hardware(devices)
        except Exception as e:  # pylint: disable=broad-except
            _log.exception("TilauScope config: _on_devices_found failed: %s", e)

    def _add_detected(self, g: "_SensorGroup", address: str) -> None:
        """Add a newly seen device to the combo (dedup by address). Never
        removes the assigned item — the keep-assignment invariant holds."""
        if address in self._combo_item_ids(g.combo):
            return
        g.combo.blockSignals(True)
        g.combo.addItem(f"{g.label} ({address})")
        g.combo.blockSignals(False)

    def _maybe_autoselect(self, g: "_SensorGroup") -> None:
        """Auto-select a single detected device when nothing was assigned and the
        user has not intervened. Multiple detected → leave the choice open."""
        if g.cleared or g.user_touched or g.auto_done or g.was_assigned:
            return
        real = [i for i in range(g.combo.count())
                if g.combo.itemText(i) != self._no_device_text()]
        if len(real) == 1:
            g.combo.blockSignals(True)
            g.combo.setCurrentIndex(real[0])
            g.combo.blockSignals(False)
            g.auto_done = True

    def _on_trash(self, g: "_SensorGroup") -> None:
        """Explicit unassign: deselect the device and suppress auto-select for
        this group. Detected/assigned items are kept in the list so they stay
        re-selectable immediately (no wait for the next scan cycle). The None
        write happens on Save (reversible via Cancel)."""
        g.cleared = True
        g.user_touched = True
        g.was_assigned = False
        g.auto_done = True
        combo = g.combo
        no_dev = self._no_device_text()
        combo.blockSignals(True)
        if combo.itemText(0) != no_dev:
            combo.insertItem(0, no_dev)
        combo.setCurrentIndex(0)
        combo.blockSignals(False)
        self._update_status(g)

    def _on_user_selected(self, g: "_SensorGroup") -> None:
        g.user_touched = True
        if g.combo.currentText() != self._no_device_text():
            g.cleared = False
        self._update_status(g)

    # ── moisture meter key — verify against the live M1 ────────────────────
    def _set_moisture_key_status(self, text: str, colour: str) -> None:
        self._moisture_key_status.setStyleSheet(f"color:{colour}; font-size:11px; background:transparent;")
        self._moisture_key_status.setText(text)

    def _stop_moisture_probe(self) -> None:
        if getattr(self, "_mm_probe", None) is None and getattr(self, "_mm_probe_timer", None) is None:
            return
        if self._mm_probe_timer is not None:
            self._mm_probe_timer.stop()
            self._mm_probe_timer = None
        if self._mm_probe is not None:
            try:
                self._mm_probe.stop()
            except Exception:  # pylint: disable=broad-except
                pass
            self._mm_probe = None
        self.moistureVerifyBtn.setEnabled(True)

    @pyqtSlot()
    def _verify_moisture_key(self) -> None:
        """Test the pasted key: wake the detected M1 and decode one reading with it."""
        from tilauscope import moisturemeters
        text = self.moistureKeyEdit.text()
        if not moisturemeters.key_format_ok(text):
            self._set_moisture_key_status(
                QApplication.translate("tilauscope_devices", "32 hex characters expected."), THEME['WARNING'])
            return
        _m = re.search(r'\(([^)]+)\)', self.moistureMeterComboBox.currentText())
        address = _m.group(1) if _m and _BLE_ID_PATTERN.match(_m.group(1)) else None
        if address is None:
            self._set_moisture_key_status(
                QApplication.translate("tilauscope_devices", "Select the meter above first."), THEME['WARNING'])
            return
        self._stop_moisture_probe()
        self.moistureVerifyBtn.setEnabled(False)
        self._set_moisture_key_status(
            QApplication.translate("tilauscope_devices", "Testing — switch the meter on and keep it close…"),
            THEME['SUBTEXT'])
        try:
            from tilauscope.moisturemeters.difluid_m1 import DifluidM1
            self._mm_probe = DifluidM1(address, key=bytes.fromhex("".join(text.split())))
            self._mm_probe.connected_signal.connect(self._on_moisture_key_connected)
            self._mm_probe.reading_signal.connect(self._on_moisture_key_reading)
            self._mm_probe.start()
            self._mm_probe_timer = QTimer(self)
            self._mm_probe_timer.setSingleShot(True)
            self._mm_probe_timer.timeout.connect(self._on_moisture_key_timeout)
            # the search waits its turn: this tab's scan (3 s) and each paired device that is switched off
            # (10 s a try) hold the Bluetooth lock before it, then it needs up to 16 s of its own
            self._mm_probe_timer.start(45000)
        except Exception as exc:  # pylint: disable=broad-except
            _log.exception("moisture key verify failed to start: %s", exc)
            self._set_moisture_key_status(
                QApplication.translate("tilauscope_devices", "Could not start the test."), THEME['WARNING'])
            self._stop_moisture_probe()

    @pyqtSlot()
    def _on_moisture_key_connected(self) -> None:
        # the meter sends a reading only once its own button is pressed: ask for it, and leave time to measure
        self._set_moisture_key_status(
            QApplication.translate("tilauscope_common", "Fill the cup and press the button"), THEME['SUBTEXT'])
        # once: a meter that keeps dropping the link and coming back must not push the end of the test away
        if self._mm_probe_timer is not None and self._mm_probe_timer.interval() < 90000:
            self._mm_probe_timer.start(90000)

    @pyqtSlot(object)
    def _on_moisture_key_reading(self, reading) -> None:  # noqa: ANN001
        self._set_moisture_key_status(
            QApplication.translate("tilauscope_devices", "Key OK — read {0} %, {1} g/L, {2} °C").format(
                f"{reading.moisture_pct:.1f}" if reading.moisture_pct is not None else "–",
                f"{reading.density_gl:.0f}" if reading.density_gl is not None else "–",
                f"{reading.temperature_c:.1f}" if reading.temperature_c is not None else "–"),
            THEME['SUCCESS'])
        self._stop_moisture_probe()

    @pyqtSlot()
    def _on_moisture_key_timeout(self) -> None:
        self._set_moisture_key_status(
            QApplication.translate("tilauscope_devices",
                "No reading. Check the key, and that the meter is on and nearby."), THEME['WARNING'])
        self._stop_moisture_probe()

    # ── other hardware detected nearby (identify only, no linking) ─────────

    def _build_other_section(self, layout: QVBoxLayout) -> None:
        """Section at the bottom of the SENSORS tab that lists every nearby BLE
        device that is recognisable but not wired up — known third-party brands
        AND our own sensors seen but left unassigned. Fed live by the scanner;
        identification only, nothing is paired, linked or persisted."""
        layout.addSpacing(6)
        layout.addWidget(_section_label(
            QApplication.translate("tilauscope_devices", "Other hardware detected nearby")
        ))
        host = QWidget()
        vl = QVBoxLayout(host)
        vl.setContentsMargins(0, 0, 0, 0)
        vl.setSpacing(6)
        empty = QLabel(QApplication.translate(
            "tilauscope_devices",
            "nothing else recognised nearby — these are identified, not configured"))
        empty.setStyleSheet(
            f"color:{THEME['SUBTEXT']}; font-size:11px; font-style:italic;"
            f" background:transparent; padding:2px 0;"
        )
        vl.addWidget(empty)
        layout.addWidget(host)
        self._other_host = host
        self._other_layout = vl
        self._other_empty = empty

    def _assigned_ids(self) -> set:
        """BLE ids currently selected in the sensor combos (i.e. wired up)."""
        ids: set = set()
        no_dev = self._no_device_text()
        for g in self._sensor_groups:
            txt = g.combo.currentText()
            if txt and txt != no_dev:
                m = re.search(r'\(([^)]+)\)', txt)
                if m:
                    ids.add(m.group(1).strip())
        return ids

    def _classify_other(self, bd, ad) -> "tuple[str, str, bool] | None":
        """Return (label, signature, is_own) for a nearby device, or None if it
        is not recognisable. is_own=True → one of our sensors left unassigned."""
        name = getattr(bd, "name", None) or getattr(ad, "local_name", None) or ""
        # 1. one of our own sensors, matched by advertised-name prefix
        for g in self._sensor_groups:
            if g.prefix and name.startswith(g.prefix):
                return (g.label, name or "—", True)
        # 2. a known third-party Artisan BLE device (shared onboarding catalog)
        try:
            from tilauscope.onboarding import (
                _KNOWN_BLE_SIGNATURES, _ble_signature_match,
            )
        except Exception:  # pylint: disable=broad-except
            return None
        for label, prefix, service_uuid in _KNOWN_BLE_SIGNATURES:
            if _ble_signature_match(bd, ad, prefix, service_uuid):
                return (label, name or "—", False)
        return None

    def _scan_other_hardware(self, devices: list) -> None:
        """Accumulate recognisable nearby devices, then refresh the rows so only
        the ones not currently wired up are shown."""
        if self._other_layout is None:
            return
        for bd, ad in devices:
            addr = getattr(bd, "address", None) or getattr(bd, "name", None)
            if not addr or addr in self._other_seen:
                continue
            info = self._classify_other(bd, ad)
            if info is not None:
                self._other_seen[addr] = info
        self._refresh_other_rows()

    def _refresh_other_rows(self) -> None:
        """Show one row per recognisable device that is NOT currently assigned;
        drop rows for devices that just got wired up. Toggles the empty state."""
        if self._other_layout is None:
            return
        assigned = self._assigned_ids()
        visible = {a: info for a, info in self._other_seen.items() if a not in assigned}
        # remove rows that no longer belong (now assigned)
        for addr in list(self._other_rows.keys()):
            if addr not in visible:
                row = self._other_rows.pop(addr)
                row.setParent(None)
                row.deleteLater()
        # add rows for newly visible devices
        for addr, (label, sig, is_own) in visible.items():
            if addr not in self._other_rows:
                self._other_rows[addr] = self._add_other_row(label, sig, is_own)
        if self._other_empty is not None:
            self._other_empty.setVisible(not self._other_rows)

    def _add_other_row(self, label: str, signature: str, is_own: bool) -> QWidget:
        """Build a single identify-only row (dot · name · signature · tag)."""
        accent = THEME['WARNING'] if is_own else THEME['MAUVE']  # mauve for third-party
        tag_txt = (QApplication.translate("tilauscope_devices", "detected · not linked")
                   if is_own else
                   QApplication.translate("tilauscope_common", "recognised · not configured"))
        row = QFrame()
        row.setStyleSheet(
            f"background:{THEME['SURFACE']}; border:1px solid {THEME['BORDER']};"
            f" border-radius:9px;"
        )
        hl = QHBoxLayout(row)
        hl.setContentsMargins(12, 8, 12, 8)
        dot = QLabel("●")
        dot.setStyleSheet(f"color:{accent}; font-size:11px; background:transparent;")
        nl = QLabel(label)
        nl.setStyleSheet(
            f"color:{THEME['TEXT']}; font-size:13px; font-weight:600; background:transparent;")
        sig = QLabel(signature)
        sig.setStyleSheet(
            f"color:{THEME['SUBTEXT']}; font-size:11px;"
            f" background:transparent;")
        tag = QLabel(tag_txt)
        tag.setStyleSheet(
            f"color:{accent}; font-size:11px;"
            f" background:transparent;")
        hl.addWidget(dot)
        hl.addWidget(nl)
        hl.addSpacing(8)
        hl.addWidget(sig)
        hl.addStretch()
        hl.addWidget(tag)
        self._other_layout.addWidget(row)
        return row

    # ─────────────────────────────────────────────────────────────────────────
    # MQTT sensors
    # ─────────────────────────────────────────────────────────────────────────

    def _setup_mqtt_sensors(self, form_layout: QFormLayout) -> None:
        """Sensor table under the broker fields. Cells are edited in place; the
        stored list is rebuilt from the table when the dialog is applied."""
        from tilauscope.mqttbridge import TilauMqttPorts
        self._mqtt_ports = TilauMqttPorts(None)  # persistence only, no broker needed
        self._mqtt_sensors = self._mqtt_ports.load_mqtt_sensors()

        form_layout.addRow(_section_label(
            QApplication.translate("tilauscope_devices", "Sensors")
        ))

        self.mqtt_sensor_table = QTableWidget()
        self._mqtt_sensor_headers = [
            QApplication.translate("Label", "ID"),
            QApplication.translate("Label", "Topic"),
            QApplication.translate("Label", "Command"),
            QApplication.translate("tilauscope_devices", "Multiplier"),
            QApplication.translate("Label", "Divider"),
            QApplication.translate("Label", "Unit"),
        ]
        self.mqtt_sensor_table.setColumnCount(len(self._mqtt_sensor_headers))
        self.mqtt_sensor_table.setHorizontalHeaderLabels(self._mqtt_sensor_headers)
        header = self.mqtt_sensor_table.horizontalHeader()
        if header is not None:
            header.setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self._mqtt_cell_delegate = OpaqueCellDelegate(self.mqtt_sensor_table)
        self.mqtt_sensor_table.setItemDelegate(self._mqtt_cell_delegate)
        self.mqtt_sensor_table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self.mqtt_sensor_table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self.mqtt_sensor_table.setMinimumHeight(140)
        self._mqtt_power_hint = self._build_mqtt_power_hint()
        self._mqtt_name_note = QLabel()
        self._mqtt_name_note.setWordWrap(True)
        self._mqtt_name_note.setStyleSheet(
            f"color: {THEME['CRITICAL']}; font-size: 11px; background: transparent;")
        self._populate_mqtt_sensor_table()
        form_layout.addRow(self.mqtt_sensor_table)
        form_layout.addRow(self._mqtt_name_note)
        form_layout.addRow(self._mqtt_power_hint)
        self.mqtt_sensor_table.currentCellChanged.connect(self._mqtt_refresh_power_hint)
        self.mqtt_sensor_table.itemChanged.connect(self._mqtt_refresh_power_hint)
        self.mqtt_sensor_table.itemChanged.connect(self._mqtt_check_names)

        buttons = QWidget()
        btn_layout = QHBoxLayout(buttons)
        btn_layout.setContentsMargins(0, 0, 0, 0)
        self.mqttAddSensorButton = QPushButton(
            QApplication.translate("tilauscope_devices", "Add sensor")
        )
        self.mqttAddSensorButton.setProperty('variant', 'outline')
        self.mqttAddSensorButton.clicked.connect(self._mqtt_add_sensor_row)
        self.mqttDeleteSensorButton = QPushButton(
            QApplication.translate("Button", "Delete")
        )
        self.mqttDeleteSensorButton.setProperty('variant', 'outline')
        self.mqttDeleteSensorButton.clicked.connect(self._mqtt_delete_sensor_row)
        self.mqttCheckSensorButton = QPushButton(
            QApplication.translate("tilauscope_devices", "Check sensor")
        )
        self.mqttCheckSensorButton.setProperty('variant', 'outline')
        self.mqttCheckSensorButton.setToolTip(QApplication.translate(
            "tilauscope_devices",
            "Connect to the broker with the settings above and read the selected sensor once."
        ))
        self.mqttCheckSensorButton.clicked.connect(self._mqtt_check_sensor)
        btn_layout.addWidget(self.mqttAddSensorButton)
        btn_layout.addWidget(self.mqttDeleteSensorButton)
        btn_layout.addStretch()
        btn_layout.addWidget(self.mqttCheckSensorButton)
        form_layout.addRow(buttons)
        if self._alone:
            return   # the roast energy is TilauScope's

        self.mqttExtractorOnMeterCheck = QCheckBox(QApplication.translate(
            "tilauscope_devices", "Extractor is plugged into the roaster meter"))
        self.mqttExtractorOnMeterCheck.setToolTip(QApplication.translate(
            "tilauscope_devices", "Counts the extractor inside the roaster reading instead of adding it. "
                  "Applies from the next monitoring session, or now before START."))
        self.mqttExtractorOnMeterCheck.setChecked(
            QSettings().value(SETTING_EXTRACTOR_ON_ROASTER_METER, False, type=bool))
        form_layout.addRow(self.mqttExtractorOnMeterCheck)
        self._build_energy_estimate(form_layout)

    def _build_energy_estimate(self, form_layout: QFormLayout) -> None:
        """Where the roaster's energy comes from without a meter, read once at opening, and its
        Heater power when TilauScope's roaster database has no figures for it."""
        from tilauscope.roasters import HeatingType
        qmc = self.aw.qmc
        roaster = self._energy_roaster = str(getattr(self.aw, "tilau_roaster", "") or "")
        form_layout.addRow(_section_label(QApplication.translate("tilauscope_devices", "Without a meter")))
        status, detail = QLabel(), QLabel()
        for lbl in (status, detail):
            lbl.setWordWrap(True)
        detail.setStyleSheet(f"color: {THEME['SUBTEXT']};")
        self.heaterPowerSpin: QSpinBox | None = None
        record = self._roasters.get_by_display_name(roaster) if roaster else None
        source, watts, _exp, _curve = heater_estimate(self.aw, roaster, record)
        metered = ROASTER in resolve_sensors(self._mqtt_sensors.sensors)
        if metered:
            status.setText(QApplication.translate(
                "tilauscope_devices", '● A meter named "roaster" is set — it always comes first; '
                                     'the estimate only fills the moments it falls silent.'))
        elif source == SOURCE_CURVE:
            status.setText(QApplication.translate(
                "tilauscope_devices", "◑ Estimated from TilauScope's power curve for {0}").format(roaster))
        elif source == SOURCE_RATED:
            status.setText(QApplication.translate(
                "tilauscope_devices", "◑ Estimated from TilauScope's rated power for {0} ({1} kW)").format(
                    roaster, f"{(watts or 0) / 1000:g}"))
        elif source == HEATER_FROM_CONFIG:
            status.setText(QApplication.translate("tilauscope_devices", "◑ Estimated from the heater power below"))
        elif source == HEATER_FROM_ARTISAN:
            status.setText(QApplication.translate(
                "tilauscope_devices", "◑ Estimated from the heater Artisan rates for this roaster"))
            detail.setText(QApplication.translate("tilauscope_devices", "{0} · {1} kW · follows {2}").format(
                QApplication.translate("tilauscope_common", "Heater"), f"{(watts or 0) / 1000:.3g}", qmc.etypes[3]))
        else:
            status.setText(QApplication.translate(
                "tilauscope_devices", "○ No estimate for this roaster. Add a power meter above to track its energy."))
        form_layout.addRow(status)
        if detail.text():
            form_layout.addRow(detail)
        # TilauScope's own figures need none; a roaster that burns gas has no heater power to give.
        # With a meter, the heater power still fills the moments it falls silent.
        if (roaster and source not in (SOURCE_CURVE, SOURCE_RATED)
                and getattr(record, "heating_type", None) != HeatingType.GAS):
            self._heater_w = round(watts or 0)
            self.heaterPowerSpin = QSpinBox()
            self.heaterPowerSpin.setRange(0, max(20000, self._heater_w))
            self.heaterPowerSpin.setSingleStep(50)
            self.heaterPowerSpin.setValue(self._heater_w)
            self.heaterPowerSpin.setSuffix(QApplication.translate("tilauscope_devices", " W"))
            self.heaterPowerSpin.setSpecialValueText(QApplication.translate("tilauscope_devices", "none"))
            self.heaterPowerSpin.setToolTip(QApplication.translate(
                "tilauscope_devices", "The power the heater draws at full burner, as on the roaster's rating plate. "
                                     "Without a meter, the roast energy is estimated from it and the burner setting."))
            form_layout.addRow(QApplication.translate("tilauscope_devices", "Heater power:"), self.heaterPowerSpin)

    def _set_mqtt_row_widgets(self, row: int, multiplier: float | None,
                              divider: float | None, unit: str) -> None:
        """Cell widgets of one sensor row: the two scaling factors and the unit."""
        _ss = _table_spinbox_style()
        for col, value in ((3, multiplier), (4, divider)):
            sb = QDoubleSpinBox()
            sb.setRange(0, 10000)
            sb.setDecimals(1)
            sb.setValue(1.0 if value is None else float(value))
            sb.setStyleSheet(_ss)
            self.mqtt_sensor_table.setCellWidget(row, col, sb)
        cb = QComboBox()
        for code, label in _MQTT_SENSOR_UNITS:
            cb.addItem(label, code)
        index = cb.findData(unit if unit in ("C", "F", "W") else "")
        cb.setCurrentIndex(max(index, 0))
        cb.setStyleSheet(_table_combobox_style())
        cb.currentIndexChanged.connect(self._mqtt_refresh_power_hint)
        cb.currentIndexChanged.connect(self._mqtt_check_names)
        cb.setToolTip(QApplication.translate(
            "tilauscope_devices",
            "Unit the sensor publishes in. A temperature is converted to the unit "
            "the application works in; W marks a power reading for the energy view; "
            "leave empty for anything else."
        ))
        self.mqtt_sensor_table.setCellWidget(row, 5, cb)

    def _build_mqtt_power_hint(self) -> QWidget:
        """Under the table: for a row that reads power, one tap names it with the
        energy view's reserved id and sets its unit — nothing to type."""
        hint = QWidget()
        lay = QHBoxLayout(hint)
        lay.setContentsMargins(0, 0, 0, 0)
        lay.setSpacing(8)
        lbl = QLabel(QApplication.translate("tilauscope_devices", "Power reading detected."))
        lbl.setStyleSheet(f"color: {THEME['SUBTEXT']};")
        lay.addWidget(lbl)
        lay.addStretch(1)
        for reserved, text in (
                ("roaster", QApplication.translate("tilauscope_devices", "⚡ Use as roaster")),
                ("extractor", QApplication.translate("tilauscope_devices", "💨 Use as extractor"))):
            pill = QPushButton(text)
            pill.setProperty('variant', 'outline')
            pill.setCursor(Qt.CursorShape.PointingHandCursor)
            pill.setToolTip(QApplication.translate(
                "tilauscope_devices",
                "Names this sensor for the energy view and sets its unit to W"))
            pill.clicked.connect(lambda _=False, r=reserved: self._mqtt_use_as_power(r))
            lay.addWidget(pill)
        hint.hide()
        return hint

    def _mqtt_row_reads_power(self, row: int) -> bool:
        if row < 0:
            return False
        item = self.mqtt_sensor_table.item(row, 1)
        topic = item.text().strip().lower() if item is not None else ""
        cb = self.mqtt_sensor_table.cellWidget(row, 5)
        unit = str(cb.currentData() or "") if isinstance(cb, QComboBox) else ""
        return unit == "W" or topic.endswith("/power")

    def _mqtt_refresh_power_hint(self, *_args: object) -> None:
        hint = getattr(self, "_mqtt_power_hint", None)
        if hint is not None:
            hint.setVisible(self._mqtt_row_reads_power(self.mqtt_sensor_table.currentRow()))

    def _mqtt_use_as_power(self, reserved: str) -> None:
        table = self.mqtt_sensor_table
        row = table.currentRow()
        if row < 0:
            return
        # the name moves: the row that held it is left to be named again
        held = [r for r in range(table.rowCount())
                if r != row and name_key(self._mqtt_cell_text(r, 0)) == reserved]
        item = table.item(row, 0)
        if item is None:
            item = QTableWidgetItem("")
            table.setItem(row, 0, item)
        item.setText(reserved)
        cb = table.cellWidget(row, 5)
        if isinstance(cb, QComboBox):
            cb.setCurrentIndex(max(cb.findData("W"), 0))
        for r in held:
            other = table.item(r, 0)
            if other is not None:
                other.setText("")
        if held:
            table.setCurrentCell(held[0], 0)
            table.editItem(table.item(held[0], 0))
            self._mqtt_name_note.setText(QApplication.translate(
                "tilauscope_devices", 'Name this sensor — "{0}" moved to the row you chose.').format(reserved))
            self._mqtt_name_note.setVisible(True)

    def _mqtt_row_unit(self, row: int) -> str:
        cb = self.mqtt_sensor_table.cellWidget(row, 5)
        return str(cb.currentData() or "") if isinstance(cb, QComboBox) else ""

    def _mqtt_cell_text(self, row: int, col: int) -> str:
        item = self.mqtt_sensor_table.item(row, col)
        return item.text().strip() if item is not None else ""

    def _mqtt_check_names(self, *_args: object) -> None:
        """Mark in red the IDs another row carries too, and say it under the table;
        number the rows, the energy view's meters by their symbol instead."""
        table = self.mqtt_sensor_table
        ids = [self._mqtt_cell_text(row, 0) for row in range(table.rowCount())]
        shared = duplicate_names(ids)
        rows = [SimpleNamespace(id=ids[r], topic=self._mqtt_cell_text(r, 1), unit=self._mqtt_row_unit(r), row=r)
                for r in range(table.rowCount())]
        meters = {sensor.row: name for name, sensor in resolve_sensors(rows).items()}
        table.blockSignals(True)   # a colour change is an itemChanged too
        for row, sensor_id in enumerate(ids):
            item = table.item(row, 0)
            if item is not None:
                item.setData(Qt.ItemDataRole.ForegroundRole,
                             QColor(THEME['CRITICAL']) if name_key(sensor_id) in shared else None)
            header = QTableWidgetItem(str(row + 1))
            if meters.get(row) == "roaster":
                header.setText("⚡")
                header.setToolTip(QApplication.translate(
                    "tilauscope_devices", "Used as the roaster meter for energy"))
            elif meters.get(row) == "extractor":
                header.setText("💨")
                header.setToolTip(QApplication.translate(
                    "tilauscope_devices", "Used as the extractor meter for energy"))
            table.setVerticalHeaderItem(row, header)
        table.blockSignals(False)
        name = next((sensor_id for sensor_id in ids if name_key(sensor_id) in shared), None)
        if name is not None:
            self._mqtt_name_note.setText(QApplication.translate(
                "tilauscope_devices",
                '⚠ Two sensors are named "{0}" — rename one. Until then, neither is used '
                'for energy and its curve may show the other.').format(name))
        self._mqtt_name_note.setVisible(name is not None)

    def _mqtt_names_ready(self) -> bool:
        """Every sensor row with a topic has a name no other row carries; otherwise say which, and stay."""
        table = self.mqtt_sensor_table
        rows = [(self._mqtt_cell_text(r, 0), self._mqtt_cell_text(r, 1)) for r in range(table.rowCount())]
        shared = duplicate_names(sensor_id for sensor_id, _topic in rows)
        for r, (sensor_id, topic) in enumerate(rows):
            if topic and not sensor_id:
                text = QApplication.translate(
                    "tilauscope_devices", "This sensor has no name. Name it, then save again.")
            elif name_key(sensor_id) in shared:
                text = QApplication.translate(
                    "tilauscope_devices", 'Two sensors are named "{0}". Rename one, then save again.'
                ).format(sensor_id)
            else:
                continue
            self._tabs.setCurrentWidget(self._integrations_tab)
            table.selectRow(r)
            table.scrollToItem(table.item(r, 0) or table.item(r, 1))
            show_styled_message(self, QApplication.translate("tilauscope_devices", "Sensors"),
                                text, QMessageBox.Icon.Warning)
            return False
        return True

    def _populate_mqtt_sensor_table(self) -> None:
        sensors = self._mqtt_sensors.sensors
        self.mqtt_sensor_table.setRowCount(len(sensors))
        for row, sensor in enumerate(sensors):
            for col, value in enumerate((sensor.id, sensor.topic, sensor.command)):
                self.mqtt_sensor_table.setItem(row, col, QTableWidgetItem(value or ""))
            self._set_mqtt_row_widgets(row, sensor.multiplier, sensor.divider, sensor.unit)
        self._mqtt_check_names()

    def _get_mqtt_sensor_data(self) -> 'MQTTSensorConfig':
        """Rebuild the sensor list from the table. Rows without an id or a topic
        are dropped: they are half-typed rows, not sensors."""
        from tilauscope.tilauscope_types import MQTTSensor, MQTTSensorConfig
        sensors: list[MQTTSensor] = []
        for row in range(self.mqtt_sensor_table.rowCount()):
            def _text(col: int, row: int = row) -> str:
                item = self.mqtt_sensor_table.item(row, col)
                return item.text().strip() if item is not None else ""
            def _num(col: int, row: int = row) -> float:
                w = self.mqtt_sensor_table.cellWidget(row, col)
                return float(w.value()) if isinstance(w, QDoubleSpinBox) else 1.0
            def _unit(row: int = row) -> str:
                w = self.mqtt_sensor_table.cellWidget(row, 5)
                return str(w.currentData() or "") if isinstance(w, QComboBox) else ""
            sensor_id, topic = _text(0), _text(1)
            if not sensor_id or not topic:
                continue
            sensors.append(MQTTSensor(
                id=sensor_id,
                topic=topic,
                command=_text(2),
                multiplier=_num(3),
                divider=_num(4),
                unit=_unit(),
            ))
        return MQTTSensorConfig(sensors=sensors)

    @pyqtSlot()
    def _mqtt_add_sensor_row(self) -> None:
        row = self.mqtt_sensor_table.rowCount()
        self.mqtt_sensor_table.insertRow(row)
        for col in range(3):
            self.mqtt_sensor_table.setItem(row, col, QTableWidgetItem(""))
        self._set_mqtt_row_widgets(row, 1.0, 1.0, "")
        self.mqtt_sensor_table.selectRow(row)
        self.mqtt_sensor_table.editItem(self.mqtt_sensor_table.item(row, 0))

    @pyqtSlot()
    def _mqtt_delete_sensor_row(self) -> None:
        row = self.mqtt_sensor_table.currentRow()
        if row < 0:
            return
        self.mqtt_sensor_table.removeRow(row)
        self._mqtt_check_names()

    @pyqtSlot()
    def _mqtt_check_sensor(self) -> None:
        """Probe the selected row against a short-lived connection built from the
        broker fields as currently typed, so a sensor can be verified before the
        settings have ever been saved."""
        from tilauscope.mqttbridge import TilauscopeMQTTClient, TilauMqttPorts
        row = self.mqtt_sensor_table.currentRow()
        if row < 0:
            show_styled_message(
                self,
                QApplication.translate("tilauscope_devices", "Check sensor"),
                QApplication.translate("tilauscope_devices", "Select a sensor row first."),
                QMessageBox.Icon.Warning,
            )
            return
        candidates = self._get_mqtt_sensor_data().sensors
        item = self.mqtt_sensor_table.item(row, 0)
        sensor_id = item.text().strip() if item is not None else ""
        sensor = next((s for s in candidates if s.id == sensor_id), None)
        if sensor is None:
            show_styled_message(
                self,
                QApplication.translate("tilauscope_devices", "Check sensor"),
                QApplication.translate("tilauscope_devices", "This row needs an ID and a topic before it can be checked."),
                QMessageBox.Icon.Warning,
            )
            return

        client = TilauscopeMQTTClient(self._mqtt_config_from_form(), self.aw)
        result = None
        try:
            if client.start() and client.wait_connected():
                # same conversion the sampling loop applies, so the reported
                # figure is the one that will be recorded
                result = TilauMqttPorts(client).check_sensor(sensor, mode=self.aw.qmc.mode)
        except Exception as e:  # noqa: BLE001
            _log.error("MQTT sensor check failed: %s", e)
        finally:
            client.stop()

        if result is not None and result.ok:
            show_styled_message(
                self,
                QApplication.translate("tilauscope_devices", "MQTT Sensor OK"),
                QApplication.translate("tilauscope_devices", "Value read for {0}: {1} {2}").format(
                    sensor.id, result.value,
                    "W" if sensor.unit == "W" else f"°{self.aw.qmc.mode}" if sensor.unit else "").strip(),
            )
        else:
            detail = "" if result is None else f"{result.error.name} — {result.message or ''}"
            show_styled_message(
                self,
                QApplication.translate("tilauscope_devices", "MQTT Sensor Check Failed"),
                QApplication.translate(
                    "tilauscope_devices",
                    "No value could be read for {0}.\n{1}\n\nThe sensor is kept: a topic that is silent right now may still be valid."
                ).format(sensor.id, detail),
                QMessageBox.Icon.Warning,
            )

    # ─────────────────────────────────────────────────────────────────────────
    # MQTT test
    # ─────────────────────────────────────────────────────────────────────────

    @pyqtSlot()
    def _mqtt_config_from_form(self) -> 'MQTTConfig':
        """Broker settings exactly as typed, without waiting for OK — both the
        connection test and the sensor check work on what is on screen."""
        from tilauscope.mqttbridge import MQTTConfig
        config = MQTTConfig(
            broker_url=self.mqttBrokerEdit.text(),
            port=self.mqttPortSpin.value(),
            topic=self.mqttTopicEdit.text(),
            tls=self.mqttTlsCheck.isChecked(),
            protocol_version=self.mqttProtocolCombo.currentIndex(),
            connect_timeout=self.mqttTimeoutSpin.value(),
            keepalive=self.mqttKeepaliveSpin.value(),
        )
        config.username = self.mqttUsernameEdit.text()
        # a test is not a save: the keychain keeps what OK last stored
        config.use_password_for_session(self.mqttPasswordEdit.text())
        return config

    def _mqtt_tls_toggled(self, checked: bool) -> None:
        """Follow the standard port pair when TLS is switched, but only while the
        port still holds the default of the other mode — a port typed by hand is
        never overwritten."""
        if checked and self.mqttPortSpin.value() == _MQTT_PORT_PLAIN:
            self.mqttPortSpin.setValue(_MQTT_PORT_TLS)
        elif not checked and self.mqttPortSpin.value() == _MQTT_PORT_TLS:
            self.mqttPortSpin.setValue(_MQTT_PORT_PLAIN)

    def _test_mqtt_connection(self) -> None:
        from tilauscope.mqttbridge import TilauscopeMQTTClient
        mqtt_client = TilauscopeMQTTClient(self._mqtt_config_from_form(), self.aw)
        connected = mqtt_client.start() and mqtt_client.wait_connected()
        mqtt_client.stop()
        if connected:
            show_styled_message(
                self,
                QApplication.translate("tilauscope_devices", "MQTT Connection Test"),
                QApplication.translate("tilauscope_devices", "Connection to MQTT broker successful!"),
            )
        else:
            show_styled_message(
                self,
                QApplication.translate("tilauscope_devices", "MQTT Connection Test"),
                QApplication.translate("tilauscope_devices", "Failed to connect to MQTT broker."),
                QMessageBox.Icon.Warning,
            )

    # ─────────────────────────────────────────────────────────────────────────
    # AI helpers
    # ─────────────────────────────────────────────────────────────────────────

    def _ai_update_status_label(self) -> None:
        cfg = self.aw.tilau_aiConfig
        if cfg.is_configured:
            key_hint = "●●●●●●" + cfg.apikey[-4:] if len(cfg.apikey) > 4 else "●●●●●●"
            text = (
                f"<b>{cfg.provider_name}</b> — {cfg.engine}<br>"
                f"<span style='color:grey;font-size:10px;'>Key: {key_hint}</span>"
            )
        else:
            text = (
                f"<span style='color:{THEME['WARNING']};'>"
                + QApplication.translate("tilauscope_devices", "Not configured — AI features disabled")
                + "</span>"
            )
        self._ai_status_lbl.setText(text)
        self._ai_status_lbl.setTextFormat(Qt.TextFormat.RichText)

    @pyqtSlot()
    def _open_ai_provider_picker(self) -> None:
        from tilauscope.ai_support import AIProviderPickerDialog
        before = (getattr(self.aw.tilau_aiConfig, "client_id", ""),
                  getattr(self.aw.tilau_aiConfig, "engine", ""))
        dlg = AIProviderPickerDialog(self.aw.tilau_aiConfig, self)
        if dlg.exec() == QDialog.DialogCode.Accepted:
            self.aw.tilau_aiConfig = dlg.result_config
            if hasattr(self.aw, "tilau_ai_service"):
                self.aw.tilau_ai_service.ai_config = self.aw.tilau_aiConfig
            after = (getattr(dlg.result_config, "client_id", ""),
                     getattr(dlg.result_config, "engine", ""))
            if after != before:
                # A new recipient, or a new model at the same one: the operator
                # is told again rather than inheriting an answer about someone
                # else.
                from tilauscope.tilau_privacy_ui import forget_ai_disclosure
                forget_ai_disclosure()
            self._ai_update_status_label()
            self._privacy_update_labels()

    # ── Privacy section ──────────────────────────────────────────────────────

    def _privacy_row(self, parent_layout, title: str, on_forget):
        """One consent line: what it is, where it stands, and how to undo it."""
        row = QHBoxLayout()
        row.addWidget(QLabel(title))
        row.addStretch()
        value = QLabel()
        value.setTextFormat(Qt.TextFormat.RichText)
        row.addWidget(value)
        btn = QPushButton(QApplication.translate("tilauscope_devices", "Ask me again"))
        btn.setProperty('variant', 'outline')
        btn.clicked.connect(on_forget)
        row.addWidget(btn)
        parent_layout.addLayout(row)
        return value, btn

    def _privacy_update_labels(self) -> None:
        """Nothing granted yet means nothing to forget — the button says so by
        being unavailable rather than by doing nothing."""
        from tilauscope.tilau_privacy_ui import (
            acknowledged_ai_provider, geo_consent_granted,
        )
        provider = acknowledged_ai_provider()
        if provider:
            name = provider
            try:
                from tilauscope.ai_support import _CLIENT_ID_TO_PROVIDER
                name = _CLIENT_ID_TO_PROVIDER.get(provider, provider.capitalize())
            except Exception:  # noqa: BLE001
                pass
            self._privacy_ai_lbl.setText(
                f"<span style='color:{THEME['SUCCESS']};'>"
                + QApplication.translate("tilauscope_devices",
                                         "acknowledged for {0}").format(name)
                + "</span>")
        else:
            self._privacy_ai_lbl.setText(
                f"<span style='color:{THEME['SUBTEXT']};'>"
                + QApplication.translate("tilauscope_devices", "not asked yet")
                + "</span>")
        self._privacy_ai_btn.setEnabled(bool(provider))

        granted = geo_consent_granted()
        if granted:
            self._privacy_geo_lbl.setText(
                f"<span style='color:{THEME['SUCCESS']};'>"
                + QApplication.translate("tilauscope_devices", "allowed")
                + "</span>")
        else:
            self._privacy_geo_lbl.setText(
                f"<span style='color:{THEME['SUBTEXT']};'>"
                + QApplication.translate("tilauscope_devices", "not asked yet")
                + "</span>")
        self._privacy_geo_btn.setEnabled(granted)

    @pyqtSlot()
    def _forget_ai_disclosure(self) -> None:
        from tilauscope.tilau_privacy_ui import forget_ai_disclosure
        forget_ai_disclosure()
        self._privacy_update_labels()

    @pyqtSlot()
    def _forget_geo_consent(self) -> None:
        from tilauscope.tilau_privacy_ui import forget_geo_consent
        forget_geo_consent()
        self._privacy_update_labels()

    # ─────────────────────────────────────────────────────────────────────────
    # Ok / Cancel
    # ─────────────────────────────────────────────────────────────────────────

    _SLIDER_VIS_BACKUP_KEY = "tilauscope/slider_vis_backup"

    def _apply_roaster_slider_visibilities(self) -> None:
        """Apply the explicit read-only flag (devices.py checkbox →
        aw.tilau_roaster_readonly) to Artisan's slider visibilities:
          - read-only ticked  → snapshot the current config once, then disable
            all control sliders ([0,0,0,0]) (monitoring only);
          - read-only unticked → restore the snapshot taken when it was ticked
            (no clobber of the operator's manual slider setup); if there is no
            snapshot, leave the configuration untouched.
        The AirWave / Damper (idx 2) is governed separately by
        _apply_airwave_damper_mapping(), which re-claims it after this runs.
        Refreshes the Artisan slider dock and the TilauScope panel (if open)."""
        aw = self.aw
        try:
            n = len(aw.eventslidervisibilities)
            readonly = bool(getattr(aw, "tilau_roaster_readonly", False))
            s = QSettings()
            key = self._SLIDER_VIS_BACKUP_KEY
            if readonly:
                if not s.contains(key):  # snapshot once, on entering read-only
                    s.setValue(key, ",".join(str(int(v)) for v in aw.eventslidervisibilities))
                aw.eventslidervisibilities = [0] * n
            else:
                backup = s.value(key, "", type=str)
                if backup:
                    try:
                        vals = [int(x) for x in str(backup).split(",") if x != ""]
                    except ValueError:
                        vals = [1] * n
                    if len(vals) < n:
                        vals = vals + [1] * (n - len(vals))
                    aw.eventslidervisibilities = vals[:n]
                    s.remove(key)
                # no snapshot → leave the config exactly as the operator set it

            # Apply per-slider visibility WITHOUT forcing the Artisan slider
            # dock open or closed: that overall shown/hidden state is the user's
            # own choice (Artisan View menu) and must be preserved.
            aw.updateSlidersProperties()

            # Mirror onto the TilauScope panel if it is currently open
            tsm = getattr(aw, "tilauscope_main", None)
            if tsm is not None and hasattr(tsm, "_apply_slider_visibility_mirror"):
                tsm._apply_slider_visibility_mirror()
        except Exception:
            _logd.exception("TilauScope: _apply_roaster_slider_visibilities failed")

    def _apply_airwave_damper_mapping(self) -> None:
        apply_airwave_damper_mapping(self.aw)

    @pyqtSlot()
    def _pair_phone(self) -> None:
        # open the desktop pairing modal (QR + device list + revoke)
        host = getattr(self.aw, 'tilau_web_host', None)
        if host is None or not host.control_active():
            show_styled_message(
                self,
                QApplication.translate("tilauscope_devices", "Remote control is off"),
                QApplication.translate("tilauscope_devices",
                    "Enable remote control, click OK, restart TilauScope, then pair a phone."),
            )
            return
        from tilauscope.pairing_dialog import PairingDialog
        port = QSettings().value('tilauscope/remote_port', 8765, type=int)
        PairingDialog(host, port, self).exec()

    def _setup_beancave_tab(self) -> None:
        """Directories used by BeanCave and by the roast-history tools."""
        scroll = _scrollable(self._beancave_tab)
        layout = scroll.widget().layout()
        layout.addWidget(_section_label(
            QApplication.translate("tilauscope_devices", "BeanCave files")
        ))

        explanation = QLabel(QApplication.translate(
            "tilauscope_devices",
            "Choose where the green-bean database and the Artisan roast logs (.alog) are stored."
        ))
        explanation.setWordWrap(True)
        explanation.setProperty('variant', 'secondary')
        layout.addWidget(explanation)

        group = QGroupBox(QApplication.translate("tilauscope_devices", "Directories"))
        form = QFormLayout(group)
        form.setFieldGrowthPolicy(QFormLayout.FieldGrowthPolicy.AllNonFixedFieldsGrow)
        settings = QSettings()
        alog_dir = settings.value("alogDirectory", "", str) or ""
        beancave_dir = settings.value("beancaveDirectory", alog_dir, str) or ""

        self.beancaveDirectoryEdit = self._directory_row(
            form,
            QApplication.translate("tilauscope_devices", "BeanCave database:"),
            beancave_dir,
            "beancave",
        )
        self.alogDirectoryEdit = self._directory_row(
            form,
            QApplication.translate("tilauscope_devices", "Roast logs (.alog):"),
            alog_dir,
            "alog",
        )
        layout.addWidget(group)

        layout.addWidget(_section_label(
            QApplication.translate("tilauscope_devices", "Currency")
        ))
        money_group = QGroupBox(QApplication.translate("tilauscope_devices", "Purchase prices"))
        money_form = QFormLayout(money_group)
        self.currencyCombo = QComboBox()
        codes = list(CURRENCIES)
        current = currency_code()
        if current not in codes:
            codes.insert(0, current)
        for code in codes:
            self.currencyCombo.addItem(f"{code} — {CURRENCIES.get(code, code)}", code)
        self.currencyCombo.setCurrentIndex(self.currencyCombo.findData(current))
        style_combo_popup(self.currencyCombo)
        self.currencyCombo.setToolTip(QApplication.translate(
            "tilauscope_devices",
            "Currency of the green-bean prices and of the roast and stock costs shown in BeanCave."))
        money_form.addRow(_field_label(QApplication.translate("tilauscope_devices", "Currency:")),
                          self.currencyCombo)
        layout.addWidget(money_group)
        if self._alone:
            # TilauScope keeps these in GENERAL and PRINTING, tabs BeanCave alone does not have.
            layout.addWidget(_section_label(QApplication.translate("Label", "Roaster")))
            roaster_group = QGroupBox(QApplication.translate("tilauscope_devices", "Machine Profile"))
            roaster_form = QFormLayout(roaster_group)
            self.tilauRoaster = self._roaster_combo()
            roaster_form.addRow(_field_label(QApplication.translate("tilauscope_devices", "Model:")),
                                self.tilauRoaster)
            layout.addWidget(roaster_group)
            self._add_label_size(layout)
        layout.addStretch()

    def _directory_row(self, form: QFormLayout, label: str, value: str,
                       kind: str) -> QLineEdit:
        row = QWidget()
        row.setSizePolicy(QSizePolicy.Policy.Expanding, QSizePolicy.Policy.Fixed)
        row_layout = QHBoxLayout(row)
        row_layout.setContentsMargins(0, 0, 0, 0)
        edit = QLineEdit(value)
        edit.setReadOnly(True)
        edit.setPlaceholderText(QApplication.translate("tilauscope_devices", "Not configured"))
        button = QPushButton(QApplication.translate("tilauscope_common", "Choose…"))
        button.setProperty('variant', 'outline')
        button.clicked.connect(lambda _checked=False: self._choose_beancave_directory(kind, edit))
        row_layout.addWidget(edit, 1)
        row_layout.addWidget(button)
        form.addRow(_field_label(label), row)
        return edit

    def _choose_beancave_directory(self, kind: str, edit: QLineEdit) -> None:
        start = edit.text().strip()
        if not start or not Path(start).is_dir():
            start = QStandardPaths.writableLocation(
                QStandardPaths.StandardLocation.DocumentsLocation)
        title = (QApplication.translate("tilauscope_devices", "Select BeanCave directory")
                 if kind == "beancave" else
                 QApplication.translate("tilauscope_devices", "Select ALog directory"))
        directory = QFileDialog.getExistingDirectory(self, title, start)
        if not directory:
            return
        path = Path(directory)
        if not path.is_dir() or not os.access(directory, os.W_OK):
            show_styled_message(
                self,
                QApplication.translate("tilauscope_devices", "Invalid directory"),
                QApplication.translate(
                    "tilauscope_devices",
                    "Choose an existing directory where TilauScope has write permission."
                ),
                QMessageBox.Icon.Warning,
            )
            return
        edit.setText(directory)

    def _on_ok(self) -> None:
        aw = self.aw
        if not self._mqtt_names_ready():
            return
        self._unhook_scanner()  # stop background sensor detection
        _no_dev = self._no_device_text()  # explicit-unassign placeholder

        # ── BeanCave ──────────────────────────────────────────────────────
        settings = QSettings()
        settings.setValue("beancaveDirectory", self.beancaveDirectoryEdit.text().strip())
        _alog_dir = self.alogDirectoryEdit.text().strip()
        _alog_dir_changed = _alog_dir != settings.value("alogDirectory", "", str)
        settings.setValue("alogDirectory", _alog_dir)
        if _alog_dir_changed:
            # The corpus index is keyed by folder: pointing at another one voids
            # it. Rebuild off-thread so the next roast plan does not pay the scan.
            from tilauscope.alogmanager import directory_changed
            directory_changed(_alog_dir)
        # An open BeanCave still shows the old folders.
        from tilauscope.cave.lifecycle import live_beancave
        _bc = getattr(aw, 'beancaveWindow', None)
        if live_beancave(_bc):
            try:
                _bc.apply_folders(self.beancaveDirectoryEdit.text().strip(), _alog_dir)
            except Exception:  # pylint: disable=broad-except
                _log.exception("BeanCave could not follow the new folders")

        if not self._alone:
            # ── General ───────────────────────────────────────────────────────
            aw.tilau_roaster = (
                self.tilauRoaster.currentText()
                if self.tilauRoaster.currentIndex() > 0
                else "")
            aw.tilau_roaster_readonly = self.tilauRoasterReadonly.isChecked()
            from tilauscope.roasters import sync_operator_to_qmc, sync_roaster_to_qmc
            sync_roaster_to_qmc(aw, aw.tilau_roaster) # mirror onto the canvas machine label
            if self._identity_stack.currentIndex() == 1:
                self._commit_identity()  # Save while still typing keeps the name
            sync_operator_to_qmc(aw, self._operator_name)
            self._apply_roaster_slider_visibilities()
            # The Replay header and the assistant's advisor were both built for
            # the previously selected roaster. Realign them on the new one; guarded
            # so a failure here cannot abort the settings still to be applied below.
            tilauscope = getattr(aw, "tilauscope_main", None)
            if tilauscope is not None:
                try:
                    if not sip.isdeleted(tilauscope):
                        tilauscope.refresh_replay_capability()
                except Exception as e:  # pylint: disable=broad-except
                    _log.warning("refresh_replay_capability failed: %s", e)
            aw.TilauScopeAnnotation  = self.tilauScopeAnnotationCheckBox.isChecked()
            aw.TilauScopeNotification = self.tilauScopeNotificationCheckBox.isChecked()

            # ── Controls ──────────────────────────────────────────────────────
            # before the AirWave mapping below, whose first-time renaming of the
            # damper control must win over the name this tab loaded
            self._controls.apply()
        else:
            aw.tilau_roaster = (self.tilauRoaster.currentText()
                                if self.tilauRoaster.currentIndex() > 0 else "")

        # ── Sensors — Ambient ─────────────────────────────────────────────
        t = self.tilauscopeProbeComboBoxcList.currentText()
        if t and t != _no_dev:
            m = re.search(r'\((.*?)\)', t)
            aw.bleTilauScopeDeviceName = m.group(1) if m else t
        else:
            aw.bleTilauScopeDeviceName = None  # unassigned via 🗑

        if not self._alone:
            # ── Sensors — AirWave ─────────────────────────────────────────────
            t = self.AirwaveComboBox.currentText()
            if t and t != _no_dev:
                m = re.search(r'\((.*?)\)', t)
                aw.bleAirwaveDeviceName = m.group(1) if m else t
            else:
                aw.bleAirwaveDeviceName = None  # unassigned via 🗑
            aw.bleAirwavepidRamp         = self.AirwavePidRampSpinBox.value()
            aw.bleAirwaveEmulateOmniflux = self.AirwaveEmulateOmnifluxCheckVBox.isChecked()
            aw.bleAirwavepidparms        = self._get_airwave_pid_data()
            # AirWave configured → map the Damper slider onto it (runs
            # after the roaster visibilities so it re-claims idx 2 even read-only)
            self._apply_airwave_damper_mapping()

        # Only accept a real BLE identifier from the combos: an empty scan leaves
        # "No X found" as the combo text, which must not overwrite the stored UUID.
        _ble_uuid_pat = _BLE_ID_PATTERN

        def _combo_ble_id(text: str) -> str | None:
            m = re.search(r'\(([^)]+)\)', text) if text else None
            if m and _ble_uuid_pat.match(m.group(1).strip()):
                return m.group(1).strip()
            return None

        if not self._alone:
            # ── Roaster — Skywalker (TC4-BLE) ──
            # An explicit 🗑 (placeholder) unassigns; otherwise only a valid id writes,
            # so an assigned-but-absent device keeps its assignment.
            _sw_txt = self.SkywalkerComboBox.currentText()
            if _sw_txt == _no_dev:
                aw.bleSkywalkerDeviceName = None
            else:
                _bid = _combo_ble_id(_sw_txt)
                if _bid is not None:
                    aw.bleSkywalkerDeviceName = _bid

        # ── Sensors — colour meter ────────────────────────────────────────
        _c1_txt = self.lebrewRoastSeeC1ComboBox.currentText()
        if _c1_txt == _no_dev:
            aw.bleRoastSeeDeviceName = None
        else:
            _bid = _combo_ble_id(_c1_txt)
            if _bid is not None:
                # bleRoastSeeDeviceName holds the address of the colour meter, whatever its model
                aw.bleRoastSeeDeviceName = _bid
                _color_key = self._seen_color_models.get(_bid)
                if _color_key is not None:   # not seen this session: the stored model stands
                    from tilauscope import colormeters
                    if (_color_key != colormeters.configured_model_key()
                            or _bid != self._org["bleRoastSeeDeviceName"]):
                        colormeters.store_model_key(_color_key)
                        _log.info("colormeters: colour meter set to %s address=%s", _color_key, _bid)

        # ── Sensors — moisture & density meter (TilauScope settings, not aw) ──
        from tilauscope import moisturemeters
        _mm_txt = self.moistureMeterComboBox.currentText()
        if _mm_txt == _no_dev:
            if moisturemeters.configured_address() is not None:
                moisturemeters.store(None, None)
                _log.info("moisturemeters: moisture meter forgotten")
        else:
            _bid = _combo_ble_id(_mm_txt)
            if _bid is not None:
                # not seen this session: the stored model stands
                _mm_key = self._seen_moisture_models.get(_bid) or moisturemeters.configured_model_key()
                if _mm_key is not None and (_mm_key, _bid) != (moisturemeters.configured_model_key(),
                                                               moisturemeters.configured_address()):
                    moisturemeters.store(_mm_key, _bid)
                    _log.info("moisturemeters: moisture meter set to %s address=%s", _mm_key, _bid)
        aw.tilauMoistureMeterAddress = moisturemeters.configured_address()  # type: ignore[attr-defined]
        # the M1 key the owner pasted (empty clears it); kept local, never sent anywhere. Only when edited:
        # the field also opens empty when the keychain could not be read, and must not erase the key then.
        if self.moistureKeyEdit.isModified():
            moisturemeters.store_key(self.moistureKeyEdit.text())

        # ── Sensors — AquaGauge ───────────────────────────────────────────
        _ag_txt = self.lebrewRoastSeeAGComboBox.currentText()
        if _ag_txt == _no_dev:
            aw.bleRoastSeeAGDeviceName = None
        else:
            _bid = _combo_ble_id(_ag_txt)
            if _bid is not None:
                aw.bleRoastSeeAGDeviceName = _bid

        # ── Sensors — Scale ───────────────────────────────────────────────
        # Written only when the choice changed: setting the scale again drops the
        # connection a weight capture may be using.
        _scale_txt = self.scaleComboBox.currentText()
        if _scale_txt == _no_dev:
            if self._org["scale1_id"] is not None:
                aw.scale1_model = aw.scale1_id = aw.scale1_name = None
                aw.scale_manager.set_scale1_signal.emit(-1, '', '')
        else:
            _bid = _combo_ble_id(_scale_txt)
            if _bid is not None and _bid != self._org["scale1_id"]:
                _scale_model_id = self._seen_scale_models.get(_bid)
                if _scale_model_id is None:
                    _log.warning("scales: no detected model for address %s, scale config unchanged", _bid)
                else:
                    from tilauscope.scales import model_by_id
                    aw.scale1_model = _scale_model_id   # id from the tilauscope.scales registry
                    aw.scale1_id = _bid
                    aw.scale1_name = self._seen_names.get(_bid) or "Scale"
                    _m = model_by_id(_scale_model_id)
                    _log.info("scales: scale 1 set to %s (id %s) address=%s name=%s",
                              _m.key if _m else "?", _scale_model_id, _bid, aw.scale1_name)
                    aw.scale_manager.set_scale1_signal.emit(_scale_model_id, _bid, aw.scale1_name)
                    aw.scale_manager.connect_scale1_signal.emit(aw.qmc.device_logging)

        # ── Sensors — Niimbot ─────────────────────────────────────────────
        t = self.niimbotComboBox.currentText()
        if t and t != _no_dev:
            aw.bleNiimbotDeviceName = _niimbot_id(t)
        else:
            aw.bleNiimbotDeviceName = None

        if not self._alone:
            # ── Detection ─────────────────────────────────────────────────────
            auto_marks.set_defaults(aw, {'charge': self.chargeMarking.isChecked(), 'drop': self.dropMarking.isChecked(),
                                         'dry_end': self.deMarking.isChecked(), 'first_crack': self.fcMarking.isChecked()})
            aw.TilauScopeFCWindow    = self.fcWindowSpin.value()
            aw.TilauScopeFCTreshold  = self.fcThresholdSpin.value()
            # Only when the operator moved it: converting the shown value back every
            # time would erode the stored °C figure on a Fahrenheit graph.
            if self.fcHalfBandSpin.value() != self._fc_half_shown:
                aw.TilauScopeFCHalfBand = self._fc_half_c()

        # ── Integrations — MQTT ───────────────────────────────────────────
        aw.mqttConfig.broker_url = self.mqttBrokerEdit.text()
        aw.mqttConfig.port       = self.mqttPortSpin.value()
        aw.mqttConfig.tls        = self.mqttTlsCheck.isChecked()
        aw.mqttConfig.protocol_version = self.mqttProtocolCombo.currentIndex()
        aw.mqttConfig.connect_timeout  = self.mqttTimeoutSpin.value()
        aw.mqttConfig.keepalive        = self.mqttKeepaliveSpin.value()
        aw.mqttConfig.topic      = self.mqttTopicEdit.text()
        aw.mqttConfig.username   = self.mqttUsernameEdit.text()
        aw.mqttConfig.password   = self.mqttPasswordEdit.text()
        aw.mqttConfig.poll_topic    = self.mqttPollTopicEdit.text().strip()
        aw.mqttConfig.poll_interval = self.mqttPollIntervalSpin.value()

        # sensor list is rebuilt from the table and persisted to QSettings
        self._mqtt_sensors = self._get_mqtt_sensor_data()
        self._mqtt_ports.save_mqtt_sensors(self._mqtt_sensors)

        if not self._alone:
            # energy: an extractor counted inside the roaster meter; a session not yet recording follows at once
            on_meter = self.mqttExtractorOnMeterCheck.isChecked()
            QSettings().setValue(SETTING_EXTRACTOR_ON_ROASTER_METER, on_meter)
            tap = getattr(aw, "tilau_energy_tap", None)
            if tap is not None and tap.live and tap.session is not None and not aw.qmc.flagstart:
                tap.session.extractor_on_roaster_meter = on_meter
            # for the roaster the window opened on, even if this Save changes it
            if self.heaterPowerSpin is not None and self.heaterPowerSpin.value() != self._heater_w:
                set_heater_power(self._energy_roaster, self.heaterPowerSpin.value())
                if tap is not None:
                    tap.refresh_heater()

            # record web server -> QSettings (spec wiki/QR-Scan-Spec.md §2.1); the
            # server itself is opt-in and boot-time, like remote control below
            _w_prev = QSettings().value('tilauscope/web_enabled', False, type=bool)
            _w_new  = self.webServerCheckBox.isChecked()
            _p_prev = QSettings().value('tilauscope/web_port', 8123, type=int)
            _p_new  = self.webPortSpin.value()
            if _w_new != _w_prev or _p_new != _p_prev:
                QSettings().setValue('tilauscope/web_enabled', _w_new)
                QSettings().setValue('tilauscope/web_port', _p_new)
                show_styled_message(
                    self,
                    QApplication.translate("tilauscope_devices", "Restart required"),
                    QApplication.translate("tilauscope_devices",
                        "The record web server will take effect the next time you "
                        "start TilauScope. Labels printed from now on will encode the new port."),
                )

            # remote control (phone piloting) -> QSettings (boot-time; restart)
            _r_prev  = QSettings().value('tilauscope/remote_enabled', False, type=bool)
            _r_new   = self.remoteControlCheckBox.isChecked()
            _rp_prev = QSettings().value('tilauscope/remote_port', 8765, type=int)
            _rp_new  = self.remotePortSpin.value()
            if _r_new != _r_prev or _rp_new != _rp_prev:
                QSettings().setValue('tilauscope/remote_enabled', _r_new)
                QSettings().setValue('tilauscope/remote_port', _rp_new)
                show_styled_message(
                    self,
                    QApplication.translate("tilauscope_devices", "Restart required"),
                    QApplication.translate("tilauscope_devices",
                        "Remote control will take effect the next time you start TilauScope."),
                )

        # label size — takes effect on the next print, no restart needed
        QSettings().setValue("tilauscope/label_size_mm", self.labelSizeCombo.currentData())
        _template_button = self.roastLabelTemplateGroup.checkedButton()
        if _template_button is not None:
            from tilauscope.label_printer import ROAST_LABEL_TEMPLATE_KEY
            QSettings().setValue(ROAST_LABEL_TEMPLATE_KEY, _template_button.property("template"))
        QSettings().setValue("tilauscope/currency", self.currencyCombo.currentData())

        # AI config saved immediately in _open_ai_provider_picker
        devices_changed = False
        if self._alone:
            aw.save_settings()   # BeanCave alone has no Artisan to write them on quit
            devices_changed = any(self._org.get(key) != getattr(aw, key, None) for key in _CAVE_DEVICES)
        self.accept()
        if devices_changed:
            self._offer_restart()

    def _offer_restart(self) -> None:
        """BeanCave alone connects its devices when it starts: a new one works after a restart."""
        cave = getattr(self.aw, 'beancaveWindow', None)
        choice = show_styled_message(
            cave, QApplication.translate("tilauscope_devices", "BEANCAVE SETTINGS"),
            QApplication.translate("tilauscope_devices", "BeanCave uses the new devices after it restarts."),
            QMessageBox.Icon.Information,
            buttons=[QApplication.translate("tilauscope_devices", "Restart now"),
                     QApplication.translate("tilauscope_devices", "Later")])
        if choice != 0 or cave is None:
            return
        cave.close()
        if not cave.isVisible():   # its own close may keep it open (an unsaved maintenance edit)
            from tilauscope.backup import relaunch_after_exit  # noqa: PLC0415
            relaunch_after_exit()

    @pyqtSlot()
    def _on_cancel(self) -> None:
        self._unhook_scanner()  # stop background sensor detection
        aw = self.aw
        for key, val in self._org.items():
            if isinstance(val, dict):
                setattr(aw, key, val.copy())
            else:
                setattr(aw, key, val)
        self.reject()
