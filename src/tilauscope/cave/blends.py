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

"""The blends of BeanCave: roasts mixed after roasting, kept in the library (tilaucore.blends).

Combined from the roasts selected together in the list, kept with how they tasted, made
again with today's roasts and printed as one label. blends_view and blend_dialog show them.
"""

from __future__ import annotations

import copy
import functools
from collections.abc import Callable, Sequence
from dataclasses import replace
from datetime import datetime
from pathlib import Path
from typing import Any

from PyQt6.QtCore import QLocale
from PyQt6.QtGui import QPixmap
from PyQt6.QtWidgets import QApplication, QDialog, QMessageBox, QWidget

from tilaucore import blends as blend_book
from tilaucore import label_30mm, tasting_log
from tilaucore.beans import Blend, BlendMade, BlendRoast, GreenBean
from tilauscope.cave.blend_dialog import BlendLabelDialog
from tilauscope.cave.blends_view import BlendDetail, BlendList, BlendNameDialog, BlendPicks, BlendTastingDialog
from tilauscope.cave.common import _logd
from tilauscope.tilauscope_types import show_styled_message


def _today() -> str:
    return datetime.now().astimezone().date().isoformat()


def _told(method: Callable[..., Any]) -> Callable[..., Any]:
    """A gesture on a blend: what goes wrong is told, never let out of the Qt slot (it would close the app)."""
    @functools.wraps(method)
    def run(self: Any, *args: Any) -> Any:
        try:
            return method(self, *args)
        except ValueError as e:
            self._say_about_blend(str(e))
        except Exception as e:  # noqa: BLE001  pylint: disable=broad-except
            _logd.exception("blend: %s failed", method.__name__)
            self._say_about_blend(QApplication.translate("Error Message", "Error") + f" : {e}", QMessageBox.Icon.Critical)
        return None
    return run


class BlendsMixin:
    """The Blends side of the Roasts tab. A plain mixin, as the others: see ViewerMixin."""

    _blend_made: str = ''                               # the mix shown, '' for the latest
    _blend_dialog: BlendLabelDialog | None = None       # open: its Print follows the printer

    # ── The two sides of the Roasts tab ──────────────────────────────────────

    def _build_blend_list(self) -> QWidget:
        self.blend_list = BlendList(self._comparison_colour)
        self.blend_list.chosen.connect(self._on_blend_chosen)
        return self.blend_list

    def _build_blend_detail(self) -> QWidget:
        self.blend_detail = BlendDetail(self._comparison_colour, self.niimbot_overlay, self.print_saved_blend,
                                        self.taste_blend, self.rename_blend, self.delete_blend)
        self.blend_detail.again_requested.connect(self.make_blend_again)
        self.blend_detail.made_chosen.connect(self._on_blend_mix_chosen)
        self.blend_detail.pick_requested.connect(lambda: self._show_roast_side(0))
        return self.blend_detail

    @_told
    def _show_roast_side(self, side: int) -> None:
        """0: the roasts; 1: the saved blends, in the list and beside it."""
        self.roast_side_switch.set_current(side)
        self.roast_side_stack.setCurrentIndex(side)
        self.roast_detail_stack.setCurrentIndex(side)
        self.roast_total_label.setVisible(side == 0)
        if side == 1:
            self._refresh_blends()

    def _refresh_blends(self, select: str = '') -> None:
        """The list and the blend shown, from the library as it is now; nothing while the roasts are shown."""
        switch = getattr(self, 'roast_side_switch', None)
        if switch is None or switch.current() != 1:
            return
        self.blend_list.show_blends(self._saved_blends(), select or self.blend_list.current(), self._blend_locale())
        self._show_blend()

    def _on_blend_chosen(self, _uuid: str) -> None:
        self._blend_made = ''
        self._show_blend()

    def _on_blend_mix_chosen(self, uuid: str) -> None:
        self._blend_made = uuid
        self._show_blend()

    @_told
    def _show_blend(self) -> None:
        shown = self._shown_blend()
        if shown is None:
            if not self._saved_blends():
                self.blend_detail.show_none()
        else:
            blend, made = shown
            pixmap = None
            try:
                from PIL.ImageQt import ImageQt  # noqa: PLC0415
                pixmap = QPixmap.fromImage(ImageQt(self._blend_label(made.roasts)))
            except Exception:  # noqa: BLE001  pylint: disable=broad-except
                _logd.exception("blend label preview failed")
            self.blend_detail.show_blend(blend, made, pixmap, self._blend_locale())
        self._update_blend_actions()

    # ── What is kept ─────────────────────────────────────────────────────────

    def _saved_blends(self) -> list[Blend]:
        return list(getattr(self.cave, 'blends', None) or []) if self.cave is not None else []

    def _shown_blend(self) -> tuple[Blend, BlendMade] | None:
        uuid = self.blend_list.current()
        blend = next((b for b in self._saved_blends() if uuid and b.uuid == uuid and b.made), None)
        if blend is None:
            return None
        return blend, next((m for m in blend.made if m.uuid == self._blend_made), blend.made[0])

    def _change_blends(self, change: Callable[[list[Blend]], object]) -> bool:
        """Change the library's blends and save it; False, and nothing changed, when it was not saved."""
        if getattr(self, '_library_unreadable', False) or getattr(self, '_library_read_only', False):
            return self.save_green_beans()   # says why, saves nothing
        self._ensure_cave()
        before = copy.deepcopy(self.cave.blends)
        try:
            change(self.cave.blends)
            saved = self.save_green_beans()
        except Exception:
            self.cave.blends = before
            raise
        if not saved:
            self.cave.blends = before
        return saved

    def _blend_locale(self) -> QLocale:
        name = getattr(getattr(self.aw, 'qmc', None), 'locale_str', None)
        return QLocale(name) if isinstance(name, str) and name else QLocale()

    def _say_about_blend(self, text: str, icon: QMessageBox.Icon = QMessageBox.Icon.Warning) -> None:
        self._show_message(self._blend_dialog or self, QApplication.translate("tilauscope_beancave", "Blends"), text, icon)

    # ── The roasts of a blend ────────────────────────────────────────────────

    def _bean_of_roast(self, data: dict, fname: str) -> GreenBean:
        """The green bean a roast was made from, else a bean named after the roast."""
        match = self.uuid_pattern.search((data or {}).get("beans", "") or "")
        if match and self.cave and getattr(self.cave, "green_beans", None):
            bean = getattr(self, "uuidmap", {}).get(match.group(1))
            if bean is not None:
                return bean
        return GreenBean(name=str((data or {}).get("title") or "").strip() or Path(fname).stem)

    def _blend_roasts(self, fnames: Sequence[str]) -> list[BlendRoast]:
        """The roasts as a blend keeps them, their shares still to be set."""
        tastings = tasting_log.load(getattr(self, 'beancave_directory', None)).entries
        out = []
        for fname in fnames:
            data = self.get_alog_data(Path(self.alog_directory) / fname)
            if data is None:
                raise ValueError(QApplication.translate("tilauscope_beancave", "Could not read") + f" {fname}")
            tasting = tastings.get(str(data.get('roastUUID') or ''))
            out.append(blend_book.roast_of(self._bean_of_roast(data, fname), data, 0,
                                           list(tasting.tasted_notes or []) if tasting else []))
        return out

    @staticmethod
    def _shared_out(roasts: Sequence[BlendRoast], shares: Sequence[int]) -> list[BlendRoast]:
        return [replace(roast, share=share) for roast, share in zip(roasts, shares, strict=True)]

    @staticmethod
    def _blend_label(roasts: Sequence[BlendRoast]) -> Any:
        from tilauscope.label_printer import paint_30mm  # noqa: PLC0415
        return paint_30mm(blend_book.label(roasts, lambda text: QApplication.translate(*text)))

    # ── Printing ─────────────────────────────────────────────────────────────

    def _blend_printer_ready(self) -> bool:
        return bool(getattr(self, '_niimbot_connected', False)) and getattr(self, 'np', None) is not None

    def _update_blend_actions(self) -> None:
        """The blend icon follows the selection, every Print of a blend the printer."""
        action = getattr(self, 'blend_action', None)
        if action is not None:
            action.setEnabled(label_30mm.BLEND_MIN <= len(self.selected_roast_fnames()) <= label_30mm.BLEND_MAX)
        ready = self._blend_printer_ready()
        detail = getattr(self, 'blend_detail', None)
        if detail is not None:
            detail.print_action.setEnabled(ready)
        if self._blend_dialog is not None:
            self._blend_dialog.set_printer_ready(ready)

    @_told
    def _print_blend(self, roasts: Sequence[BlendRoast], copies: int) -> None:
        if self._label_print_busy():
            raise ValueError(QApplication.translate("tilauscope_beancave", "A print is already in progress"))
        if self.np is None:
            raise ValueError(QApplication.translate("tilauscope_beancave", "Printer: Disconnected"))
        self._check_roll_read()
        if self.np.paper_height != 30:
            raise ValueError(QApplication.translate("tilauscope_beancave",
                "The blend label needs 50 × 30 mm labels") + f" ({self.np.paper_width}x{self.np.paper_height})")
        self._start_label_print(self._blend_label(roasts), copies)

    def print_saved_blend(self) -> None:
        shown = self._shown_blend()
        if shown is not None:
            self._print_blend(shown[1].roasts, 1)

    # ── Gestures ─────────────────────────────────────────────────────────────

    def _run_blend_dialog(self, dialog: BlendLabelDialog) -> bool:
        self._blend_dialog = dialog
        try:
            dialog.set_printer_ready(self._blend_printer_ready())
            return dialog.exec() == QDialog.DialogCode.Accepted
        finally:
            self._blend_dialog = None
            if self._print_pill is not None:   # labels still coming out: their progress goes on in BeanCave
                self._print_pill.move_to(self.container, 28, 28)
            dialog.deleteLater()

    @_told
    def blend_selected_roasts(self, _checked: bool = False) -> None:
        """The 2 or 3 roasts selected become a blend: shares, name, label."""
        roasts = self._blend_roasts(self.selected_roast_fnames())
        names = [r.name for r in roasts]
        made: list[str] = []

        @_told
        def save(cave: BlendsMixin, name: str, shares: list[int]) -> bool:
            return cave._change_blends(lambda kept: made.append(
                blend_book.create(kept, name, self._shared_out(roasts, shares), _today()).uuid))

        dialog = BlendLabelDialog(
            self, names, [self._comparison_colour(i) for i in range(len(roasts))],
            lambda shares: self._blend_label(self._shared_out(roasts, shares)),
            name=blend_book.suggested_name(names),
            on_print=lambda shares, copies: self._print_blend(self._shared_out(roasts, shares), copies),
            on_save=lambda name, shares: bool(save(self, name, shares)))
        if self._run_blend_dialog(dialog) and made:
            self._blend_made = ''
            self._show_roast_side(1)
            self.blend_list.search.clear()
            self._refresh_blends(made[-1])

    @_told
    def make_blend_again(self) -> None:
        """The recipe with today's roasts: the latest of each coffee close to its colour, or another one chosen."""
        shown = self._shown_blend()
        if shown is None:
            return
        blend = shown[0]
        # Another roaster's roasts are not in this roaster's jars, nor are simulated ones.
        candidates = [blend_book.Candidate(r.fname, r.group[5:] if r.group.startswith('bean:') else '', r.title,
                                           r.epoch, r.colour) for r in self._roast_model.rows()
                      if not r.shared and not r.simulated]
        picks = BlendPicks([i.name for i in blend.ingredients], blend_book.proposed(blend.ingredients, candidates),
                           [blend_book.choices(i, candidates) for i in blend.ingredients],
                           self._comparison_colour, self._blend_locale())
        read: dict[tuple[str, ...], list[BlendRoast]] = {}

        def roasts(shares: Sequence[int]) -> list[BlendRoast]:
            keys = tuple(picks.keys())
            if keys not in read:
                read[keys] = self._blend_roasts(keys)
            return self._shared_out(read[keys], shares)

        @_told
        def save(cave: BlendsMixin, shares: list[int]) -> bool:
            mixed = roasts(shares)
            return cave._change_blends(lambda kept: blend_book.make_again(
                next(b for b in kept if b.uuid == blend.uuid), mixed, _today()))

        @_told
        def print_label(cave: BlendsMixin, shares: list[int], copies: int) -> None:
            cave._print_blend(roasts(shares), copies)

        dialog = BlendLabelDialog(
            self, picks.names(), [self._comparison_colour(i) for i in range(len(blend.ingredients))],
            lambda shares: self._blend_label(roasts(shares)), title=blend.name, extra=picks,
            on_print=lambda shares, copies: print_label(self, shares, copies),
            on_save=lambda _name, shares: bool(save(self, shares)))
        dialog.bar.set_shares([i.share for i in blend.ingredients])
        dialog.set_roasts(picks.names(), picks.complete())
        picks.changed.connect(lambda: dialog.set_roasts(picks.names(), picks.complete()))
        if self._run_blend_dialog(dialog):
            self._blend_made = ''
            self._refresh_blends(blend.uuid)

    @_told
    def taste_blend(self) -> None:
        shown = self._shown_blend()
        if shown is None:
            return
        blend, made = shown
        dialog = BlendTastingDialog(self, blend, made, self._blend_locale())

        def change(kept: list[Blend]) -> None:
            # by uuid: a save refused before put copies back in the library
            mix = next(m for b in kept if b.uuid == blend.uuid for m in b.made if m.uuid == made.uuid)
            mix.verdict, mix.tasted_notes, mix.notes = dialog.verdict(), dialog.tasted_notes(), dialog.notes.toPlainText().strip()
        try:
            while dialog.exec() == QDialog.DialogCode.Accepted:   # not saved: back with what was typed
                if self._change_blends(change):
                    break
        finally:
            dialog.deleteLater()
        self._refresh_blends(blend.uuid)

    @_told
    def rename_blend(self) -> None:
        shown = self._shown_blend()
        if shown is None:
            return
        blend = shown[0]
        dialog = BlendNameDialog(self, blend.name)
        try:
            if dialog.exec() != QDialog.DialogCode.Accepted:
                return
            name = blend_book.clean_name(dialog.name_edit.text(), blend.made[0].roasts)
        finally:
            dialog.deleteLater()
        self._change_blends(lambda _kept: setattr(blend, 'name', name))
        self._refresh_blends(blend.uuid)

    @_told
    def delete_blend(self) -> None:
        shown = self._shown_blend()
        if shown is None:
            return
        blend = shown[0]
        answer = show_styled_message(
            self, QApplication.translate("tilauscope_beancave", "Delete this blend?"),
            f"{blend.name}\n\n" + QApplication.translate("tilauscope_beancave", "Its tastings go with it. The roasts stay."),
            QMessageBox.Icon.Warning, buttons=[QApplication.translate("Button", "Cancel"), QApplication.translate("Button", "Delete")])
        if answer != 1:
            return
        self._change_blends(lambda kept: kept.remove(blend))
        self._blend_made = ''
        self._refresh_blends()
