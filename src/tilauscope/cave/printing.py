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
from typing import Any, TYPE_CHECKING

if TYPE_CHECKING:
    pass  # pylint: disable=unused-import
import qrcode # Import de la bibliothèque qrcode
import requests
from pathlib import Path

#import matplotlib.pyplot as plt

from PIL.ImageQt import ImageQt # Import pour convertir l'image PIL en QImage

# getAppPath lives in artisanlib.util; artisanlib.main only re-exports it, and
# importing it from there booted the whole application through cave/__init__.
from artisanlib.util import getAppPath


from PyQt6.QtCore import (QMutexLocker,QStandardPaths, Qt, pyqtSlot, QThread, QTimer) # @UnusedImport @Reimport  @UnresolvedImport QT_TRANSLATE_NOOP declares strings the extractor must see when translate() is fed a variable
from PyQt6.QtGui import ( QPixmap) # @UnusedImport @Reimport  @UnresolvedImport
from PyQt6.QtWidgets import (QApplication, QVBoxLayout, QHBoxLayout, QLabel, QPushButton, QFrame, QMessageBox, QDialog, QSpinBox) # @UnusedImport @Reimport  @UnresolvedImport

# Import QWebEngineView for both PyQt6 and PyQt5

from tilauscope.niimprint import Niimprint_PaperType
from tilauscope.tilauscope_types import (show_styled_message,
                                         THEME, print_progress_pill)
from tilauscope.niimprint import (NIIMBOT_B1_ID, NiimbotHeartbeat, NiimbotRFIDinfo,
                                  niimbot_display_name, niimbot_model)
from tilauscope.cave.common import (
    _log, _logd, _safe_filename)
from tilauscope.cave.widgets import (
    QRCodeDialog)
from tilauscope.cave.workers import NiimbotWorker, _CallableWorker


def _roll_size(printer, t: dict) -> tuple[int, int]:
    """(height along the feed, width across the head) in mm from a Niimbot cloud
    template. B21 templates are portrait, so the two swap as we print vertical;
    B1 templates already give the label as it lies under the head."""
    w, h = int(t["width"]), int(t["height"])
    if getattr(printer, "model_id", 0) == NIIMBOT_B1_ID:
        return h, w
    return w, h


def _print_title(printer) -> str:
    """Title of the print messages, named after the linked printer."""
    return QApplication.translate("tilauscope_beancave", "{0} Print").format(
        niimbot_display_name(printer))


class PrintingMixin:
    """Everything that leaves BeanCave: QR codes, printed labels, PDFs and cards.

    A plain mixin, deliberately not a QDialog subclass. Qt registers the slots a
    class declares in that class's own metaobject, and a dialog built from
    several QWidget-derived bases only ever gets the first one's — so a
    @pyqtSlot living in any later slice would be unconnectable.
    """


    @pyqtSlot()
    def generate_qr_code(self) -> None:
        """Génère et affiche le QR Code du bean sélectionné dans QRCodeDialog."""
        selected_row_index = self.datatable.currentRow()
        if selected_row_index == -1:
            self._show_message(
                self,
                QApplication.translate("Error Message", "Error"),
                QApplication.translate("tilauscope_beancave", "Select a line to generate a QRCODE!"),
                QMessageBox.Icon.Warning
            )
            return
        bean = self.selected_green_bean()
        if bean is None:
            return
        if not bean.uuid:
            self._show_message(
                self,
                QApplication.translate("Error Message", "Error"),
                QApplication.translate("tilauscope_beancave",
                    "Save this bean before generating its QR code — the code points at the record."),
                QMessageBox.Icon.Warning,
            )
            return

        try:
            # The scanner and the printed label both route on this URL, and only on
            # this URL (spec §2.1). The record itself is far past what a QR can hold.
            from tilauscope.label_printer import bean_qr_payload
            qr = qrcode.QRCode(
                version=1,
                error_correction=qrcode.constants.ERROR_CORRECT_H,  # type: ignore
                box_size=5,
                border=4,
            )
            qr.add_data(bean_qr_payload(bean))
            qr.make(fit=True)
            img    = qr.make_image(fill_color="black", back_color="white")
            qimg   = ImageQt(img.convert("RGB"))                      # type: ignore
            pixmap = QPixmap.fromImage(qimg)

            # ── Affichage dans QRCodeDialog (style FlavorSelectorDialog) ──────
            dlg = QRCodeDialog(
                bean_name=bean.name,
                pixmap=pixmap,
                pil_img=img,
                parent=self,
            )
            dlg.exec()
            dlg.deleteLater()   # one per QR shown: never kept as a child of BeanCave

        except Exception as e:
            self._show_message(
                self,
                QApplication.translate("Error Message", "Error"),
                QApplication.translate("tilauscope_beancave", "An error happened while generating the QRCode:") + f" {e}",
                QMessageBox.Icon.Critical,
            )
            _logd.error(f"QRCode generation error: {e}")


    @pyqtSlot()
    def load_roast_in_artisan(self) -> None:
        full_path = self.selected_roast_path()
        if full_path is None:
            self._show_message(self,
                                QApplication.translate("tilauscope_beancave","Load in TilauScope"),
                                QApplication.translate("tilauscope_beancave","Please select a roast session first."), QMessageBox.Icon.Warning)
            return
        alog_filename = full_path.name

        if not full_path.exists():
            self._show_message(self, QApplication.translate("tilauscope_beancave","File error"),
                                QApplication.translate("tilauscope_beancave", "File not found")+f": {full_path}", QMessageBox.Icon.Critical)
            _logd.error(f"aLog file not found for loading: {full_path}")
            return

        try:
            self.aw.loadFile(str(full_path))
            # the loader swallows its errors and loads nothing on a cancelled "Save profile?"
            if Path(self.aw.curFile or '') != full_path:
                self._show_message(self, QApplication.translate("tilauscope_beancave","Loading error"),
                                   QApplication.translate("tilauscope_beancave","An error occurred while loading file")+f": {alog_filename}",
                                   QMessageBox.Icon.Warning)
                return
            if getattr(self.aw, 'tilau_standalone', False):
                return   # Artisan comes to the front with it: nothing to add
            self._show_message(self,
                                    QApplication.translate("tilauscope_beancave","Load in TilauScope"),
                                    f"'{alog_filename}' "+QApplication.translate("tilauscope_beancave","has been loaded in TilauScope."))
        except AttributeError:
            self._show_message(self, QApplication.translate("tilauscope_beancave","Configuration error"),
                                 QApplication.translate("tilauscope_beancave","Error accessing to main TilauScope routine."), QMessageBox.Icon.Critical)
        except Exception as e:
            self._show_message(self, QApplication.translate("tilauscope_beancave","Loading error"),
                                 QApplication.translate("tilauscope_beancave","An error occurred while loading file")+f": {e}", QMessageBox.Icon.Critical)
            _logd.error(f"Error loading aLog into TilauScope: {e}")

    @pyqtSlot()
    def load_roast_in_artisan_background(self) -> None:

        full_path = self.selected_roast_path()
        if full_path is None:
            self._show_message(self,
                                QApplication.translate("tilauscope_beancave","TilauScope load"),
                                QApplication.translate("tilauscope_beancave","Please, select a roast fist from the list."), QMessageBox.Icon.Warning)
            return
        alog_filename = full_path.name

        if not full_path.exists():
            self._show_message(self, QApplication.translate("tilauscope_beancave","File Error"),
                                 QApplication.translate("tilauscope_beancave","File not found")+f": {full_path}", QMessageBox.Icon.Critical)
            _logd.error(f"aLog file not found for loading: {full_path}")
            return

        try:
            self.aw.loadAndRedrawBackgroundUUID(str(full_path))
            if Path(self.aw.qmc.backgroundpath or '') != full_path:
                self._show_message(self, QApplication.translate("tilauscope_beancave","Load error"),
                                   QApplication.translate("tilauscope_beancave", "An error occurred while loading")+f": {alog_filename}",
                                   QMessageBox.Icon.Warning)
                return
            if getattr(self.aw, 'tilau_standalone', False):
                return
            self._show_message(self, QApplication.translate("tilauscope_beancave","TilauScope Load"),
                                    f"'{alog_filename}'"+QApplication.translate("tilauscope_beancave"," has been loaded in main TilauScope window."))
        except AttributeError:
            self._show_message(self, QApplication.translate("tilauscope_beancave","Configuration error"),
                                 QApplication.translate("tilauscope_beancave","Error accessing to background TilauScope routine"), QMessageBox.Icon.Critical)
        except Exception as e:
            self._show_message(self, QApplication.translate("tilauscope_beancave","Load error"),
                                QApplication.translate("tilauscope_beancave", "An error occurred while loading")+f": {e}", QMessageBox.Icon.Critical)
            _logd.error(f"Error loading ALog into Artisan: {e}")

    def get_cloud_template_info(self, one_code: str) -> dict[str, Any]|None:
    # 1. URL de l'API Niimbot Cloud
        API_URL = "https://print.niimbot.com/api/template/getCloudTemplateByOneCode"
        payload = {
            "oneCode": one_code
        }
        headers = {
            "Content-Type": "application/json",
            "niimbot-user-agent": "AppVersionName/999.0.0"
        }
        try:
            response = requests.post(API_URL, headers=headers, data=json.dumps(payload), timeout=10)
            response.raise_for_status() # Lève une exception pour les codes d'erreur 4xx/5xx
            data = response.json()
            if data.get("code") == 1:
                return data.get("data")
            return None
        except requests.exceptions.RequestException as e:
            _logd.debug(f"Error sending request to Niimbot Cloud {e}")
            return None
        except json.JSONDecodeError:
            _logd.debug("could not find any json answer from cloud api")
            return None

    @pyqtSlot()
    def niimbot_connected(self) -> None:
        # Afficher l'overlay dès la connexion (il était masqué au démarrage)
        if hasattr(self, "niimbot_overlay") and self.niimbot_overlay:
            self.niimbot_overlay.update_status(
                QApplication.translate("tilauscope_beancave", "Printer: Connecting…"),
                THEME["SUBTEXT"]
            )
        if self.np is not None:
            # BLE établi — le polling peut démarrer immédiatement,
            # même si le papier n'est pas encore détecté.
            self._niimbot_ble_up = True
            self._niimbot_awaiting_paper = False
            cloud_pending = False
            self._start_niimbot_poll()
            # Ne pas appeler stop/start_notifications ici : _connect() de ClientBLE
            # appelle déjà start_notifications() juste après on_connect().
            # Un double appel lève "Characteristic notifications already started".
            self.np.initialize()
            time.sleep(0.1)  # Laisser l'imprimante traiter le paquet initial
            hb = self.np.get_heartbeat()  # Pour s'assurer que la connexion est active
            self.np.read_model()          # B1 or B21S: picks the print flow and the name shown
            deviceID = self.np.get_serial_number()
            firmwareVersion = self.np.get_software_version()
            rfid = self.np.get_rfid()
            self.np.paperstyle = self.np.get_paper_type(rfid)
            if rfid is not None and rfid.valid:
                _logd.debug(f"rfid detected, confirmed paper type={rfid.type} remaining labels={rfid.used_len}/{rfid.total_len}")
                self.np.remaining_labels = self.np.remaining_from_rfid(rfid)
                self.np.total_labels = rfid.total_len if rfid.total_len is not None else 0
                # A web request of up to 10 s: off the GUI thread, the roll size lands in _on_cloud_template.
                barcode = str(rfid.barcode)
                cloud_pending = True
                self._launch_worker(_CallableWorker(lambda: self.get_cloud_template_info(barcode)),
                                    on_ok=self._on_cloud_template, on_err=self._on_cloud_template_error)
            _logd.debug(f"Niimbot Device ID: {deviceID}")
            _logd.debug(f"Niimbot Firmware Version: {firmwareVersion}")
            _logd.debug(f"paper type h={self.np.paper_height}xw={self.np.paper_width}")
            # powerlevel = 0-5 (ink)
            # paperstate = 0-2 (paper) 0=ok, 1=no paper, 2 = printer loader opened
            # closingstate = 0-2 (cover) 0=ok, 1=cover opened, 2=unstable state cannot print
            # rfidreadstate = 0-3 (rfid) 0=ok, 1=no rfid, 2=reading error, 3=no rfid support
            _logd.debug(f"hb received {hb.closingstate} {hb.powerlevel} {hb.paperstate} {hb.rfidreadstate}")
            if hb.powerlevel is not None and hb.powerlevel <= 1 :
                self.niimbot_overlay.update_status(QApplication.translate("tilauscope_beancave","Printer: Power low"), THEME['WARNING'])
                _logd.warning(f"niimbot printer power is low {hb.powerlevel}/5")
            if hb.rfidreadstate is not None and hb.rfidreadstate != 1 :
                self.niimbot_overlay.update_status(QApplication.translate("tilauscope_beancave","Printer: RFID Error"), THEME['CRITICAL'])
                _logd.warning("niimbot rfid cannot be read")
                return
            if hb.paperstate is not None and hb.paperstate == 1 :
                self.niimbot_overlay.update_status(QApplication.translate("tilauscope_beancave","Printer: Cover opened"), THEME['WARNING'])
                _logd.warning("niimbot printer has cover opened, must be closed before printing (1)")
                return
            if hb.paperstate is not None and hb.paperstate == 2 :
                self.niimbot_overlay.update_status(QApplication.translate("tilauscope_beancave","Printer: Status error"), THEME['WARNING'])
                _logd.warning("niimbot printer status is unstable (2)")
                return

            if cloud_pending and not (self.np.paper_height > 0 and self.np.paper_width > 0):
                # "Connecting…" until the roll size arrives; armed only here, never over a cover warning
                self._niimbot_awaiting_paper = True
                return
            self._show_niimbot_paper_state()

    def _one_roast_selected(self) -> bool:
        """The viewer's rule for "Print label": one roast, never none or a comparison."""
        return len(self.selected_roast_fnames()) == 1

    def _show_niimbot_paper_state(self) -> None:
        if self.np.paper_height > 0 and self.np.paper_width > 0:
            text, color = self._niimbot_ready_status()
            self.niimbot_overlay.update_status(text, color)
            self._niimbot_connected = True
            self.print_label_action.setEnabled(self._one_roast_selected())
            self._update_blend_label_action()
            _logd.debug("everything is ok")
            return
        self._niimbot_connected = False
        self.niimbot_overlay.update_status(QApplication.translate("tilauscope_beancave","Printer: Invalid paper"), THEME['CRITICAL'])
        _logd.debug("paper cannot be used no size detected")

    @pyqtSlot(object)
    def _on_cloud_template(self, t: object) -> None:
        # A Qt slot: an escape would close the application.
        try:
            if self.is_shutting_down or self.np is None:
                return
            if isinstance(t, dict):
                try:
                    self.np.paper_height, self.np.paper_width = _roll_size(self.np, t)
                except (KeyError, TypeError, ValueError):
                    _log.warning(f"niimbot cloud template without a roll size: {t}")
            if self._niimbot_awaiting_paper:
                self._niimbot_awaiting_paper = False
                self._show_niimbot_paper_state()
        except Exception:  # noqa: BLE001  pylint: disable=broad-except
            _log.exception("niimbot roll size could not be applied")

    def _read_roll_again(self) -> None:
        """The roll's tag and its size off the GUI thread, as on connect: labels left, size, paper type."""
        printer = self.np
        if printer is None:
            return

        def read() -> tuple:
            rfid = printer.read_roll_if_idle()
            if rfid is None or not rfid.valid:
                return rfid, None
            return rfid, self.get_cloud_template_info(str(rfid.barcode))

        self._launch_worker(_CallableWorker(read), on_ok=self._on_roll_read)

    @pyqtSlot(object)
    def _on_roll_read(self, result: object) -> None:
        # A Qt slot: an escape would close the application.
        try:
            if self.is_shutting_down or self.np is None or not isinstance(result, tuple):
                return
            rfid, template = result
            if rfid is None or not rfid.valid:
                return   # a print held the link, or no tag: what is known stays
            self.np.remaining_labels = self.np.remaining_from_rfid(rfid)
            self.np.total_labels = rfid.total_len if rfid.total_len is not None else 0
            self.np.paperstyle = self.np.get_paper_type(rfid)
            if isinstance(template, dict):
                try:
                    self.np.paper_height, self.np.paper_width = _roll_size(self.np, template)
                except (KeyError, TypeError, ValueError):
                    _log.warning(f"niimbot cloud template without a roll size: {template}")
            _logd.debug(f"Niimbot roll read again: {self.np.paper_width}x{self.np.paper_height}mm, "
                        f"{self.np.remaining_labels}/{self.np.total_labels} labels")
            if self._niimbot_connected:
                self._show_niimbot_paper_state()
        except Exception:  # noqa: BLE001  pylint: disable=broad-except
            _log.exception("niimbot roll could not be read again")

    @pyqtSlot(str)
    def _on_cloud_template_error(self, _err: str) -> None:
        self._on_cloud_template(None)

    @pyqtSlot()
    def niimbot_disconnected(self) -> None:
        with QMutexLocker(self.shutdown_lock):
            if self.is_shutting_down:
                _logd.debug("the app is closing, ignoring calls.")
                return
        _log.warning("niimbot printer disconnected unexpectedly")
        self._niimbot_connected = False
        self._niimbot_ble_up    = False
        self._stop_niimbot_poll()
        self.niimbot_overlay.update_status(
            QApplication.translate("tilauscope_beancave", "Printer: Disconnected"),
            THEME["CRITICAL"]
        )
        self.print_label_action.setEnabled(False)
        self._update_blend_label_action()
    # À ajouter dans la classe BeancaveDlg
    # À ajouter dans la classe BeancaveDlg
    # ── Polling heartbeat Niimbot (5 s) ──────────────────────────────────────

    def _start_niimbot_poll(self) -> None:
        """Starts the 5 s check that notices a printer gone silent."""
        if self._niimbot_poll_timer is not None:
            return  # déjà démarré
        self._niimbot_poll_timer = QTimer(self)
        self._niimbot_poll_timer.setInterval(5000)
        self._niimbot_poll_timer.timeout.connect(self._on_niimbot_poll_tick)
        if self.np is not None:
            self.np.status_updated.connect(self._on_niimbot_status)
            self.np.print_progress.connect(self._on_print_progress)
        self._niimbot_poll_timer.start()
        _logd.debug("Niimbot poll timer started (5 s)")

    def _stop_niimbot_poll(self) -> None:
        """Arrête le timer et déconnecte le signal."""
        if self._niimbot_poll_timer is not None:
            self._niimbot_poll_timer.stop()
            self._niimbot_poll_timer.deleteLater()
            self._niimbot_poll_timer = None
        if self.np is not None:
            try:
                self.np.status_updated.disconnect(self._on_niimbot_status)
            except (TypeError, RuntimeError):
                pass
            try:
                self.np.print_progress.disconnect(self._on_print_progress)
            except (TypeError, RuntimeError):
                pass
        _logd.debug("Niimbot poll timer stopped")

    @pyqtSlot()
    def _on_niimbot_poll_tick(self) -> None:
        """Every 5 s: say so when the printer has stopped answering.

        The keep-alive itself runs on the printer's BLE loop (NiimbotBLE.heartbeat)
        and its answers reach _on_niimbot_status; this only compares timestamps.
        No BLE call from here: a throwaway QThread calling the printer hung
        BeanCave once in ten opens.
        """
        if self.np is None or not self._niimbot_ble_up:
            return
        if self._niimbot_silent or not self.np.is_silent(time.monotonic()):
            return
        _log.warning("niimbot printer stopped answering")
        self._niimbot_silent = True
        self._niimbot_connected = False
        self.niimbot_overlay.update_status(
            QApplication.translate("tilauscope_beancave", "Printer: Not responding — check it is on"),
            THEME["WARNING"]
        )
        self.print_label_action.setEnabled(False)
        self._update_blend_label_action()

    def _niimbot_ready_status(self) -> tuple[str, str]:
        """Texte + couleur du bandeau quand l'imprimante est prête à imprimer.

        Source unique partagée par le connect et le poll 5 s : garantit que le
        compteur d'étiquettes (« B1 50×30mm · N labels left ») s'affiche dès
        la connexion et ne soit plus écrasé par un format court « B21S: 50x30 »."""
        remaining = self.np.remaining_labels  if self.np else 0
        total     = self.np.total_labels if self.np else 0
        w = self.np.paper_width  if self.np else 0
        h = self.np.paper_height if self.np else 0
        labels_word = QApplication.translate("tilauscope_beancave", "labels left")
        count_txt   = f"{remaining}/{total}" if total > 0 else f"{remaining}"
        model = niimbot_model(self.np) or "Niimbot"
        text  = f"{model} {w}×{h}mm · {count_txt} {labels_word}"
        color = THEME["WARNING"] if total > 0 and remaining / total < 0.1 else THEME["SUCCESS"]
        return text, color

    @pyqtSlot(object, object)
    def _on_niimbot_status(self, hb:NiimbotHeartbeat, rfid:NiimbotRFIDinfo) -> None:
        """Slot main-thread : met à jour l'overlay et paper_height si rouleau changé."""

        if not hb.valid:
            return
        self._niimbot_silent = False   # it answered

        # ── Détection ouverture/fermeture capot ──────────────────────────────
        cs = hb.closingstate
        ps = hb.paperstate
        self._niimbot_prev_closingstate = cs

        cover_open = (
            (cs is not None and cs != 0) or
            (ps is not None and ps != 0)
        )
        if cover_open:
            if ps == 1:
                status_txt = QApplication.translate("tilauscope_beancave", "Printer: No paper")
            elif ps == 2:
                status_txt = QApplication.translate("tilauscope_beancave", "Printer: Cover open")
            else:
                status_txt = QApplication.translate("tilauscope_beancave", "Printer: Cover open")
            self.niimbot_overlay.update_status(status_txt, THEME["WARNING"])
            self._niimbot_connected = False   # every print button reads this flag
            self.print_label_action.setEnabled(False)
            self._update_blend_label_action()
            self._niimbot_cover_was_open = True
            return
        if self._niimbot_cover_was_open:
            # Cover closed again: a new roll may be in, read once the connection read it.
            self._niimbot_cover_was_open = False
            self._read_roll_again()

        # ── Mise à jour RFID si rouleau changé ───────────────────────────────
        if rfid is not None and rfid.valid:
            prev_h = self.np.paper_height if self.np else 0
            self.np.remaining_labels  = self.np.remaining_from_rfid(rfid)
            self.np.total_labels = rfid.total_len if rfid.total_len is not None else 0
            t = self.get_cloud_template_info(str(rfid.barcode))
            if t is not None:
                new_h, new_w = _roll_size(self.np, t)
                if new_h != prev_h:
                    _logd.debug(f"Niimbot poll: nouveau rouleau détecté {new_w}x{new_h}mm")
                self.np.paper_height = new_h
                self.np.paper_width  = new_w
                self.np.paperstyle   = self.np.get_paper_type(rfid)

        # ── Mise à jour overlay ───────────────────────────────────────────────
        if self.np is not None and self.np.paper_height > 0:
            text, color = self._niimbot_ready_status()
            self.niimbot_overlay.update_status(text, color)
            self._niimbot_connected = True
            self.print_label_action.setEnabled(self._one_roast_selected())
            self._update_blend_label_action()
        else:
            self._niimbot_connected = False
            self.niimbot_overlay.update_status(
                QApplication.translate("tilauscope_beancave", "Printer: Invalid paper"),
                THEME["CRITICAL"]
            )

    @pyqtSlot()
    def generate_and_print_label(self) -> None:
        from tilauscope.tilauscope_types import replace_accents  # noqa: F401
        if self.cave is None or not hasattr(self.cave, "green_beans"):
            return
        # A run can last minutes; replacing its thread would destroy it mid-print.
        running = getattr(self, "niimbot_thread", None)
        try:
            busy = running is not None and running.isRunning()
        except RuntimeError:  # C++ object already deleted by its finished → deleteLater
            busy = False
        if busy:
            self._show_message(self,
                QApplication.translate("HelpDlg", "Print"),
                QApplication.translate("tilauscope_beancave", "A print is already in progress"),
                QMessageBox.Icon.Warning)
            return

        # ── Résoudre le GreenBean ────────────────────────────────────────────
        # From the roast being printed, never from what a comparison last drew.
        roast_path = self.selected_roast_path()
        try:
            roast = self.get_alog_data(roast_path) if roast_path is not None else None
        except Exception:  # noqa: BLE001  read again below, where a failure is reported
            roast = None
        bean_field = (roast or {}).get("beans", "") or ""
        bean = None
        uuid_match = self.uuid_pattern.search(bean_field)
        if uuid_match and self.cave and self.cave.green_beans:
            bean = self.uuidmap.get(uuid_match.group(1))

        if bean is None:
            if not self.selected_roast_fnames():
                self.roast_plot_label.setText(
                    replace_accents(QApplication.translate("tilauscope_beancave",
                        "Select a roast file to see the curve preview."))
                )
                self.roast_info_text.setText(
                    replace_accents(QApplication.translate("tilauscope_beancave",
                        "Roast Information will appear here."))
                )
                return
            selected_rows = self.datatable.selectionModel().selectedRows()  # type: ignore
            if not selected_rows:
                self._show_message(self,
                    QApplication.translate("HelpDlg", "Print"),
                    QApplication.translate("tilauscope_beancave",
                        "Please, select a green bean first in the first tab, then the roast."),
                    QMessageBox.Icon.Warning)
                return
            bean = self.selected_green_bean()
            if bean is None:
                return

        filepath = self.selected_roast_path()
        if filepath is None:
            return

        try:
            data = self.get_alog_data(filepath)
            if data is None:
                raise ValueError("Failed to load alog data")
            img = self.roast_label_image(bean, data)
            copies = self.preview_roast_label(img, self)
            if copies:
                self._start_label_print(img, copies)
        except ValueError as e:
            self._show_message(self,
                _print_title(self.np),
                str(e),
                QMessageBox.Icon.Warning)
        except Exception as e:
            self._show_message(self,
                _print_title(self.np),
                QApplication.translate("Error Message", "Error") + f" : {e}",
                QMessageBox.Icon.Critical)
            _logd.error(f"Label printing error: {e}")

    def _start_label_print(self, img, copies: int) -> None:
        """Send the label image to the Niimbot on its worker thread, with the progress pill."""
        # Progression dans la pastille flottante (host A) : la barre
        # d'état garde l'état imprimante au lieu d'être détournée.
        self._roast_print_copies = copies
        self.niimbot_thread = QThread()
        self._roast_print_out = 0
        self.niimbot_worker = NiimbotWorker(self.np, img, self.np.paperstyle, copies=copies)
        self._print_pill = print_progress_pill(
            self.container, copies, self.niimbot_worker.cancel)
        self._print_pill.set_margin(28, 28)   # clear of the size grip
        self.niimbot_worker.copy_progress.connect(self._on_roast_copy_progress)
        self.niimbot_worker.moveToThread(self.niimbot_thread)

        self.niimbot_worker.print_finished.connect(self._on_print_success)
        self.niimbot_worker.print_error.connect(self._on_print_error)
        self.niimbot_worker.print_unconfirmed.connect(self._on_print_unconfirmed)
        self.niimbot_thread.started.connect(self.niimbot_worker.run)
        # the worker goes with its thread object, never by its own deleteLater
        self.niimbot_thread._worker = self.niimbot_worker
        self.niimbot_worker.print_finished.connect(self.niimbot_thread.quit)
        self.niimbot_worker.print_error.connect(self.niimbot_thread.quit)
        self.niimbot_worker.print_unconfirmed.connect(self.niimbot_thread.quit)
        self.niimbot_thread.finished.connect(self.niimbot_thread.deleteLater)
        self.niimbot_thread.start()

    # ── Blend of 2–3 roasts mixed after roasting ─────────────────────────────

    def _blend_selection_ok(self) -> bool:
        """2 or 3 roasts selected: what the blend label takes."""
        from tilaucore.label_30mm import BLEND_MAX, BLEND_MIN  # noqa: PLC0415
        return BLEND_MIN <= len(self.selected_roast_fnames()) <= BLEND_MAX

    def _update_blend_label_action(self) -> None:
        action = getattr(self, "print_blend_label_action", None)
        if action is not None:
            action.setEnabled(self._blend_selection_ok() and getattr(self, "_niimbot_connected", False))

    def _bean_of_roast(self, data: dict, fname: str):
        """The green bean a roast was made from, else a bean named after the roast."""
        from tilaucore.beans import GreenBean  # noqa: PLC0415
        bean_field = (data or {}).get("beans", "") or ""
        match = self.uuid_pattern.search(bean_field)
        if match and self.cave and getattr(self.cave, "green_beans", None):
            bean = getattr(self, "uuidmap", {}).get(match.group(1))
            if bean is not None:
                return bean
        name = str((data or {}).get("title") or "").strip() or Path(fname).stem
        return GreenBean(name=name)

    @pyqtSlot()
    def generate_and_print_blend_label(self) -> None:
        """One label for 2 or 3 roasts mixed after roasting: their coffees and shares."""
        from tilaucore import label_30mm, tasting_log  # noqa: PLC0415
        from tilauscope.cave.blend_dialog import ask_blend  # noqa: PLC0415
        from tilauscope.label_printer import paint_30mm  # noqa: PLC0415
        title = QApplication.translate("tilauscope_beancave", "Blend label")
        running = getattr(self, "niimbot_thread", None)
        try:
            busy = running is not None and running.isRunning()
        except RuntimeError:  # C++ object already deleted by its finished → deleteLater
            busy = False
        if busy:
            self._show_message(self, title,
                QApplication.translate("tilauscope_beancave", "A print is already in progress"),
                QMessageBox.Icon.Warning)
            return
        fnames = self.selected_roast_fnames()
        if not self._blend_selection_ok():
            self._show_message(self, title,
                QApplication.translate("tilauscope_beancave", "Select 2 or 3 roasts for a blend label."),
                QMessageBox.Icon.Warning)
            return
        try:
            if self.np is None:
                raise ValueError(QApplication.translate("tilauscope_beancave", "Printer: Disconnected"))
            self._check_roll_read()
            if self.np.paper_height != 30:
                raise ValueError(QApplication.translate("tilauscope_beancave",
                    "The blend label needs 50 × 30 mm labels") + f" ({self.np.paper_width}x{self.np.paper_height})")
            tastings = tasting_log.load(getattr(self, 'beancave_directory', None)).entries
            roasts = []
            for fname in fnames:
                data = self.get_alog_data(Path(self.alog_directory) / fname)
                if data is None:
                    raise ValueError(QApplication.translate("tilauscope_beancave", "Could not read") + f" {fname}")
                tasting = tastings.get(str(data.get('roastUUID') or ''))
                roasts.append((self._bean_of_roast(data, fname), data,
                               list(tasting.tasted_notes or []) if tasting else []))

            def render(shares: list[int]):
                parts = [(bean, data, share, notes) for (bean, data, notes), share in zip(roasts, shares, strict=True)]
                return paint_30mm(label_30mm.blend_layout(parts, lambda text: QApplication.translate(*text)))

            colours = [self._comparison_colour(i) for i in range(len(roasts))]
            choice = ask_blend(self, [bean.name or "" for bean, _data, _notes in roasts], colours, render)
            if choice is not None:
                shares, copies = choice
                self._start_label_print(render(shares), copies)
        except ValueError as e:
            self._show_message(self, title, str(e), QMessageBox.Icon.Warning)
        except Exception as e:  # noqa: BLE001
            self._show_message(self, title,
                QApplication.translate("Error Message", "Error") + f" : {e}", QMessageBox.Icon.Critical)
            _logd.error(f"Blend label printing error: {e}")

    def _check_roll_read(self) -> None:
        """ValueError, in the operator's words, unless the roll in the connected printer has labels
        left and was read (type and size). Every Niimbot label checks it before its own size rule."""
        if self.np.remaining_labels == 0:
            raise ValueError(QApplication.translate("tilauscope_beancave",
                "There is no more labels on the roll, please load a new roll"))
        if (self.np.paperstyle == Niimprint_PaperType.UNKNOWN
                or self.np.paper_width == 0 or self.np.paper_height == 0):
            raise ValueError(QApplication.translate("tilauscope_beancave",
                "Label size or type of paper was not correctly detected, "
                "please close and retry to open bean cave"))

    def roast_label_image(self, bean, data: dict):
        """The roast's Niimbot label for the roll in the printer: BeanCave's roast print and the result form at
        the end of a roast. ValueError, in the operator's words, when the printer cannot print it."""
        if self.np is not None:
            self._check_roll_read()
        paper_height = 0 if self.np is None else self.np.paper_height
        paper_width  = 0 if self.np is None else self.np.paper_width
        if paper_height not in (30, 80):
            raise ValueError(QApplication.translate("tilauscope_beancave", "unsupported paper size")
                             + f" {paper_width}x{paper_height}")
        # ── Construction de l'image déléguée à NiimbotLabelBuilder ──────────
        from tilaucore import tasting_log
        from tilauscope.label_printer import NiimbotLabelBuilder
        tasting = tasting_log.load(getattr(self, 'beancave_directory', None)).entries.get(str(data.get('roastUUID') or ''))
        return NiimbotLabelBuilder().build(bean, data, paper_height,
                                           tasted_notes=tasting.tasted_notes if tasting else None)

    def preview_roast_label(self, img, parent) -> int:
        """The label as it will print, over `parent` (BeanCave, or the result form): the copies asked for,
        0 when the operator cancels."""
        WIDTH_PX, HEIGHT_PX = img.size
        from PIL.ImageQt import ImageQt
        qimage = ImageQt(img)
        pixmap = QPixmap.fromImage(qimage)
        pixmap = pixmap.scaled(
            int(WIDTH_PX * 1.0), int(HEIGHT_PX * 1.0),
            Qt.AspectRatioMode.KeepAspectRatio,
        )

        # ── Dialog frameless + card THEME ────────────────────────────────
        preview_dialog = QDialog(parent)
        preview_dialog.setWindowTitle(
            QApplication.translate("tilauscope_beancave", "Preview for {0}").format(
                niimbot_display_name(self.np))
        )
        preview_dialog.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        preview_dialog.setWindowFlags(
            Qt.WindowType.Dialog |
            Qt.WindowType.FramelessWindowHint
        )

        outer_layout = QVBoxLayout(preview_dialog)
        outer_layout.setContentsMargins(0, 0, 0, 0)

        card = QFrame()
        card.setObjectName("NiimbotPreviewCard")
        card.setStyleSheet(f"""
            #NiimbotPreviewCard {{
                background-color : {THEME['BG']};
                border           : 2px solid {THEME['ACCENT']};
                border-radius    : 14px;
            }}
        """)
        outer_layout.addWidget(card)

        root = QVBoxLayout(card)
        root.setContentsMargins(20, 18, 20, 18)
        root.setSpacing(14)

        # Titre
        title_lbl = QLabel(
            QApplication.translate("tilauscope_beancave", "Preview for {0}").format(
                niimbot_display_name(self.np))
        )
        title_lbl.setStyleSheet(f"""
            color        : {THEME['ACCENT']};
            font-size    : 13px;
            font-weight  : 800;
            letter-spacing: 1px;
        """)
        root.addWidget(title_lbl)

        # Séparateur
        sep = QFrame()
        sep.setFrameShape(QFrame.Shape.HLine)
        sep.setStyleSheet(f"color: {THEME['BORDER']};")
        root.addWidget(sep)

        # Image de prévisualisation
        img_lbl = QLabel()
        img_lbl.setPixmap(pixmap)
        img_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
        img_lbl.setStyleSheet(f"""
            background-color : {THEME['SURFACE']};
            border           : 1px solid {THEME['BORDER']};
            border-radius    : 6px;
            padding          : 8px;
        """)
        root.addWidget(img_lbl)

        # Boutons
        btn_print  = QPushButton("🖨  " + QApplication.translate("tilauscope_beancave", "Print now"))
        btn_cancel = QPushButton(QApplication.translate("Button", "Cancel"))

        btn_print.setMinimumHeight(36)
        btn_cancel.setMinimumHeight(36)

        btn_print.setStyleSheet(f"""
            QPushButton {{
                background-color : {THEME['ACCENT']};
                color            : {THEME['BG']};
                border           : none;
                border-radius    : 6px;
                padding          : 8px 18px;
                font-size        : 11px;
                font-weight      : 700;
            }}
            QPushButton:hover {{
                background-color : {THEME['LAVENDER']};
            }}
            QPushButton:pressed {{
                background-color : {THEME['SURFACE']};
                color            : {THEME['ACCENT']};
                border           : 1px solid {THEME['ACCENT']};
            }}
        """)
        btn_cancel.setStyleSheet(f"""
            QPushButton {{
                background-color : transparent;
                color            : {THEME['OVERLAY1']};
                border           : none;
                padding          : 6px 12px;
                font-size        : 10px;
            }}
            QPushButton:hover {{
                color : {THEME['TEXT']};
            }}
        """)

        # Copies counter (default 1) — prints the same label N times.
        copies_lbl = QLabel(QApplication.translate("tilauscope_beancave", "Copies"))
        copies_lbl.setStyleSheet(
            f"color:{THEME['SUBTEXT']};font-size:11px;border:none;")
        copies_spin = QSpinBox()
        copies_spin.setRange(1, 50)
        copies_spin.setValue(1)
        copies_spin.setFixedWidth(70)
        copies_spin.setStyleSheet(f"""
            QSpinBox {{
                background:{THEME['SURFACE']}; color:{THEME['TEXT']};
                border:1px solid {THEME['BORDER']}; border-radius:6px;
                padding:4px 6px; font-size:12px;
            }}
        """)

        btn_row = QHBoxLayout()
        btn_row.addWidget(copies_lbl)
        btn_row.addWidget(copies_spin)
        btn_row.addStretch()
        btn_row.addWidget(btn_print)
        btn_row.addWidget(btn_cancel)
        root.addLayout(btn_row)

        btn_print.clicked.connect(preview_dialog.accept)
        btn_cancel.clicked.connect(preview_dialog.reject)

        accepted = preview_dialog.exec() == QDialog.DialogCode.Accepted
        copies = int(copies_spin.value())
        preview_dialog.deleteLater()
        return copies if accepted else 0

    @pyqtSlot(int, int)
    def _on_print_progress(self, done: int, total: int) -> None:
        """Progression ligne par ligne à l'intérieur d'une étiquette (np → GUI).

        The label is sent once, then the printer burns the copies: the ring fills
        once over the whole run, and is full only when the last one is reported out.
        """
        pill = getattr(self, "_print_pill", None)
        if pill is None or total <= 0:
            return
        from tilauscope.niimprint import copies_progress  # noqa: PLC0415
        copies = max(1, int(getattr(self, "_roast_print_copies", 1)))
        pill.progress.setRange(0, copies)   # a single label's pill starts as a sweep
        self._roast_print_sent = done / float(total)
        pill.progress.set_value(copies_progress(
            self._roast_print_sent, int(getattr(self, "_roast_print_out", 0)), copies))

    @pyqtSlot(int, int)
    def _on_roast_copy_progress(self, out: int, n: int) -> None:
        """Worker signal each time the printer reports one more copy out."""
        self._roast_print_out = out
        self._roast_print_copies = n
        pill = getattr(self, "_print_pill", None)
        if pill is None:
            return
        from tilauscope.niimprint import copies_progress  # noqa: PLC0415
        if n > 1:
            pill.set_step(out, n)   # a single label has nothing to count
        pill.progress.set_value(copies_progress(
                float(getattr(self, "_roast_print_sent", 1.0)), out, n))

    def _on_print_success(self):
        # Décrémenter remaining_labels localement du nombre d'exemplaires réellement
        # sortis (le prochain poll RFID confirmera le compteur du rouleau).
        copies  = int(getattr(self, "_roast_print_copies", 1))
        worker  = getattr(self, "niimbot_worker", None)
        printed = int(getattr(worker, "printed", copies) or 0)
        if self.np is not None and self.np.remaining_labels > 0:
            self.np.remaining_labels = max(0, self.np.remaining_labels - printed)
        self._roast_print_copies = 1
        self._roast_print_out = 0
        # Remettre TOUT DE SUITE le statut imprimante (avec le compteur mis à
        # jour), sans attendre le poll.
        if (hasattr(self, "niimbot_overlay") and self.niimbot_overlay
                and self.np is not None and self.np.paper_height > 0):
            text, color = self._niimbot_ready_status()
            self.niimbot_overlay.update_status(text, color)
        # Poll RFID différé pour confirmer le compteur réel du rouleau.
        QTimer.singleShot(500, self._on_niimbot_poll_tick)

        # Le résultat est porté par la pastille : plus de popup modale pour un
        # succès ordinaire. Seul le rouleau bientôt vide justifie de couper
        # l'opérateur, parce que c'est un geste à faire avant le prochain lot.
        if printed < copies:
            done = QApplication.translate("tilauscope_common",
                "Stopped after {0} of {1} labels").format(printed, copies)
        elif printed > 1:
            done = QApplication.translate("tilauscope_beancave",
                "{0} labels printed").format(printed)
        else:
            done = QApplication.translate("tilauscope_common", "Label printed")
        pill = getattr(self, "_print_pill", None)
        self._print_pill = None
        if pill is not None:
            pill.succeed("🖨  " + done)

        if (self.np is not None and self.np.total_labels > 0
                and float(self.np.remaining_labels) <= float(self.np.total_labels) * 0.1):
            self._show_message(self,
                _print_title(self.np),
                f"{self.np.remaining_labels} " + QApplication.translate("tilauscope_beancave",
                    "label(s) remaining on the roll, consider changing the roll."))

    def _on_print_error(self, message):
        # Forcer un poll pour remettre l'overlay à jour après l'erreur
        self._roast_print_copies = 1
        self._roast_print_out = 0
        QTimer.singleShot(500, self._on_niimbot_poll_tick)
        # La pastille rouge reste jusqu'à ce que l'opérateur la ferme ; la boîte
        # porte le détail imprimante, qui ne tient pas sur une ligne.
        pill = getattr(self, "_print_pill", None)
        self._print_pill = None
        if pill is not None:
            pill.fail("🖨  " + QApplication.translate(
                "tilauscope_common", "Printing stopped — see the message"))
        show_styled_message(self,
                            _print_title(self.np),
                            QApplication.translate(
                                "tilauscope_common",
                                "The label did not print: {0}\n\nCheck the printer is on and the roll "
                                "is loaded, then try again.").format(message),
                            QMessageBox.Icon.Warning)

    def _on_print_unconfirmed(self) -> None:
        from tilauscope.niimprint import unconfirmed_message, unconfirmed_pill_text  # noqa: PLC0415
        self._roast_print_copies = 1
        self._roast_print_out = 0
        QTimer.singleShot(500, self._on_niimbot_poll_tick)
        pill = getattr(self, "_print_pill", None)
        self._print_pill = None
        if pill is not None:
            pill.fail("🖨  " + unconfirmed_pill_text())
        show_styled_message(self,
                            _print_title(self.np),
                            unconfirmed_message(), QMessageBox.Icon.Warning)

    def print_niimbot_image_async(self, img, on_finished, on_error, on_unconfirmed=None) -> None:
        """Print one 1-bit image on the connected Niimbot, no UI popup here.

        For satellite dialogs (Brew Advisor dial-in) that render their own
        in-window status. ``on_finished()`` / ``on_error(str)`` run on the GUI
        thread. ``on_unconfirmed()`` runs when the printer never confirmed the
        label; without it, ``on_error`` receives the short "not confirmed" text.
        BLE access is serialised by NiimbotBLE's internal lock, so this
        coexists safely with the 5 s heartbeat poll. The BeanCave printer
        overlay + remaining-labels counter are refreshed on success."""
        if self.np is None or not self._niimbot_connected:
            on_error(QApplication.translate("tilauscope_beancave", "Printer not ready"))
            return
        if getattr(self, "_sat_niimbot_thread", None) is not None and self._sat_niimbot_thread.isRunning():
            on_error(QApplication.translate("tilauscope_beancave", "A print is already in progress"))
            return
        self._sat_niimbot_thread = QThread()
        self._sat_niimbot_worker = NiimbotWorker(self.np, img, self.np.paperstyle)
        self._sat_niimbot_worker.moveToThread(self._sat_niimbot_thread)
        self._sat_niimbot_thread.started.connect(self._sat_niimbot_worker.run)

        def _post_ok():
            if self.np is not None and self.np.remaining_labels > 0:
                self.np.remaining_labels -= 1
            if (hasattr(self, "niimbot_overlay") and self.niimbot_overlay
                    and self.np is not None and self.np.paper_height > 0):
                text, color = self._niimbot_ready_status()
                self.niimbot_overlay.update_status(text, color)
            QTimer.singleShot(500, self._on_niimbot_poll_tick)

        self._sat_niimbot_worker.print_finished.connect(_post_ok)
        self._sat_niimbot_worker.print_finished.connect(on_finished)
        self._sat_niimbot_worker.print_error.connect(on_error)
        if on_unconfirmed is None:
            from tilauscope.niimprint import unconfirmed_pill_text  # noqa: PLC0415
            on_unconfirmed = lambda: on_error(unconfirmed_pill_text())  # noqa: E731
        self._sat_niimbot_worker.print_unconfirmed.connect(on_unconfirmed)
        for sig in (self._sat_niimbot_worker.print_finished, self._sat_niimbot_worker.print_error,
                    self._sat_niimbot_worker.print_unconfirmed):
            sig.connect(self._sat_niimbot_thread.quit)
        # the worker goes with its thread object, never by its own deleteLater
        self._sat_niimbot_thread._worker = self._sat_niimbot_worker
        self._sat_niimbot_thread.finished.connect(self._sat_niimbot_thread.deleteLater)
        self._sat_niimbot_thread.finished.connect(lambda: setattr(self, "_sat_niimbot_thread", None))
        self._sat_niimbot_thread.start()

    def generate_and_print_pdf_label(self):
        # get roast selected file
        alog_full_path = self.selected_roast_path()
        if alog_full_path is None:
            self._show_message(self,
                                QApplication.translate("tilauscope_beancave","TilauScope load"),
                                QApplication.translate("tilauscope_beancave","Please, select a roast fist from the list."),
                                QMessageBox.Icon.Warning)
            return
        alog_filename = alog_full_path.name

        if not alog_full_path.exists():
            self._show_message(self, QApplication.translate("tilauscope_beancave","File Error"),
                                 QApplication.translate("tilauscope_beancave","File not found")+f": {alog_full_path}",
                                 QMessageBox.Icon.Critical)
            _logd.error(f"aLog file not found for loading: {alog_full_path}")
            return
        roast_properties = self.get_alog_data(alog_full_path)
        if roast_properties is None:
            self._show_message(self,
                QApplication.translate("Error Message", "Error"),
                QApplication.translate("tilauscope_common", "PDF file was not generated."),
                QMessageBox.Icon.Warning)
            return
        if alog_filename:
            # 'bean' field usually contains something like "Bean Name (uuid: xxxxxxxx-xxxx-...)"
            bean_field = roast_properties.get("beans", "")
            target_bean = None
            # 2. Search for 'uuid: <uuid value>' in the bean field
            uuid_match = self.uuid_pattern.search(bean_field)
            if uuid_match:
                target_uuid = uuid_match.group(1)
                # 3. Load the bean from GreenBean objects
                if self.cave and self.cave.green_beans:
                    target_bean = self.uuidmap.get(target_uuid)
                    if target_bean is None:
                        self._show_message(self,
                            QApplication.translate("tilauscope_beancave", "Missing Bean"),
                            QApplication.translate("tilauscope_beancave", "This roast is linked to a bean that no longer exists in your cave."),
                            QMessageBox.Icon.Warning)
                        return
            downloads_dir = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DownloadLocation)
            if not downloads_dir:
                downloads_dir = str(Path.home() / "Downloads")
            default_name = str(Path(downloads_dir) / f"roast_label_{alog_filename}.pdf")
            file_path = self._open_file_dialog_save( QApplication.translate("tilauscope_common", "Save Label PDF"), default_name, QApplication.translate("tilauscope_common", "PDF Files (*.pdf)"))
            if file_path:
                from tilauscope.label_printer import RoastedBeanLabelPrinter
                printer = RoastedBeanLabelPrinter()
                try:
                    success = printer.print_to_label(roast_properties, target_bean, file_path)
                    if success:
                        self._show_message(self,
                                        QApplication.translate("tilauscope_common","Success"),
                                        QApplication.translate("tilauscope_beancave","Label saved to")+f" {file_path}")
                        self.try_to_open_file(file_path)
                    else:
                        self._show_message(self,
                                QApplication.translate("Error Message","Error"),
                                QApplication.translate("tilauscope_common","PDF file was not generated."),
                                QMessageBox.Icon.Warning)
                except Exception as e:
                    _logd.error(f"error printing to pdf: {e}")
                    self._show_message(self,
                        QApplication.translate("Error Message", "Error"),
                        QApplication.translate("tilauscope_common", "PDF file was not generated."),
                        QMessageBox.Icon.Warning)


    @pyqtSlot()
    def on_print_label_clicked(self):
        # 1. Get selected bean data
        selected_rows = self.datatable.selectionModel().selectedRows()
        if not selected_rows:
            self._show_message(self,
                                QApplication.translate("Button","Select"),
                                QApplication.translate("tilauscope_beancave","Please select a bean from the table first."),
                                QMessageBox.Icon.Warning)
            return

        bean = self.selected_green_bean()

        if bean:
            # 2. Ask where to save
            downloads_dir = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DownloadLocation)
            if not downloads_dir:
                downloads_dir = str(Path.home() / "Downloads")
            default_name = str(Path(downloads_dir) / f"Label_{bean.name}.pdf")
            file_path = self._open_file_dialog_save(
                QApplication.translate("tilauscope_common", "Save Label PDF"), default_name,
                QApplication.translate("tilauscope_common", "PDF Files (*.pdf)"))

            if file_path:
                from tilauscope.label_printer import GreenBeanLabelPrinter
                logo_path = Path(getAppPath()) / "tilauscope.png"
                printer = GreenBeanLabelPrinter(logo_path) # set a logo if any
                success = printer.print_to_label(bean, file_path)

                if success:
                    self._show_message(self,
                                            QApplication.translate("tilauscope_common","Success"),
                                            QApplication.translate("tilauscope_beancave","Label saved to")+f" {file_path}")
                    self.try_to_open_file(file_path)
                else:   # an older file of that name would open as if it were this label
                    self._show_message(self,
                                       QApplication.translate("tilauscope_common", "Save Error"),
                                       QApplication.translate("tilauscope_beancave", "Unable to save file") + f" '{file_path}'.",
                                       QMessageBox.Icon.Warning)

    # Export the selected bean sheet as a shareable landscape JPEG
    def on_share_coffee(self, _checked: bool = False) -> None:
        """Share & print › Share this coffee: the selected coffee in one file."""
        bean = self.selected_green_bean()
        if not bean:
            return
        try:
            from tilauscope.coffee_share import gather
            from tilauscope.coffee_share_dialog import open_share_coffee
            open_share_coffee(self, gather(bean, self._metadata_cache.records.values(), self.beancave_directory))
        except Exception:  # pylint: disable=broad-except
            _logd.exception("share coffee failed")

    def on_import_coffee(self, _checked: bool = False, path: str = "") -> None:
        """+ New bean › Import a coffee: a package shared by another roaster, or moved from another computer.

        ``path`` is the package the system handed over (double-click, share); without it the operator picks one.
        """
        try:
            self._import_coffee(path)
        except Exception as e:  # pylint: disable=broad-except
            _logd.exception("import coffee failed")
            self._show_message(self, QApplication.translate("tilauscope_beancave", "Import coffee"),
                               QApplication.translate("tilauscope_common", "An unexpected error occurred") + f": {e}",
                               QMessageBox.Icon.Warning)

    def _import_coffee(self, chosen: str = "") -> None:
        from PyQt6.QtWidgets import QFileDialog  # noqa: PLC0415
        from tilaucore import coffee_share as core  # noqa: PLC0415
        from tilaucore.archive import ArchiveError  # noqa: PLC0415
        from tilauscope import coffee_share  # noqa: PLC0415
        from tilauscope.backup import app_version  # noqa: PLC0415
        from tilauscope.coffee_share_dialog import ask_import  # noqa: PLC0415
        title = QApplication.translate("tilauscope_beancave", "Import coffee")
        if not self.is_directory_defined:
            self._show_message(self, title, QApplication.translate("tilauscope_beancave", "Set the BeanCave and roast folders first, in Configuration › BEANCAVE."), QMessageBox.Icon.Warning)
            return
        if not chosen:
            folder = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DownloadLocation) or str(Path.home())
            chosen, _ = QFileDialog.getOpenFileName(
                self, title, folder, QApplication.translate("tilauscope_beancave", "TilauScope coffee") + f" (*{core.EXTENSION})")
            if not chosen:
                return
        version, build = app_version()
        try:
            package = core.read_package(Path(chosen), version=version, build=build)
        except ArchiveError as e:
            text = (QApplication.translate("tilauscope_beancave", "This coffee comes from a newer TilauScope ({0}). Update TilauScope, then import it. Nothing was changed.").format(str(e))
                    if e.kind == ArchiveError.NEWER else
                    QApplication.translate("tilauscope_beancave", "This file is damaged or incomplete. Nothing was changed."))
            self._show_message(self, title, text, QMessageBox.Icon.Warning)
            return
        self._ensure_cave()   # a new folder holds no library yet
        plan = coffee_share.preview(package, self.cave.green_beans, self._metadata_cache.records.values(),
                                    self.aw.qmc.roastertype_setup)
        replace = ask_import(self, package, plan)
        if replace is None:
            return
        if coffee_share.apply_import(package, beans=self.cave.green_beans, preview=plan,
                                     alog_directory=self.alog_directory, cave_directory=self.beancave_directory,
                                     replace_record=replace, stock_taken_roasts=self.cave.stock_taken_roasts):
            if not self.save_green_beans():
                self.populate_table()
                return   # BeanCave has said why the library was not saved
            self.uuidmap = {b.uuid: b for b in self.cave.green_beans if b.uuid}
        self.populate_table()
        self.trigger_cache_refresh()
        self._show_message(self, title, QApplication.translate("tilauscope_beancave", "Coffee imported: {0}").format(package.bean.name))

    def on_export_social_card(self):
        selected_rows = self.datatable.selectionModel().selectedRows()
        if not selected_rows:
            self._show_message(self,
                                QApplication.translate("Button","Select"),
                                QApplication.translate("tilauscope_beancave","Please select a bean from the table first."),
                                QMessageBox.Icon.Warning)
            return

        bean = self.selected_green_bean()
        if not bean:
            return

        downloads_dir = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DownloadLocation)
        if not downloads_dir:
            downloads_dir = str(Path.home() / "Downloads")
        safe_name = _safe_filename(bean.name, "bean")
        default_name = str(Path(downloads_dir) / f"{safe_name}.jpg")
        file_path = self._open_file_dialog_save(
            QApplication.translate("tilauscope_beancave","Save Bean Card"),
            default_name, "JPEG Images (*.jpg)")
        if not file_path:
            return

        try:
            from tilauscope.beancave_social_card import GreenBeanSocialCard
            ok = GreenBeanSocialCard().save_jpeg(bean, file_path)
        except Exception as e:
            _logd.error(f"Bean card export failed: {e}", exc_info=True)
            ok = False

        if ok:
            self._show_message(self,
                                QApplication.translate("tilauscope_common","Success"),
                                QApplication.translate("tilauscope_beancave","Bean card saved to")+f" {file_path}")
            self.try_to_open_file(file_path)
        else:
            self._show_message(self,
                                QApplication.translate("Error Message","Error"),
                                QApplication.translate("tilauscope_beancave","The bean card could not be generated."),
                                QMessageBox.Icon.Warning)
