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

from __future__ import annotations

import json
import time
import os
import threading
from functools import partial
from typing import override, TYPE_CHECKING

if TYPE_CHECKING:
    from artisanlib.main import ApplicationWindow  # noqa: F401
    from tilauscope.roast_properties import RoastDataReaderDialog  # noqa: F401
    pass  # pylint: disable=unused-import
import re # For sorting alog files
from pathlib import Path

#import matplotlib.pyplot as plt



from artisanlib.atypes import ProfileData

from PyQt6.QtCore import (QMutex, QMutexLocker,QStandardPaths, Qt, pyqtSlot, QSettings, QThread, QPoint, QTimer, QEvent) # @UnusedImport @Reimport  @UnresolvedImport QT_TRANSLATE_NOOP declares strings the extractor must see when translate() is fed a variable
from PyQt6.QtGui import ( QCloseEvent, QGuiApplication, QKeyEvent) # @UnusedImport @Reimport  @UnresolvedImport
from PyQt6.QtWidgets import (QApplication, QComboBox, QSizeGrip, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QWidget, QTabWidget, QTabBar, # @UnusedImport @Reimport  @UnresolvedImport
                                QTableWidget, QHeaderView, QStyledItemDelegate, QListView, QFrame, QFileDialog, QMessageBox, QDialog) # @UnusedImport @Reimport  @UnresolvedImport

# Import QWebEngineView for both PyQt6 and PyQt5

from PyQt6 import sip

from tilauscope.niimprint import NiimbotBLE
from tilauscope.tilau_ble_scanner import TilauBLEScanner
from tilauscope.theme_qss import base_qss, style_combo_popup
from tilauscope.tilauscope_types import (BeanCaveContainer, show_styled_message,
                                         THEME, _IS_MACOS, _IS_WINDOWS,
                                         open_in_os_viewer, call_later)
from tilauscope.lebrewroastsee import LebrewWaterActivityChecker
from tilauscope.roasters import RoasterManager
from tilaucore.beans import to_dict
from tilaucore.data_files import BEANCAVE_LISTS_JSON, ROASTERS_JSON
from tilauscope.alogmanager import (AlogCacheCollection, AlogIndex, _AlogCacheIndexingWorker, directory_changed)
from tilauscope.cave.common import (
    _log, _logd, C0_COLOR_KEY, C_BT_COLOR_KEY, C_DTR_COLOR_KEY, C_WL_COLOR_KEY,
    DEFAULT_C0, DEFAULT_C_BT, DEFAULT_C_DTR, DEFAULT_C_WL,
    apply_mica_acrylic_effect)
from tilauscope.cave.widgets import (
    _DensityFloatWindow)
from tilauscope.tilauscope_types import park_until_finished
from tilauscope.cave.workers import (
    stop_worker_thread,
    _RoasterLoadWorker)


def live_beancave(bc: object | None) -> bool:
    """True when an existing BeanCave can simply be shown again.

    Closing one tears down its printer and probes, its selection wiring and its
    tooltip, and nothing rebuilds them on show: a closed BeanCave is replaced
    by a new one, never reused.
    """
    return bc is not None and not sip.isdeleted(bc) and not getattr(bc, 'is_shutting_down', False)


class LifecycleMixin:
    """Construction, teardown, settings and the folders BeanCave reads.

    Everything with a lifetime: the attributes the dialog declares, the
    background jobs it starts and must stop, the theme, the stored geometry and
    the two directory choices the rest of the dialog depends on.

    A plain mixin, deliberately not a QDialog subclass. Qt registers the slots a
    class declares in that class's own metaobject, and a dialog built from
    several QWidget-derived bases only ever gets the first one's — so a
    @pyqtSlot living in any later slice would be unconnectable.
    """

    def __init__(self, aw:'ApplicationWindow', uuid:str="") -> None:
        super().__init__(parent=aw)  # type: ignore[call-arg]
        # before setting up information for ui, let's work on security
        self.shutdown_lock = QMutex() # Le verrou
        self.is_shutting_down = False  # Le drapeau
        self._niimbot_connected = False  # True uniquement quand imprimante prête (heartbeat OK)
        self._niimbot_ble_up    = False  # True dès que la connexion BLE est établie (indép. du papier)
        self._niimbot_poll_timer: QTimer | None = None   # timer heartbeat 5 s
        self._niimbot_silent = False  # True while the printer ignores its heartbeat
        self._niimbot_prev_closingstate: int | None = None  # pour détecter réouverture capot
        self._niimbot_cover_was_open = False  # closed again: the roll may have changed, read it again
        if _IS_WINDOWS:
            # Tool + Window: stays above aw without system-wide StaysOnTopHint (avoids crash on open)
            self.setWindowFlags(
                Qt.WindowType.FramelessWindowHint
                | Qt.WindowType.Window
                | Qt.WindowType.Tool
            )
        else:
            # macOS: Dialog keeps the window in aw's z-order stack
            self.setWindowFlags(
                Qt.WindowType.FramelessWindowHint
                | Qt.WindowType.Window
                | Qt.WindowType.Dialog
            )
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)

        if _IS_WINDOWS:
            apply_mica_acrylic_effect(self)

        self._drag_pos = None

        self.aw = aw
        self.ai = aw.tilau_aiConfig

        # scale-piloted density measurement window
        self._density_window: '_DensityFloatWindow | None' = None
        self._density_scale_was_connected: bool = False

        # roast data reader — one instance, follows the roast list while open
        self._data_reader: RoastDataReaderDialog | None = None

        self._roaster_thread: QThread | None = None
        self._ble_thread:     QThread | None = None   # obsolète — conservé pour _cancel_threads
        self._ble_scanner:    TilauBLEScanner | None = None
        self._alog_thread:    QThread | None = None

        self.coffee_beans_species:list[str] = []
        self.coffee_beans_categories:list[str] = []
        self.coffee_processing_methods:dict[str,list[str]] = {}
        self.coffee_producing_countries:list[str] = []
        self.coffee_bean_types:dict[str,list[str]] = {}

        self.initialized = False
        self.hasfinished = False # used my file load
        self.app = self.aw.app
        self.alog_directory = Path("") # Pour stocker le chemin du répertoire ALog
        self.beancave_directory = Path("") # Nouvelle variable pour le répertoire de beancave.json
        self.is_directory_defined = False

        self.C0_COLOR: float = DEFAULT_C0
        self.C_BT_COLOR: float = DEFAULT_C_BT
        self.C_DTR_COLOR: float = DEFAULT_C_DTR
        self.C_WL_COLOR: float = DEFAULT_C_WL

        self.roaster_manager:RoasterManager | None = None
        # Charger le fichier JSON (ajustez le chemin selon votre structure)


        # process uuid and actual filename loaded in artisan to preposition cursors
        self.uuid_pattern = re.compile(r'uuid: \s*([a-fA-F0-9-]{36})')

        self.load_parameters()
        self.load_settings()

        self.cave: BeanCaveContainer | None = None
        self.load_green_beans()

        # start the background task to collect alog information and avoid to read from multiple threads the same thing
        # Seeded from the persisted index: the list paints from the previous
        # session's entries while the background pass reconciles with disk.
        self._metadata_cache = AlogCacheCollection(
            records=dict(AlogIndex.instance().records(Path(self.alog_directory)))
            if self.alog_directory else {})
        self._cache_thread = None
        self._cache_worker = None

        # Create the 5-minute background refresh timer
        self.cache_refresh_timer = QTimer(self)
        self.cache_refresh_timer.setInterval(5 * 60 * 1000) # 5 minutes in milliseconds
        self.cache_refresh_timer.timeout.connect(self.trigger_cache_refresh)
        if getattr(self.aw, 'tilau_standalone', False):
            self._watch_roasts_folder()

        # Trigger once on initial startup/entry
        self.trigger_cache_refresh()
        self.cache_refresh_timer.start()

        self.last_sorted_column = -1
        self.sort_order = Qt.SortOrder.AscendingOrder
        self._displayed_fname: str = ""   # roast the curve is currently showing
        self._loading_fname: str = ""     # roast the in-flight load is for
        self._alog_load_gen: int = 0      # number of the latest single-roast load

        self.np: NiimbotBLE|None = None
        self._niimbot_awaiting_paper = False   # connected, roll size still asked of the cloud
        self._print_pill = None   # host A — pastille de progression d'impression
        self.bleRoastSeeAGDevice: LebrewWaterActivityChecker|None = None
        self.bleTilauAmbientDevice = None  # BeanCave-managed ambient probe (BME280), same pattern as Lebrew

        self.deviceID: str = ""
        # Assigned, not merely annotated: the Roast Viewer enables its actions
        # as soon as the list is painted, before the first async load lands.
        self.lastprofiledata:ProfileData|None = None
        self._alog_cache: dict[str, tuple[float, ProfileData]] = {}  # LRU cap = ALOG_CACHE_MAX
        # The cache is filled from the load thread as well as the GUI thread.
        self._alog_cache_lock = threading.Lock()
        # Recomputed RoR series, kept beside the profile they came from. The
        # entry holds the profile object itself, so identity stays valid for as
        # long as the result is cached. Never stored inside the profile dict:
        # a milestone edit writes that dict back to the .alog.
        self._deltas_cache: list[tuple[object, tuple, list|None]] = []  # cap = 5
        self._event_vlines: dict[str, object] = {}   # label → axvline artist
        self._event_annots: dict[str, object] = {}   # label → annotation artist
        self._event_dots:   dict[str, object] = {}   # label → bt dot artist
        self._event_et_dots:   dict[str, object] = {}  # label → et dot artist
        self._event_et_annots: dict[str, object] = {}  # label → et annotation artist
        self._pending_timeindex: list | None = None  # unsaved timeindex edits; None = no pending
        # ── Multi-curve comparison state ──────────────────────────────────────
        self._multi_mode: bool = False           # True dès que ≥2 courbes sélectionnées
        self._multi_curves: list[dict] = []      # [{filepath, data, deltabt, deltaet, color, title}]
        self._multi_load_queue: list[str] = []   # filepaths en attente de chargement
        self._multi_load_idx: int = 0            # index courant dans la queue
        self._multi_alog_thread: QThread | None = None   # thread courant multi
        self._multi_alog_worker: object | None  = None   # worker courant multi
        self._multi_load_gen: int = 0            # number of the current comparison load
        self._alog_uuid_index:      dict[str, list[str]] = {}  # uuid  → [filename, ...]
        self._alog_file_uuid:       dict[str, str]        = {}  # filename → uuid  (reverse)
        self.datatable = QTableWidget()
        self.datatable.setAlternatingRowColors(True)
        # Optional: Hide the vertical header (row numbers) for a cleaner look
        self.datatable.verticalHeader().setVisible(False)

        self.createdatatable()
        self.apply_modern_theme()
        self.setup_ui()

        self.load_settings() #reload settings for deviations
        self._validate_startup_directories()

        #if a bean was given in parameter, search for uuid, then go to the green bean record and the roast itself as well in 3rd tab
        b = self._get_uuid_from_bean_description(uuid) # get uuid and validate that it is in the list

        self.is_directory_defined = str(self.beancave_directory) != "" and str(self.alog_directory) != ""

        # Positioning on the green bean if a bean match was found for the provided uuid parameter
        self.populate_table()
        if b != "":
            self.select_bean_by_uuid(b.uuid, scroll=True)

        # by default disable all buttons
        self.add_button.setEnabled(True)
        self.clear_button.setEnabled(False)
        self.generate_label_button.setEnabled(False if self.cave is None or self.cave.green_beans is None or len(self.cave.green_beans) == 0 else True)
        self.inject_from_ai_button.setEnabled(False)
        self.update_button.setEnabled(False if self.cave is None or self.cave.green_beans is None or len(self.cave.green_beans) == 0 else True)
        self.generate_qr_button.setEnabled(False if self.cave is None or self.cave.green_beans is None or len(self.cave.green_beans) == 0 else True)
        self.generate_card_button.setEnabled(False if self.cave is None or self.cave.green_beans is None or len(self.cave.green_beans) == 0 else True)
        self.roast.setEnabled(self._selected_bean_in_stock())
        self.plan_button.setEnabled(self._selected_bean_in_stock())
        self.remove_button.setEnabled(False)
        self.new_crop_button.setEnabled(False if self.cave is None or self.cave.green_beans is None or len(self.cave.green_beans) == 0 else True)
        self.update_ui_visibility()
        if self.is_directory_defined:
            self.main_tab.setFocus()
        else:
            self.main_tab.setFocus()
        self.aw.beanCaveMenuAction.setChecked(True)

        self.oldPos = QPoint()   # null until first mouse press
        self.global_pos = QPoint(0, 0) # For tooltip positioning
        # macOS: explicit raise needed after Tool-window z-order shuffle
        if _IS_MACOS:
            self.raise_()
            self.activateWindow()
        self.initialized = True

        if self.aw:
            self.aw.installEventFilter(self)

        # Replace Artisan AlarmDlg with TilauScope editor. It closes over aw, not
        # this dialog: it outlives every BeanCave, and must not keep a closed one alive.
        aw = self.aw
        def _tilau_alarmconfig(_: bool = False) -> None:
            from tilauscope.alarms import TilauAlarmDlg
            dlg = TilauAlarmDlg(aw, aw)
            dlg.show()
        self.aw.alarmconfig = _tilau_alarmconfig   # type: ignore[method-assign]

        QTimer.singleShot(0, self._start_ble_scanner)

        # the read-only Records web server is now owned app-level by
        # TilauWebHost (started with Artisan/TilauScope). BeanCave only supplies
        # the roast/bean resolvers once its catalogue is loaded.
        self._web_records = None  # deprecated: kept for compatibility, unused
        QTimer.singleShot(0, self._register_web_resolvers)

        # first-run configuration assistant (once, before what's-new)
        QTimer.singleShot(500, self._maybe_show_onboarding)

    def _maybe_show_onboarding(self) -> None:
        if getattr(self.aw, 'tilau_standalone', False):
            return   # TilauScope's assistant: BeanCave alone has its own first launch (cave.first_run)
        try:
            from tilauscope.onboarding import maybe_show_onboarding
            self._onboarding_dlg = maybe_show_onboarding(self, self.aw)
        except Exception:  # pylint: disable=broad-except
            _logd.exception("onboarding assistant failed to start")

    def bean_uuid_from_profile(self, profile) -> str:
        """The green-bean uuid stamped in a profile's ``beans`` field, or ''."""
        try:
            m = self.uuid_pattern.search(str((profile or {}).get('beans', '') or ''))
            return m.group(1) if m else ''
        except Exception as e:  # noqa: BLE001  pylint: disable=broad-except
            _logd.debug(f"bean uuid resolution skipped: {e}")
            return ''

    def bean_from_profile(self, profile):
        """The live green-bean record behind a roast profile, or None.

        The same three steps — read ``beans``, pull the uuid out of it, look it
        up in the uuid map — were written out at four separate sites.
        """
        uuid_str = self.bean_uuid_from_profile(profile)
        if not uuid_str:
            return None
        return getattr(self, 'uuidmap', {}).get(uuid_str)

    @override
    def eventFilter(self, obj, event):
        if _IS_MACOS and obj == self.aw and event.type() == QEvent.Type.WindowActivate:
            active = QApplication.activeWindow()
            if active is None or active is self.aw:
                QTimer.singleShot(200, self._safe_raise)
        return super().eventFilter(obj, event)

    def changeEvent(self, event) -> None:  # type: ignore[override]
        """Re-raise BeancaveDlg when macOS moves focus to aw after a Tool window closes."""
        super().changeEvent(event)
        if _IS_MACOS and event.type() == QEvent.Type.WindowDeactivate:
            QTimer.singleShot(150, self._safe_raise)

    @staticmethod
    def _has_visible_child_dialog(roots, exclude=()) -> bool:
        """Return True if any visible QDialog (excluding self) is a descendant of any root."""
        root_set = set(roots)
        exclude_set = set(exclude)
        for widget in QApplication.topLevelWidgets():
            if widget in exclude_set:
                continue
            if not (isinstance(widget, QDialog) and widget.isVisible()):
                continue
            p = widget.parent()
            while p is not None:
                if p in root_set:
                    return True
                p = p.parent()
        return False

    def _safe_raise(self):
        """Bring BeancaveDlg to front only when no descendant dialog is open."""
        if not self.isVisible():
            return
        active = QApplication.activeWindow()
        # Exclude self: BeancaveDlg is itself a QDialog child of aw
        has_child = self._has_visible_child_dialog((self, self.aw), exclude=(self,))
        if active is not None and active is not self.aw and active is not self:
            return
        if has_child:
            QTimer.singleShot(150, self._safe_raise)
            return
        self.raise_()
        self.activateWindow()


    def _start_ble_scanner(self) -> None:
        """
        Démarre le scanner BLE centralisé TilauBLEScanner.
        Remplace _BleInitWorker + _scan_and_connect_worker individuels.
        Un seul scan toutes les 8s distribué à tous les workers.
        """
        from artisanlib.ble_port import bluetooth_enabled
        if not bluetooth_enabled():
            _log.warning("Bluetooth non disponible — TilauBLEScanner non démarré")
            self.niimbot_overlay.update_status(
                QApplication.translate("tilauscope_beancave", "Printer: Bluetooth N/A"),
                THEME["SUBTEXT"]
            )
            self.print_label_action.setEnabled(False)
            self._update_blend_actions()
            return

        # Créer NiimbotBLE et brancher ses signaux.
        # Si un UUID est mémorisé dans les settings, on le passe directement
        # → TilauBLEScanner connectera par adresse sans scan par préfixe.
        self.np = NiimbotBLE(
            known_uuid=getattr(self.aw, "bleNiimbotDeviceName", None) or None
        )
        self.np.aw = self.aw  # référence pour auto-save UUID après connexion
        self.np.at_connected.connect(self.niimbot_connected)
        self.np.at_disconnected.connect(self.niimbot_disconnected)

        # Créer Lebrew si adresse connue
        if self.aw.bleRoastSeeAGDeviceName is not None and self.bleRoastSeeAGDevice is None:
            self.bleRoastSeeAGDevice = LebrewWaterActivityChecker(self.aw.bleRoastSeeAGDeviceName)
            self.bleRoastSeeAGDevice.connected_signal.connect(self.slotStartLebrewAG)
            self.bleRoastSeeAGDevice.disconnected_signal.connect(self.slotStopLebrewAG)
            self.bleRoastSeeAGDevice.wa_changed_signal.connect(self.on_read_water_activity)

        # Ambient probe (TilauAmbient / BME280) — same managed pattern
        # as Lebrew above. It connects by BLE address on construction, so it does
        # not need the centralised scanner (no on_devices_found).
        if self.aw.bleTilauScopeDeviceName not in (None, "", "none") and self.bleTilauAmbientDevice is None:
            try:
                from tilauscope.tilauambient import TilauAmbient
                self.bleTilauAmbientDevice = TilauAmbient(uuid=self.aw.bleTilauScopeDeviceName, aw=self.aw)
                self.bleTilauAmbientDevice.connected_signal.connect(self.slotStartTilauAmbient)
                self.bleTilauAmbientDevice.disconnected_signal.connect(self.slotStopTilauAmbient)
                _log.info("TilauAmbient probe registered (managed by BeanCave)")
            except Exception as exc:  # noqa: BLE001
                _log.warning("TilauAmbient probe init failed: %s", exc)

        # Démarrer le scanner centralisé
        self._ble_scanner = TilauBLEScanner(self)
        self._ble_scanner.devices_found.connect(self.np.on_devices_found)
        if self.bleRoastSeeAGDevice is not None and hasattr(self.bleRoastSeeAGDevice, "on_devices_found"):
            # LebrewWaterActivityChecker doit implémenter on_devices_found(list) pour
            # bénéficier du scanner centralisé. Si la méthode n'existe pas encore,
            # Lebrew continue à scanner de son côté (comportement legacy).
            self._ble_scanner.devices_found.connect(self.bleRoastSeeAGDevice.on_devices_found)
            _log.info("Lebrew branché sur TilauBLEScanner")
        elif self.bleRoastSeeAGDevice is not None:
            _log.info("Lebrew: on_devices_found absent — scan legacy actif")
        self._ble_scanner.start()
        _log.info("TilauBLEScanner started — Niimbot + Lebrew enregistrés")

    # ------- record web resolvers (server owned by TilauWebHost) -------

    def _resolve_roast(self, roast_uuid: str):
        """roast_uuid -> .alog filepath (or None). Runs on the web server thread;
        reads only plain-python structures (metadata cache dataclasses)."""
        try:
            # a snapshot: the Qt thread fills this cache while the web thread reads it
            records = list(self._metadata_cache.records.values())
            wanted = roast_uuid.lower()
            # a roast without a uuid matches nothing, and hides nothing
            return next((m.filepath_str for m in records
                         if (m.roast_uuid or '').lower() == wanted), None)
        except Exception:  # noqa: BLE001
            return None

    def _resolve_bean(self, uuid_str: str):
        """bean uuid -> plain dict of GreenBean fields (or None)."""
        try:
            uuidmap = getattr(self, 'uuidmap', None)
            bean = uuidmap.get(uuid_str) if uuidmap else None
            return to_dict(bean) if bean is not None else None
        except Exception:  # noqa: BLE001
            return None

    def _resolve_sack(self, sack_id: str):
        """sack id -> uuid of the bean currently holding it (or None)."""
        try:
            return next((bean.uuid for bean in self.green_beans
                         if sack_id in (getattr(bean, "sacks", None) or [])), None)
        except Exception:  # noqa: BLE001
            return None

    def _register_web_resolvers(self) -> None:
        """Hand BeanCave's roast/bean/sack resolvers to the app-level web host so the
        read-only Records server can answer /roast, /bean and /sack. The server itself
        is started by TilauWebHost with Artisan/TilauScope, not here, and only when
        the operator enabled it — registering resolvers is then a harmless no-op."""
        try:
            host = getattr(self.aw, 'tilau_web_host', None)
            if host is not None:
                host.set_records_resolvers(self._resolve_roast, self._resolve_bean, self._resolve_sack)
                _log.info("record web resolvers registered with TilauWebHost")
        except Exception as e:  # noqa: BLE001  pylint: disable=broad-except
            _log.warning(f"record web resolvers not registered: {e}")

    def _snapshot_list_selection(self) -> None:
        """Record the roast currently highlighted + scroll position so a later
        list rebuild can restore the user's place. Guarded: an empty selection
        never clobbers a previously captured one (e.g. a transient state during
        the startup refresh, when the list is momentarily empty)."""
        try:
            cur_fname = self.current_roast_fname()
            if cur_fname:
                self._pending_restore_fname = cur_fname
                self._pending_restore_scroll = self.roast_list_view.verticalScrollBar().value()
        except (RuntimeError, AttributeError):
            pass

    def trigger_cache_refresh(self):
        """Dispatches a background thread execution to re-index the log files."""
        # Snapshot the user's selection NOW — at the moment the background
        # refresh is triggered — not later inside list_alog_files (which, at startup,
        # can read a transient empty selection and lose the loaded profile).
        self._snapshot_list_selection()

        # Skip if a previous indexing pass is still running (large/network alog dir):
        # avoids orphaned threads and concurrent writes to _metadata_cache.records.
        try:
            if getattr(self, '_indexer_thread', None) is not None and self._indexer_thread.isRunning():
                _logd.debug("cache refresh: previous indexer still running, skip.")
                return
        except RuntimeError:
            # C++ QThread object already deleted (deleteLater pending) — safe to recreate
            self._indexer_thread = None
            self._indexer_worker = None

        directory = Path(self.alog_directory)
        self._indexer_thread = QThread()
        self._indexer_worker = _AlogCacheIndexingWorker(directory, self._metadata_cache.records)
        self._indexer_worker.moveToThread(self._indexer_thread)

        self._indexer_thread.started.connect(self._indexer_worker.run)
        # the records name their folder: a disconnect does not withdraw a result already queued
        self._indexer_done = partial(self._on_cache_indexing_complete, directory)
        self._indexer_worker.finished.connect(self._indexer_done)
        self._indexer_worker.finished.connect(self._indexer_thread.quit)
        # the worker goes with its thread object, never by its own deleteLater (see _launch_worker)
        self._indexer_thread._worker = self._indexer_worker
        self._indexer_thread.finished.connect(self._indexer_thread.deleteLater)
        self._indexer_thread.start()

    def _on_cache_indexing_complete(self, directory: Path, updated_records: dict):
        """Callback when background index updates are fully synced."""
        if directory != Path(self.alog_directory):
            _logd.debug(f"roast index of {directory} dropped: no longer the ALog folder")
            return
        indexed = self._metadata_cache.records   # before this pass: still names a file iCloud evicted since
        self._metadata_cache.records = updated_records

        # Instantly rebuild lookups from memory without firing off another background thread
        self.update_alog_uuid_indexes()
        self._drop_lost_references(directory, {**indexed, **updated_records})
        # An absent folder (a drive not mounted yet) indexes as empty: kept as the first count,
        # every old roast would come off the stock once the folder is back.
        if getattr(self.aw, 'tilau_standalone', False) and directory.is_dir():
            self._take_saved_roasts_from_stock(updated_records)
        # Same reason: an absent folder would bring every coffee back to 0 roasts.
        if directory.is_dir():
            self._recount_roasts(updated_records)

        # Refresh GUI views smoothly
        if self.initialized:
            self.list_alog_files()
            self._refresh_bean_sheet()
            if self.cave is not None:
                self.catalogue_list.set_beans(self.cave.green_beans)

    def _take_saved_roasts_from_stock(self, records: dict) -> None:
        """BeanCave alone: a roast Artisan saved for a coffee of the library comes off its stock."""
        if getattr(self, "cave", None) is None or getattr(self, '_library_read_only', False):
            return
        from tilaucore.stock_from_roasts import awaiting_link, take_new_roasts  # noqa: PLC0415
        baseline = getattr(self, '_stock_baseline', False)
        before = (self.cave.stock_taken_roasts, list(self.cave.stock_awaiting_link))
        taken = take_new_roasts(self.cave, records.values(), baseline=baseline)
        self._stock_baseline = False
        changed = before != (self.cave.stock_taken_roasts, self.cave.stock_awaiting_link)
        if changed and not self.save_green_beans():
            return
        self._show_awaiting_link(awaiting_link(self.cave, records.values()))
        if taken:
            self._show_stock_note(taken[-1].bean, taken[-1].grams)

    def _recount_roasts(self, records: dict) -> None:
        """Each coffee's roast count follows the folder: a roast copied in counts at once."""
        if getattr(self, "cave", None) is None or getattr(self, '_library_read_only', False):
            return
        from tilaucore.stock_from_roasts import recount_roasts  # noqa: PLC0415
        if recount_roasts(self.cave.green_beans, records.values()):
            self.save_green_beans()

    def _show_awaiting_link(self, roasts: list) -> None:
        """The Roasts banner: Artisan roasts that have no coffee of the library yet."""
        banner = getattr(self, '_awaiting_link_banner', None)
        if banner is None:
            return
        self._awaiting_link_path = roasts[0].filepath_str if roasts else ''
        if roasts:
            self._awaiting_link_title.setText(QApplication.translate(
                "tilauscope_beancave", "Roasts saved by Artisan without a coffee: {0}").format(len(roasts)))
        banner.setVisible(bool(roasts))

    def _build_awaiting_link_banner(self) -> QFrame:
        """BeanCave alone: roasts Artisan saved without a coffee wait to be linked to one."""
        banner = QFrame()
        banner.setObjectName('awaitingLinkBanner')
        banner.setStyleSheet(f"QFrame#awaitingLinkBanner {{ border:1px solid {THEME['YELLOW']};border-radius:10px; }}"
                             "QLabel { border:none;background:transparent; }")
        row = QHBoxLayout(banner)
        row.setContentsMargins(16, 10, 12, 10)
        text = QVBoxLayout()
        text.setSpacing(2)
        self._awaiting_link_title = QLabel()
        self._awaiting_link_title.setStyleSheet(f"color:{THEME['TEXT']};font-weight:700;")
        detail = QLabel(QApplication.translate(
            "tilauscope_beancave", "They count neither for stock nor for the next plans. Link each to its coffee."))
        detail.setStyleSheet(f"color:{THEME['SUBTEXT']};")
        detail.setWordWrap(True)
        text.addWidget(self._awaiting_link_title)
        text.addWidget(detail)
        row.addLayout(text, 1)
        link = QPushButton(QApplication.translate("tilauscope_beancave", "Link them…"))
        link.setCursor(Qt.CursorShape.PointingHandCursor)
        link.setStyleSheet(f"QPushButton {{ color:{THEME['TEXT']};background:{THEME['SURFACE']};"
                           f"border:1px solid {THEME['YELLOW']};border-radius:8px;padding:6px 14px; }}")
        link.clicked.connect(lambda: self.open_profile_maintenance(getattr(self, '_awaiting_link_path', '') or None))
        row.addWidget(link)
        banner.setVisible(False)
        self._awaiting_link_banner = banner
        return banner

    def _show_stock_note(self, bean, grams: float) -> None:  # noqa: ANN001
        """A short note, bottom right: which coffee lost how much, and what is left."""
        note = QLabel(f"<b>{QApplication.translate('tilauscope_beancave', 'Roast saved by Artisan')}</b><br>"
                      + QApplication.translate("tilauscope_beancave", "{0} · {1} g taken from stock, {2} g left.").format(
                          bean.name, f"{grams:.0f}", f"{bean.weight_left:.0f}"), self)
        note.setStyleSheet(f"QLabel {{ background:{THEME['SURFACE']};color:{THEME['TEXT']};"
                           f"border:1px solid {THEME['SUCCESS']};border-radius:12px;padding:12px 16px; }}")
        note.adjustSize()
        note.move(max(0, self.width() - note.width() - 32), max(0, self.height() - note.height() - 96))
        note.show()
        note.raise_()
        call_later(note, 8000, note.deleteLater)

    def _watch_roasts_folder(self) -> None:
        """BeanCave alone: Artisan saves into the roasts folder; each change re-reads it, a moment later."""
        from PyQt6.QtCore import QFileSystemWatcher  # noqa: PLC0415
        self._roasts_watcher = QFileSystemWatcher(self)
        self._roasts_settle = QTimer(self)
        self._roasts_settle.setSingleShot(True)
        self._roasts_settle.setInterval(2000)   # Artisan writes the file in more than one go
        self._roasts_settle.timeout.connect(self.trigger_cache_refresh)
        self._roasts_watcher.directoryChanged.connect(lambda _path: self._roasts_settle.start())
        if self.alog_directory and Path(self.alog_directory).is_dir():
            self._roasts_watcher.addPath(str(self.alog_directory))

    def _drop_lost_references(self, directory: Path, indexed: dict | None = None) -> None:
        """A reference ★ goes with its roast file, deleted outside TilauScope; an unreachable folder clears nothing.

        [indexed]: the records before this pass, which still name a file iCloud has since evicted.
        Every record of the folder seen this session is kept, so an evicted file stays known on
        the passes after its eviction, when the index no longer holds it."""
        if getattr(self, "cave", None) is None or not directory.is_dir():
            return
        from tilauscope.roast_memory import evicted_roasts, lost_references  # noqa: PLC0415
        seen_in, seen = getattr(self, '_records_seen', (None, {}))
        if seen_in != directory:
            seen = {}
        seen.update(self._metadata_cache.records if indexed is None else indexed)
        self._records_seen = (directory, seen)
        evicted = evicted_roasts(directory, seen)
        if evicted is None:
            return   # a roast iCloud has not downloaded, never indexed: which one is unknown
        lost = [bean for bean in lost_references(self.cave.green_beans, self._metadata_cache.records.values())
                if bean.reference_roast_uuid not in evicted]   # not downloaded yet is not deleted
        if not lost:
            return
        for bean in lost:
            _logd.info(f"reference roast {bean.reference_roast_uuid} of {bean.name} no longer found: star removed")
            bean.reference_roast_uuid = ''
        self.save_green_beans()

    def _stop_indexer(self) -> None:
        """Stop the roast indexing pass, if one runs (closing, or another ALog folder)."""
        if getattr(self, '_indexer_thread', None) is not None:
            # Disconnect result slot so signal doesn't fire into a half-dead widget.
            try:
                if self._indexer_thread.isRunning():
                    self._indexer_worker.finished.disconnect(self._indexer_done)
                    self._indexer_thread.requestInterruption()  # signal worker de s'arrêter
                    self._indexer_thread.quit()
                    if not self._indexer_thread.wait(2000):     # 2s — scan disque peut être lent
                        # No terminate(): it kills the thread at an arbitrary
                        # instruction and can leave a Qt-internal mutex locked
                        # for good — the next Bean Cave then freezes while it
                        # builds a widget, with no crash and no log. These
                        # workers check isInterruptionRequested and return
                        # within a read, so waiting once more is the safe move.
                        _log.warning("indexer thread did not stop cooperatively — waiting once more")
                        if not self._indexer_thread.wait(2000):
                            _log.error("indexer thread is still running and was left to finish on its own")
                            park_until_finished(self._indexer_thread, self._indexer_worker)
            except (TypeError, RuntimeError):
                pass
            self._indexer_thread = None
            self._indexer_worker = None

    def _cancel_threads(self) -> None:
        """Request stop + wait (briefly) for all background threads."""

        # Stop timers that trigger threads. The attribute outlives the C++ timer
        # it points at, so its presence says nothing about whether it can still
        # be stopped — and a raise here would abandon every thread below.
        for timer_name in ('cache_refresh_timer', '_selection_debounce'):
            timer = getattr(self, timer_name, None)
            if timer is None:
                continue
            try:
                timer.stop()
            except RuntimeError:
                pass  # already collected by Qt

        # --- Curve load (mono + multi) ---
        # These threads are parented to the dialog, so Qt destroys them with it.
        # A load still in flight at that point is destroyed while running, which
        # Qt reports as fatal and aborts the process on the way out.
        self._cancel_alog_thread()

        # --- Folder scan ---
        # Same parenting, same fatal end: a scan of a slow or large directory
        # still running when the dialog is destroyed aborts the process.
        self._stop_list_scan()

        # --- Indexer (Cache load) ---
        self._stop_indexer()

        # --- Roaster load ---
        if hasattr(self, '_roaster_thread') and self._roaster_thread is not None:
            # Disconnect result slot so signal doesn't fire into a half-dead widget.
            try:
                if self._roaster_thread.isRunning():
                    self._roaster_worker.finished.disconnect(self._on_roaster_loaded)
                    self._roaster_thread.requestInterruption()
                    self._roaster_thread.quit()
                    if not self._roaster_thread.wait(2000):
                        # See the indexer above: no terminate() — it can leave a
                        # Qt-internal mutex locked and freeze the next Bean Cave.
                        _log.warning("roaster worker did not stop cooperatively — waiting once more")
                        if not self._roaster_thread.wait(2000):
                            _log.error("roaster worker is still running and was left to finish on its own")
                            park_until_finished(self._roaster_thread, getattr(self, '_roaster_worker', None))
            except (TypeError, RuntimeError):
                pass
            self._roaster_thread = None
            self._roaster_worker = None

        # --- Alog list thread ---
        if hasattr(self, '_list_thread') and self._list_thread is not None:
            try:
                if self._list_thread.isRunning():
                    # Same guard as every other worker: a queued result must not
                    # land in the roast list while the dialog is tearing down.
                    try:
                        self._list_worker.finished.disconnect(self._on_alog_list_ready)
                    except (TypeError, RuntimeError, AttributeError):
                        pass
                    self._list_thread.requestInterruption()
                    self._list_thread.quit()
                    if not self._list_thread.wait(2000):
                        # See the indexer above: no terminate() — it can leave a
                        # Qt-internal mutex locked and freeze the next Bean Cave.
                        _log.warning("alog list worker did not stop cooperatively — waiting once more")
                        if not self._list_thread.wait(2000):
                            _log.error("alog list worker is still running and was left to finish on its own")
                            park_until_finished(self._list_thread, getattr(self, '_list_worker', None))
            except RuntimeError:
                pass  # Qt object already deleted by deleteLater
            self._list_thread = None
            self._list_worker = None

        # --- Plan roast files thread ---
        if hasattr(self, '_plan_roast_files_thread') and self._plan_roast_files_thread is not None:
            try:
                if self._plan_roast_files_thread.isRunning():
                    self._plan_roast_files_worker.finished.disconnect(self._on_plan_combo_alog_load)
                    self._plan_roast_files_thread.requestInterruption()
                    self._plan_roast_files_thread.quit()
                    if not self._plan_roast_files_thread.wait(2000):
                        # See the indexer above: no terminate() — it can leave a
                        # Qt-internal mutex locked and freeze the next Bean Cave.
                        _log.warning("plan worker did not stop cooperatively — waiting once more")
                        if not self._plan_roast_files_thread.wait(2000):
                            _log.error("plan worker is still running and was left to finish on its own")
                            park_until_finished(self._plan_roast_files_thread, getattr(self, '_plan_roast_files_worker', None))
            except (RuntimeError, TypeError):
                pass
            self._plan_roast_files_thread = None
            self._plan_roast_files_worker = None

        # --- TilauBLEScanner centralisé ---
        if hasattr(self, '_ble_scanner') and self._ble_scanner is not None:
            try:
                self._ble_scanner.stop()
            except Exception:
                pass
            self._ble_scanner = None

        # --- AI thread — attendre la fin propre avant destruction ──────────
        if hasattr(self, 'ai_thread') and self.ai_thread is not None:
            try:
                if self.ai_thread.isRunning():
                    for _sig, _slot in ((self.ai_worker.finished, self._on_bean_ai_finished),
                                        (self.ai_worker.error, self._on_bean_ai_error)):
                        try:
                            _sig.disconnect(_slot)
                        except (TypeError, RuntimeError):
                            pass
                    self.ai_thread.requestInterruption()
                    self.ai_thread.quit()
                    if not self.ai_thread.wait(2000):   # 2s timeout
                        # See the indexer above: no terminate().
                        _log.warning("bean AI worker did not stop cooperatively — waiting once more")
                        if not self.ai_thread.wait(2000):
                            _log.error("bean AI worker is still running and was left to finish on its own")
                            park_until_finished(self.ai_thread, self.ai_worker)
            except (TypeError, RuntimeError):
                pass
            self.ai_thread = None
            self.ai_worker = None

        # --- Niimbot print thread ---
        if hasattr(self, 'niimbot_thread') and self.niimbot_thread is not None:
            try:
                if self.niimbot_thread.isRunning():
                    # Drop the result slots first: a label finishing during the
                    # 5 s wait used to land in a dialog already tearing down.
                    for _sig, _slot in ((self.niimbot_worker.print_finished, self._on_print_success),
                                        (self.niimbot_worker.print_error, self._on_print_error),
                                        (self.niimbot_worker.print_unconfirmed, self._on_print_unconfirmed),
                                        (self.niimbot_worker.copy_progress, self._on_roast_copy_progress)):
                        try:
                            _sig.disconnect(_slot)
                        except (TypeError, RuntimeError):
                            pass
                    self.niimbot_worker.cancel()
                    self.niimbot_thread.requestInterruption()
                    self.niimbot_thread.quit()
                    if not self.niimbot_thread.wait(5000):
                        # a silent printer can hold the label for long: never block the close
                        _log.warning("print worker is finishing the current label")
                        park_until_finished(self.niimbot_thread, self.niimbot_worker)
            except (RuntimeError, TypeError):
                pass
            self.niimbot_thread = None
            self.niimbot_worker = None

        # --- Niimbot satellite print (sack sheets, brew labels) ---
        # Its own thread, started outside the main print path and until now
        # never joined: closing BeanCave mid-print destroyed it while running.
        if getattr(self, '_sat_niimbot_thread', None) is not None:
            stop_worker_thread(self._sat_niimbot_thread,
                               getattr(self, '_sat_niimbot_worker', None),
                               name="satellite print worker")
            self._sat_niimbot_thread = None
            self._sat_niimbot_worker = None

        # --- Niimbot silence check (timer only; the keep-alive runs on the BLE loop) ---
        # Stoppe le timer + déconnecte status_updated AVANT np.stop().
        self._stop_niimbot_poll()


    def update_alog_uuid_indexes(self) -> None:
        """Assembles forward/reverse UUID lookups from the active metadata cache."""
        self._alog_uuid_index = {}  # uuid -> [filename, ...]
        self._alog_file_uuid = {}   # filename -> uuid

        for path_str, meta in self._metadata_cache.records.items():
            fname = meta.filename
            uuid_val = meta.uuid

            if uuid_val:
                self._alog_uuid_index.setdefault(uuid_val, []).append(fname)
                self._alog_file_uuid[fname] = uuid_val

    def _validate_startup_directories(self) -> None:
        """
        Called once at startup after settings are loaded.
        Checks both directories for existence and write access using existing helpers.
        If invalid, clears the bad path, saves settings, and redirects to the File tab.
        """
        problems = []

        # --- Check beancave directory ---
        if self.beancave_directory:
            bc_path = Path(self.beancave_directory)
            if not self._is_readable_directory(bc_path) or not os.access(str(bc_path), os.W_OK):
                problems.append(
                    QApplication.translate("tilauscope_beancave",
                        "Beancave directory is missing or not writable") +
                    f":\n{self.beancave_directory}"
                )
                self.beancave_directory = ""

        # --- Check alog directory ---
        if self.alog_directory:
            al_path = Path(self.alog_directory)
            if not self._is_readable_directory(al_path) or not os.access(str(al_path), os.W_OK):
                problems.append(
                    QApplication.translate("tilauscope_beancave",
                        "ALog directory is missing or not writable") +
                    f":\n{self.alog_directory}"
                )
                self.alog_directory = ""

        if not problems:
            return

        # Persist the cleared paths so stale values don't survive a restart
        self._save_directories()
        self.is_directory_defined = False

        msg = (
            QApplication.translate("tilauscope_beancave",
                "One or more directories configured at startup are no longer valid. "
                "Please select them again in TilauScope Configuration > BeanCave.") +
            "\n\n" +
            "\n".join(problems)
        )
        # Defer the message so the window is fully visible before the dialog appears
        # Tied to this window: closed inside the delay, the warning would open
        # on a catalogue that no longer exists.
        call_later(self, 200, lambda: (
            self._show_message(
                self,
                QApplication.translate("tilauscope_beancave", "Directory Error"),
                msg,
                QMessageBox.Icon.Warning
            ),
            self.tab_widget.setCurrentWidget(self.main_tab)
        ))

    def apply_modern_theme(self):
        # Ensure the central widget has a solid background
        if hasattr(self, 'centralwidget'):
            self.centralwidget.setAutoFillBackground(True)
            self.centralwidget.setObjectName("centralwidget")

        # Draws the shared base from theme_qss.base_qss(); what follows is only
        # what this window needs differently, each rule with its reason.
        # See wiki/Theme-QSS-Spec.md.
        self.setStyleSheet(base_qss(ground=False) + f"""
            QWidget#centralwidget {{ background-color: {THEME['BG']}; }}

            /* A catalogue is read row by row: banding is what makes a long
               table scannable, and the base has no opinion on it. */
            QTableWidget, QTableView {{
                background-color: {THEME['BG']};
                alternate-background-color: {THEME['SURFACE']};
            }}

            /* Native combo popup, and the item height a bean name needs. */
            QComboBox {{ combobox-popup: 0; }}
            QComboBox QAbstractItemView {{
                /* margin/padding 0 removes the white frame macOS draws around
                   a styled popup. */
                margin: 0px;
                padding: 0px;
            }}
            QComboBox QAbstractItemView::item {{
                min-height: 30px;
                padding-left: 10px;
            }}
            /* The popup is its own window and does not inherit the base
               scrollbar; without these it comes back in the OS style. */
            QComboBox QScrollBar:vertical {{
                background: {THEME['BG']}; width: 12px; margin: 0px;
            }}
            QComboBox QScrollBar::handle:vertical {{
                background: {THEME['BORDER']}; min-height: 20px;
                border-radius: 6px; margin: 2px;
            }}
            QComboBox QScrollBar::add-line:vertical,
            QComboBox QScrollBar::sub-line:vertical,
            QComboBox QScrollBar::add-page:vertical,
            QComboBox QScrollBar::sub-page:vertical {{
                border: none; background: none; height: 0px; width: 0px;
            }}

            /* Editing a catalogue field must not nudge the row: the focus
               border grows by 1px and the padding gives that pixel back. */
            QLineEdit:focus, QTextEdit:focus, QPlainTextEdit:focus,
            QComboBox:focus, QSpinBox:focus, QDoubleSpinBox:focus {{
                border: 2px solid {THEME['ACCENT']};
                padding: 4px 7px;
                background-color: {THEME['BG']};
                font-weight: bold;
            }}

            /* Rows are pointed at before they are clicked. */
            QListWidget::item:hover {{
                background-color: {THEME['SURFACE1']};
                color: {THEME['TEXT']};
            }}

            /* The window has a toolbar; no other TilauScope screen does. */
            QToolBar {{
                background: {THEME['SURFACE']};
                border-bottom: 1px solid {THEME['BORDER']};
                spacing: 10px;
            }}
        """)

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton:
            self.oldPos = event.globalPosition().toPoint()
            self._drag_pos = event.globalPosition().toPoint()
        super().mousePressEvent(event)

    def mouseReleaseEvent(self, event):
        self._drag_pos = None
        if event.button() == Qt.MouseButton.LeftButton:
            self.oldPos = QPoint()   # reset — null QPoint signals "not dragging"


        super().mouseReleaseEvent(event)

    def mouseMoveEvent(self, event):
        if self._drag_pos is not None and event.buttons() & Qt.MouseButton.LeftButton:
            delta = event.globalPosition().toPoint() - self._drag_pos
            new_pos = self.pos() + delta
            self.move(new_pos)
            self._drag_pos = event.globalPosition().toPoint()
        super().mouseMoveEvent(event)

    def load_parameters(self) -> None :
        parameters_file = BEANCAVE_LISTS_JSON
        if not parameters_file.exists():
            _log.error(f"parameter file {parameters_file} not found")
            return
        try:
            data = json.loads(parameters_file.read_text(encoding='utf-8-sig' if _IS_WINDOWS else 'utf-8'))
            self.coffee_producing_countries  = data["country"]

            #cycle through varieties
            self.coffee_beans_species = data["varieties"]
            for specy in data["varieties"]:
                self.coffee_bean_types[specy] = data[specy]

            self.coffee_beans_categories = data["category"]
            for processing in data["category"]:
                self.coffee_processing_methods[processing] = data[processing]
        except Exception as e:
            _log.error(f"error loading parameter file : {e}")

         # --- roasters: kick off background load ---
        self.roaster_manager = RoasterManager()          # empty stub, safe to use immediately
        roaster_path = ROASTERS_JSON
        self._start_roaster_load(roaster_path)

    def _launch_worker(self, worker, on_ok, on_err=None, *,
                        on_done=None, auto_delete=True) -> tuple:
        """Spin up a worker on a fresh QThread.

        Parameters
        ----------
        worker      : QObject with run(), finished, and optionally error signals.
        on_ok       : slot connected to worker.finished.
        on_err      : slot connected to worker.error (optional).
        on_done     : slot connected to thread.finished (optional).
        auto_delete : if True, the thread deletes itself once finished and takes the
                      worker with it. Set False when _cancel_threads owns the lifetime.

        Returns (thread, worker) so callers can store refs if needed.
        """
        thread = QThread(self)
        worker.moveToThread(thread)
        thread.started.connect(worker.run)
        worker.finished.connect(on_ok)
        if on_err is not None:
            worker.error.connect(on_err)
        worker.finished.connect(thread.quit)
        if on_err is not None:
            worker.error.connect(thread.quit)
        cancelled = getattr(worker, 'cancelled', None)
        if cancelled is not None:
            cancelled.connect(thread.quit)
        if auto_delete:
            # Never worker.deleteLater: run in the worker's own thread, it frees the
            # worker under handles still held here, and deadlocks on the GIL.
            thread._worker = worker
            thread.finished.connect(thread.deleteLater)
        if on_done is not None:
            thread.finished.connect(on_done)
        thread.start()
        return thread, worker

    def _start_roaster_load(self, roaster_path: Path) -> None:
        self._roaster_thread, self._roaster_worker = self._launch_worker(
            _RoasterLoadWorker(roaster_path),
            on_ok=self._on_roaster_loaded,
            on_err=lambda e: _log.error(f"Roaster load failed: {e}"),
            on_done=self._on_roaster_thread_done,
            auto_delete=False,  # _cancel_threads owns lifetime
        )

    @pyqtSlot(object)
    def _on_roaster_loaded(self, mgr: RoasterManager) -> None:
        self.roaster_manager = mgr
        _log.info(f"Roasters loaded: {len(mgr.roasters)} entries")

    @pyqtSlot()
    def _on_roaster_thread_done(self) -> None:
        """Clear refs after roaster thread stops normally so _cancel_threads
        won't try to touch an already-idle object."""
        self._roaster_thread = None
        self._roaster_worker = None

    # when_finished() removed: dead code (never connected); secured teardown
    # is now performed authoritatively in closeEvent.

    def setup_ui(self) -> None:
        self.main_window_layout = QVBoxLayout(self)
        self.main_window_layout.setContentsMargins(10, 10, 10, 10) # Margin for the border/shadow

        # This is the actual visible window body
        self.container = QFrame()
        self.container.setObjectName("MainContainer")
        self.container.setStyleSheet(f"""
            #MainContainer {{
                background-color: {THEME['BG']};
                border: 2px solid {THEME['BORDER']};
                border-radius: 15px;
            }}
        """)

        # All your existing UI content goes inside this layout
        self.layout = QVBoxLayout(self.container)
        self.layout.setContentsMargins(20, 6, 20, 4)
        self.main_window_layout.addWidget(self.container)

        # --- MODERN HEADER ---
        header = QHBoxLayout()
        header.setContentsMargins(5, 4, 5, 6)
        header.setSpacing(10)

        title_lbl = QLabel(QApplication.translate("tilauscope_beancave", "BEANCAVE"))
        title_lbl.setStyleSheet(f"color: {THEME['ACCENT']}; font-size: 18px; font-weight: 800; border: none; background: transparent;")

        self.close_btn = QPushButton("✕")
        self.close_btn.setFixedSize(30, 30)
        self.close_btn.setProperty('variant', 'icon')   # fixed size: no base padding
        self.close_btn.clicked.connect(self.close)
        self.close_btn.setStyleSheet(f"""
            QPushButton {{
                background: {THEME['BORDER']};
                color: {THEME['CRITICAL']};
                border-radius: 15px;
                border: 1px solid {THEME['CRITICAL']};
                font-weight: bold;
            }}
            QPushButton:hover {{
                background: {THEME['CRITICAL']};
                color: {THEME['BG']};
            }}
        """)

        # QR scan entry point (spec wiki/QR-Scan-Spec.md §3.1) — the camera
        # only runs while the scan dialog is open, hence a button, never always-on.
        self.scan_qr_btn = QPushButton(QApplication.translate("tilauscope_beancave", "📷  SCAN"))
        self.scan_qr_btn.setFixedHeight(30)
        self.scan_qr_btn.setCursor(Qt.CursorShape.PointingHandCursor)
        self.scan_qr_btn.setToolTip(QApplication.translate(
            "tilauscope_beancave", "Scan a label QR code (roast or green bean)"))
        self.scan_qr_btn.clicked.connect(self.on_click_scan_qr)
        self.scan_qr_btn.setStyleSheet(f"""
            QPushButton {{
                background: {THEME['BORDER']};
                color: {THEME['TEXT']};
                border-radius: 15px;
                border: 1px solid {THEME['BORDER']};
                padding: 0 14px;
                font-weight: 800;
                }}
            QPushButton:hover {{ background: {THEME['ACCENT']}; color: {THEME['BG']}; }}
        """)
        header.addWidget(self.scan_qr_btn)
        if getattr(self.aw, 'tilau_standalone', False):
            # Alone, BeanCave keeps its own devices and files (BeanCave-Standalone-Spec §11);
            # inside TilauScope they are set in its Configuration.
            self.settings_btn = QPushButton(QApplication.translate("tilauscope_beancave", "⚙  Settings"))
            self.settings_btn.setFixedHeight(30)
            self.settings_btn.setCursor(Qt.CursorShape.PointingHandCursor)
            self.settings_btn.setToolTip(QApplication.translate(
                "tilauscope_beancave", "Devices, folders and integrations of BeanCave"))
            self.settings_btn.clicked.connect(self.open_settings)
            self.settings_btn.setStyleSheet(self.scan_qr_btn.styleSheet())
            header.addWidget(self.settings_btn)
        header.addWidget(self.close_btn)

        self.layout.addLayout(header)
        self.layout.addWidget(self._build_read_only_banner())

        self.tab_widget = QTabWidget()
        self.main_tab = QWidget()
        self.roast_viewer_tab = QWidget()
        self.storage_tab = QWidget()  # conservation / water-activity dashboard
        self.library_tab = QWidget()  # the community coffee library

        self.tab_widget.addTab(self.main_tab, QApplication.translate("tilauscope_beancave","Green Beans"))
        self.tab_widget.addTab(self.roast_viewer_tab, QApplication.translate("tilauscope_beancave","Roasts"))
        self.tab_widget.addTab(self.storage_tab, QApplication.translate("tilauscope_beancave","Storage"))
        self.tab_widget.addTab(self.library_tab, QApplication.translate("tilauscope_beancave","Library"))
        # One line: the title and the tabs on the left, scan and close on the right.
        # The tabs live in the header row, mirrored both ways with the tab widget,
        # whose own bar is hidden — a corner widget is clipped to the bar's height.
        self._header_tabs = QTabBar()
        self._header_tabs.setDrawBase(False)
        self._header_tabs.setExpanding(False)
        for _i in range(self.tab_widget.count()):
            self._header_tabs.addTab(self.tab_widget.tabText(_i))
        self._header_tabs.currentChanged.connect(self.tab_widget.setCurrentIndex)
        self.tab_widget.currentChanged.connect(self._header_tabs.setCurrentIndex)
        self.tab_widget.tabBar().hide()
        header.insertWidget(0, title_lbl)
        header.insertSpacing(1, 14)
        header.insertWidget(2, self._header_tabs, 0, Qt.AlignmentFlag.AlignBottom)
        header.insertStretch(3, 1)
        # the Storage tab polls its ambient sensor only while it is shown
        self.tab_widget.currentChanged.connect(self._on_beancave_tab_changed)
        self.setup_main_tab_ui()
        self.setup_roast_viewer_tab_ui()
        self.setup_storage_tab_ui()
        self.setup_library_tab_ui()
        self.layout.addWidget(self.tab_widget)

        footer_layout = QHBoxLayout()
        footer_layout.addStretch()
        footer_layout.addWidget(QSizeGrip(self.container))
        self.layout.addLayout(footer_layout)

        settings = QSettings()
        geometry = settings.value('BeanCaveGeometry')
        if geometry:
            self.restoreGeometry(geometry)
        else:
            self.setGeometry(100, 100, 1200, 800)

        self.setMinimumSize(800, 500)

        # A geometry saved on a larger/other monitor may not fit the
        # current screen (smaller resolution, changed DPI, unplugged display).
        # Without this, Qt clamps the window itself and spams the log with
        # "QWindowsWindow::setGeometry: Unable to set geometry …" warnings.
        # We pre-clamp so the dialog is always fully on-screen and no warning fires.
        self._clamp_geometry_to_screen()

        for combo in self.findChildren(QComboBox):
                combo.setView(QListView())
                style_combo_popup(combo)
                combo.setItemDelegate(QStyledItemDelegate())

        for _cb in (
            self.country_combo,
            self.category_process_combo,
            self.process_combo,
            self.species_combo,
            self.varieties_combo,
            self.type_combo,
        ):
            # The dialog's own filter, like every other widget here. A filter
            # per combo, stored under id(combo), duplicated the mechanism and
            # kept keys that id() reuses once a widget is freed.
            self.hover_filter.install(_cb)

        self.restore_table_state()

    def _clamp_geometry_to_screen(self) -> None:
        """
        Shrink and reposition the window so it fits entirely within the current
        screen's available area. Prevents Qt "Unable to set geometry" warnings
        when a geometry saved on a bigger/other monitor is restored.
        """
        try:
            screen = self.screen() or QGuiApplication.primaryScreen()
            if screen is None:
                return
            avail = screen.availableGeometry()
            frame = self.frameGeometry()

            # Clamp size to the available area (never below the minimum size).
            min_sz = self.minimumSize()
            new_w = max(min_sz.width(), min(frame.width(), avail.width()))
            new_h = max(min_sz.height(), min(frame.height(), avail.height()))
            if (new_w, new_h) != (frame.width(), frame.height()):
                self.resize(new_w, new_h)
                frame = self.frameGeometry()

            # Reposition so the whole frame stays inside the available area.
            new_x = min(max(frame.x(), avail.left()), avail.right() - frame.width())
            new_y = min(max(frame.y(), avail.top()), avail.bottom() - frame.height())
            if (new_x, new_y) != (frame.x(), frame.y()):
                self.move(new_x, new_y)
        except Exception:  # pylint: disable=broad-except
            _log.exception("clamp geometry to screen failed")

    #: Identity of the roast left highlighted last time. The roast's own UUID and
    #: not its filename, so renaming a log — which the operator does — does not
    #: lose the place.
    _LAST_ROAST_KEY: str = 'Beancave/LastRoastUUID'

    def load_settings(self) -> None:
        settings = QSettings()
        self.alog_directory = settings.value('alogDirectory', "", str)
        self.beancave_directory = settings.value('beancaveDirectory', self.alog_directory, str)
        self._last_roast_uuid = settings.value(self._LAST_ROAST_KEY, "", str)
        try:
            self.C0_COLOR = float(settings.value(C0_COLOR_KEY, self.C0_COLOR))
            self.C_BT_COLOR = float(settings.value(C_BT_COLOR_KEY, self.C_BT_COLOR))
            self.C_DTR_COLOR = float(settings.value(C_DTR_COLOR_KEY, self.C_DTR_COLOR))
            self.C_WL_COLOR = float(settings.value(C_WL_COLOR_KEY, self.C_WL_COLOR))
            from tilauscope.roast_coach import DEFAULT_DURATION_RULES
            self.duration_rules = settings.value("duration_rules", dict(DEFAULT_DURATION_RULES))
        except Exception as e:
            _logd.warning(f"color prediction coefficients loading failed, falling back to defaults: {e}")


    def _save_directories(self) -> None:
        # Written only when BeanCave itself changes them: Configuration owns
        # them too, and a copy saved at close would undo its change.
        settings = QSettings()
        settings.setValue('alogDirectory', self.alog_directory)
        settings.setValue('beancaveDirectory', self.beancave_directory)

    @pyqtSlot()
    def save_settings(self) -> None:
        settings = QSettings()
        settings.setValue(C0_COLOR_KEY, self.C0_COLOR)
        settings.setValue(C_BT_COLOR_KEY, self.C_BT_COLOR)
        settings.setValue(C_DTR_COLOR_KEY, self.C_DTR_COLOR)
        settings.setValue(C_WL_COLOR_KEY, self.C_WL_COLOR)
        settings.setValue("duration_rules",self.duration_rules)
        settings.setValue(self._LAST_ROAST_KEY, getattr(self, '_last_roast_uuid', ""))

        settings.sync() # Forces immediate write to disk
        _logd.debug("Settings saved successfully.")

    def keyPressEvent(self, event: QKeyEvent) -> None:
        if event.key() == Qt.Key.Key_B and event.modifiers() == Qt.KeyboardModifier.ShiftModifier:
            self.close()
        elif event.key() == Qt.Key.Key_Escape:
            # ESC sur un QDialog NonModal appelle reject() → hide() sans closeEvent.
            # On force close() pour déclencher closeEvent et le cleanup complet
            # (notamment _hover_tooltip top-level qui resterait sinon visible).
            self.close()
        else:
            super().keyPressEvent(event)

    def _close_step_flag_shutdown(self) -> None:
        # Fermeture en cours : neutralise les slots BLE queued (gardes is_shutting_down).
        with QMutexLocker(self.shutdown_lock):
            self.is_shutting_down = True
        # Stopper le timer de sélection immédiatement pour éviter
        # qu'un chargement ne démarre pendant ou après le cleanup
        if hasattr(self, '_selection_debounce'):
            self._selection_debounce.stop()
            # Déconnecter uniquement le signal connu pour éviter le warning Qt
            # "wildcard call disconnects from destroyed signal"
            try:
                self._selection_debounce.timeout.disconnect()
            except (TypeError, RuntimeError):
                pass

    def _close_step_density_window(self) -> None:
        # tear down the density window (disconnect scale signals first)
        if self._density_window is not None:
            self._disconnect_density_scale()
            try:
                self._density_window.close()
                self._density_window.deleteLater()
            except (RuntimeError, AttributeError):
                pass
            self._density_window = None

    def _close_step_data_reader(self) -> None:
        # the reader is a stay-on-top tool window: it would outlive the closed BeanCave
        if self._data_reader is not None:
            try:
                self._data_reader.close()
                self._data_reader.deleteLater()
            except RuntimeError:
                pass
            self._data_reader = None

    def _close_step_alog_repair(self) -> bool:
        """Close the maintenance window with BeanCave; False when the operator keeps it."""
        # parentless window holding this library: a later save from it would undo the next BeanCave's
        dlg = getattr(self, '_alog_repair_dlg', None)
        if dlg is None:
            return True
        try:
            return bool(dlg.close())   # still asks first when an edit is unsaved
        except RuntimeError:
            return True

    def _close_step_storage(self) -> None:
        # only a tab change hid it: closed on the Storage tab, its timer and broker link ran on
        st = getattr(self, 'storage_tab_widget', None)
        if st is not None:
            st.on_hidden()

    def setup_library_tab_ui(self) -> None:
        from tilauscope.library_tab import LibraryTab  # noqa: PLC0415
        layout = QVBoxLayout(self.library_tab)
        layout.setContentsMargins(0, 0, 0, 0)
        self.library_tab_widget = LibraryTab(self)
        layout.addWidget(self.library_tab_widget)

    def _close_step_library(self) -> None:
        # a relay call still running finishes unheard: this window is never shown again
        tab = getattr(self, 'library_tab_widget', None)
        if tab is not None:
            tab.shutdown()

    def _close_step_table_signals(self) -> None:
        # itemSelectionChanged is what the bean tab actually connects; asking the
        # selection model for selectionChanged raised TypeError every time and
        # left both slots live for the whole teardown.
        try:
            self.datatable.itemSelectionChanged.disconnect()
        except (TypeError, RuntimeError):
            pass # Déjà déconnecté

    def _close_step_geometry(self) -> None:
        settings = QSettings()
        settings.setValue('BeanCaveGeometry', self.saveGeometry())
        header:QHeaderView = self.datatable.horizontalHeader() #type:ignore
        logical_indices = [header.logicalIndex(visual_index) for visual_index in range(header.count())]
        order_str = ','.join(map(str, logical_indices))
        settings.setValue('BeanCaveColumnOrder', order_str)
        for i in range(header.count()):
            settings.setValue(f'BeanCaveColumnWidth/{i}', header.sectionSize(i))
        if self.aw.beanCaveMenuAction is not None:
            self.aw.beanCaveMenuAction.setChecked(False)

    def _close_step_persist(self) -> None:
        # without a folder there is nowhere to save, and a library another program holds is not ours to save
        if self.beancave_directory and not getattr(self, '_library_read_only', False):
            self.save_green_beans()
        self.save_settings()
        # the last write: past it this instance holds a library its replacement may change
        self._library_closed = True
        lock = getattr(self, '_library_lock', None)
        if lock is not None:
            lock.release()

    def _build_read_only_banner(self) -> QFrame:
        """Shown while the other program holds the library (cave.library_lock)."""
        alone = getattr(self.aw, 'tilau_standalone', False)
        banner = QFrame()
        banner.setObjectName('readOnlyBanner')
        banner.setStyleSheet(f"QFrame#readOnlyBanner {{ border:1px solid {THEME['YELLOW']};border-radius:10px; }}"
                             "QLabel { border:none;background:transparent; }")
        row = QHBoxLayout(banner)
        row.setContentsMargins(16, 10, 12, 10)
        text = QVBoxLayout()
        text.setSpacing(2)
        title = QLabel(QApplication.translate("tilauscope_beancave", "TilauScope has this library open") if alone
                       else QApplication.translate("tilauscope_beancave", "BeanCave has this library open"))
        title.setStyleSheet(f"color:{THEME['YELLOW']};font-weight:700;")
        detail = QLabel(QApplication.translate("tilauscope_beancave", "You can look, not change. Close it in TilauScope, then try again.") if alone
                        else QApplication.translate("tilauscope_beancave", "You can look, not change. Close it in BeanCave, then try again."))
        detail.setStyleSheet(f"color:{THEME['SUBTEXT']};")
        text.addWidget(title)
        text.addWidget(detail)
        row.addLayout(text, 1)
        retry = QPushButton(QApplication.translate("tilauscope_beancave", "Try again"))
        retry.setCursor(Qt.CursorShape.PointingHandCursor)
        retry.setStyleSheet(f"QPushButton {{ color:{THEME['YELLOW']};background:transparent;"
                            f"border:1px solid {THEME['YELLOW']};border-radius:8px;padding:6px 14px; }}")
        retry.clicked.connect(self._retry_library)
        row.addWidget(retry)
        banner.setVisible(bool(getattr(self, '_library_read_only', False)))
        self._read_only_banner = banner
        return banner

    @pyqtSlot()
    def _retry_library(self) -> None:
        """The other program may have let go of the library: read it again, as its writer if so."""
        try:
            self.load_green_beans()
            self.populate_table()
        except Exception:  # noqa: BLE001  — a click slot: an escape would close the application
            _log.exception("library not read again")

    def _close_step_tooltip(self) -> None:
        if hasattr(self, '_hover_tooltip'):
            self._hover_tooltip.hide()
            self._hover_tooltip.close()   # force fermeture fenêtre top-level (parent=None)
            self._hover_tooltip.deleteLater()

    def _close_step_ble_signals(self) -> None:
        # Teardown is unconditional: gating it on the adapter still being on left
        # the scanner running and the signals live when Bluetooth was switched off
        # during the session — exactly the state that aborts at shutdown.
        # Couper les signaux BLE : aucun évènement queued ne doit tomber dans un widget détruit.
        if self.np is not None:
            for _sig in (self.np.at_connected, self.np.at_disconnected, self.np.error, self.np.status_updated):
                try:
                    _sig.disconnect()
                except (TypeError, RuntimeError):
                    pass

    def _close_step_niimbot(self) -> None:
        if self.np is not None:
            try:
                self.np.stop()
                _log.info("Niimbot printer connection and background scan stopped successfully.")
            except Exception as e:
                _log.error(f"Error during Niimbot printer cleanup: {e}")
        else:
            _log.error("NiimbotPrinter object (self.np) is None.")

    @pyqtSlot('QCloseEvent')
    def closeEvent(self, event: QCloseEvent| None = None) -> None: # type: ignore
        """Close BeanCave, running every teardown step even if one of them raises.

        This is a Qt virtual: an exception escaping it reaches the application's
        excepthook, which exits — so closing the catalogue would take the whole
        app down, and the steps below the raise (the geometry and settings
        writes, the printer teardown) would never run at all.
        """
        _log.info("beancave closing")
        # an unsaved maintenance edit the operator keeps holds BeanCave open with it
        if not self._close_step_alog_repair() and event is not None:
            event.ignore()
            return
        for step in (self._close_step_flag_shutdown,
                     self._cancel_threads,
                     self._close_step_density_window,
                     self._close_step_data_reader,
                     self._close_step_storage,
                     self._close_step_library,
                     self._close_step_table_signals,
                     self._close_step_geometry,
                     self._close_step_persist,
                     self._close_step_tooltip,
                     self._close_step_ble_signals,
                     self.stopLebrewAGmanager,
                     self.stopTilauAmbientManager,
                     self._close_step_niimbot):
            try:
                step()
            except Exception as e:  # noqa: BLE001  pylint: disable=broad-except
                _log.error(f"beancave close step {step.__name__} failed: {e}")
        # event may be None when close() is triggered programmatically without an event.
        if event is not None:
            event.accept()
            super().closeEvent(event)
        self._release_after_close()

    def _release_after_close(self) -> None:
        """A closed BeanCave is replaced, never shown again: let it go."""
        try:
            if self.aw is not None:
                self.aw.removeEventFilter(self)
                if getattr(self.aw, 'beancaveWindow', None) is self:
                    self.aw.beancaveWindow = None
            # a QThread destroyed while running aborts the application
            for thread in self.findChildren(QThread):
                if thread.isRunning():
                    park_until_finished(thread, getattr(thread, '_worker', None))
            self.deleteLater()
        except Exception as e:  # noqa: BLE001  a Qt virtual's tail: never raise
            _log.error(f"beancave release after close failed: {e}")



    @override
    def showEvent(self, event):
        super().showEvent(event)
        # The printer's state is the dot on the Roasts tab's printer icon: nothing to show or move.

    def directory_validity_check(self, directory: str) -> bool:
        path_obj = Path(directory)
        if not path_obj.is_dir():
            self._show_message(self,
                    QApplication.translate("tilauscope_beancave", "Invalid Directory"),
                    QApplication.translate("tilauscope_beancave", "The selected path is not a valid directory."),
                    QMessageBox.Icon.Critical)
            self.raise_()
            _log.error(f"selected directory is not a directory: {directory}")
            return False
        if not os.access(directory, os.W_OK):
            # Custom message based on platform for better UX
            platform_msg = ""
            if  _IS_MACOS: # macOS
                platform_msg = "\n\n" + QApplication.translate("tilauscope_beancave", "On macOS, please ensure TilauScope has 'Full Disk Access' in System Settings if this is a protected folder.")
            elif _IS_WINDOWS:
                platform_msg = "\n\n" + QApplication.translate("tilauscope_beancave", "On Windows, ensure the folder is not marked 'Read-only' and your user has modify permissions.")
            self._show_message(self,
                    QApplication.translate("tilauscope_beancave", "Permission Denied"),
                    QApplication.translate("tilauscope_beancave", "You do not have write permissions for this directory. TilauScope needs to save logs and metadata here.") + platform_msg,
                    QMessageBox.Icon.Warning)
            self.raise_()
            _log.error(f"selected directory has not enough rights to be used: {directory}")
            return False

        return True

    @pyqtSlot()
    def select_beancave_directory(self) -> None:
        """
        Opens a dialog to select the Beancave directory.
        Checks for directory validity and write permissions for macOS/Windows compatibility.
        """
        start_dir = str(self.beancave_directory) if self.beancave_directory and Path(self.beancave_directory).exists() else (QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DocumentsLocation))
        if _IS_WINDOWS:
            start_dir = start_dir.rstrip('\\')

        directory = QFileDialog.getExistingDirectory(self, QApplication.translate("tilauscope_beancave","Select Beancave directory"), start_dir)
        if not directory:
            QTimer.singleShot(50, self._restore_focus)
            self._show_message(self,
                QApplication.translate("tilauscope_beancave","Selection Cancelled"),
                QApplication.translate("tilauscope_beancave","Beancave directory selection was cancelled."),
                QMessageBox.Icon.Information)
            return
        if self.directory_validity_check(directory) and directory != self.beancave_directory:
            self.beancave_directory = directory.rstrip('\\') if _IS_WINDOWS else directory
            self._save_directories()
            self._reload_cave()
            _logd.debug(f"Beancave directory selected: {self.beancave_directory}")
            self._show_message(self,
            QApplication.translate("tilauscope_beancave","Beancave Directory Selected"),
            QApplication.translate("tilauscope_beancave","The directory") + f" '{self.beancave_directory}' " +
            QApplication.translate("tilauscope_beancave","has been selected.\nThe beancave.json file is now loaded from this location."))
        if _IS_WINDOWS :
            self.raise_()

    @pyqtSlot()
    def select_alog_directory(self) -> None:
        """
        Opens a dialog to select the ALog directory.
        Checks for directory validity and write permissions for macOS/Windows compatibility.
        """
        start_dir = str(self.alog_directory) if self.alog_directory and Path(self.alog_directory).exists() else (QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DocumentsLocation))
        if _IS_WINDOWS:
            start_dir = start_dir.rstrip('\\')

        directory = QFileDialog.getExistingDirectory(self, QApplication.translate("tilauscope_beancave", "Select ALog Directory"),start_dir)
        if not directory:
            QTimer.singleShot(50, self._restore_focus)
            self._show_message(self,
                QApplication.translate("tilauscope_beancave","Selection Cancelled"),
                QApplication.translate("tilauscope_beancave","ALog directory selection was cancelled."),
                QMessageBox.Icon.Information)
            return
        if self.directory_validity_check(directory) and directory != self.alog_directory:
            self.alog_directory = directory.rstrip('\\') if _IS_WINDOWS else directory
            self._save_directories()
            # New folder → the index built for the old one is void. Drop it and
            # rebuild off-thread before any consumer asks.
            directory_changed(self.alog_directory)
            self._reload_roasts()
            _logd.debug(QApplication.translate("tilauscope_beancave","ALog directory selected")+f": {self.alog_directory}")
            self._show_message(self,
                QApplication.translate("tilauscope_beancave","ALog Directory Selected"),
                QApplication.translate("tilauscope_beancave","The directory") +  f" '{self.alog_directory}' " + QApplication.translate("tilauscope_beancave","has been selected."),
                QMessageBox.Icon.Warning)
        else:
            if _IS_WINDOWS :
                self.raise_()

    def _reload_cave(self) -> None:
        self.load_green_beans()
        self.populate_table()
        self.is_directory_defined = str(self.beancave_directory) != "" and str(self.alog_directory) != ""
        self.update_ui_visibility()

    def _reload_roasts(self) -> None:
        if getattr(getattr(self, 'aw', None), 'tilau_standalone', False):
            # Another roasts folder: the roasts already in it are not Artisan's new ones,
            # and Artisan's next roast lands there.
            self._stock_baseline = True
            watcher = getattr(self, '_roasts_watcher', None)
            if watcher is not None:
                if watcher.directories():
                    watcher.removePaths(watcher.directories())
                if self.alog_directory and Path(self.alog_directory).is_dir():
                    watcher.addPath(str(self.alog_directory))
        self._metadata_cache.records = {}
        self._stop_indexer()            # the old folder's pass, if one runs
        self.trigger_cache_refresh()
        self.list_alog_files()
        self.is_directory_defined = str(self.beancave_directory) != "" and str(self.alog_directory) != ""
        self.update_ui_visibility()

    def apply_folders(self, beancave_directory: str, alog_directory: str) -> None:
        """Follow folders chosen in Configuration, already saved there."""
        cave_changed = beancave_directory != self.beancave_directory
        roasts_changed = alog_directory != self.alog_directory
        self.beancave_directory = beancave_directory
        self.alog_directory = alog_directory
        if cave_changed:
            self._reload_cave()
        if roasts_changed:
            self._reload_roasts()

    @pyqtSlot()
    def on_click_roast_properties(self) -> None:
        self._open_roast_setup("roast")

    @pyqtSlot()
    def on_click_roast_plan(self) -> None:
        """The same setup sheet, opened on its PLAN tab: look before roasting."""
        self._open_roast_setup("plan")

    def _open_roast_setup(self, open_tab: str) -> None:
        selected_row_index = self.datatable.currentRow()
        if selected_row_index == -1:
            self._show_message(self, QApplication.translate("Error Message","Error"), QApplication.translate("tilauscope_beancave","Select a line to start a Roast!"), QMessageBox.Icon.Warning)
            return
        if self.cave is None or not hasattr(self.cave, 'green_beans'):
            return
        from tilauscope.roast_properties import RoastSetupDialog
        self.roast_properties_dialog = RoastSetupDialog(
            self.cave.green_beans[selected_row_index], self, open_tab=open_tab)
        self.roast_properties_dialog.exec()

    def try_to_open_file(self, file_path: str):
        # The export must keep the front — see open_in_os_viewer. The "Saved to …"
        # message shown just before this call has already queued its own focus
        # restore, which would land on top of the viewer: hold restores off for a
        # moment so the export really stays in front.
        self._focus_restore_blocked_until = time.monotonic() + 2.0
        open_in_os_viewer(file_path, self)

    def _restore_focus(self):
        if self.is_shutting_down:
            return
        # a file was just handed to an external viewer — leave it in front
        if time.monotonic() < getattr(self, "_focus_restore_blocked_until", 0.0):
            return
        if self.isVisible() and not self.isMinimized():
            # A window still open over BeanCave (a blend being made or tasted) is the only one that answers.
            window = QApplication.activeModalWidget() or self
            window.raise_()
            window.activateWindow()

    def _show_message(self, parent, title: str, message: str, icon=QMessageBox.Icon.Information, **kwargs):
        show_styled_message(parent, title, message, icon, **kwargs)
        QTimer.singleShot(100, self._restore_focus)

    def _open_file_dialog_save(self, title: str, default: str, filter_str: str) -> str:
        path, _ = QFileDialog.getSaveFileName(self, title, default, filter_str)
        QTimer.singleShot(50, self._restore_focus)
        return path
