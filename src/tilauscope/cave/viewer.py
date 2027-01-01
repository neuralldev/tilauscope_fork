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

from typing import Any, TYPE_CHECKING

if TYPE_CHECKING:
    pass  # pylint: disable=unused-import
from contextlib import contextmanager
from functools import partial
import ast  # Import de la bibliothèque ast
import html
import re # For sorting alog files
from datetime import UTC, datetime
from pathlib import Path

#import matplotlib.pyplot as plt
from matplotlib.figure import Figure
from matplotlib.backends.backend_qtagg import FigureCanvasQTAgg as FigureCanvas


from artisanlib.util import cast  # smooth_list moved from tgraphcanvas to util

from artisanlib.atypes import ProfileData

from PyQt6.QtCore import (QDate, QItemSelection, QItemSelectionModel, QLocale, QModelIndex, QPoint, QTime, QStandardPaths, Qt, pyqtSlot, QSettings, QThread, QTimer, QByteArray, QSize,
                          QT_TRANSLATE_NOOP) # @UnusedImport @Reimport  @UnresolvedImport QT_TRANSLATE_NOOP declares strings the extractor must see when translate() is fed a variable
from PyQt6.QtGui import ( QAction, QPixmap, QCursor, QPainter, QKeySequence, QShortcut) # @UnusedImport @Reimport  @UnresolvedImport
from PyQt6.QtWidgets import (QApplication, QVBoxLayout, QHBoxLayout, QLabel, QScrollArea,  # @UnusedImport @Reimport  @UnresolvedImport
                                QPushButton, QWidget, # @UnusedImport @Reimport  @UnresolvedImport
                                QComboBox, QGridLayout, QLineEdit, QMenu, QStackedWidget, QTimeEdit, QWidgetAction,
                                QFrame,
                                QMessageBox, QDialog, QSplitter, QSizePolicy) # @UnusedImport @Reimport  @UnresolvedImport
from PyQt6.QtSvg import QSvgRenderer  # icônes SVG inline pour ZoomToggleButton

# Import QWebEngineView for both PyQt6 and PyQt5

from tilauscope.header_icons import make_icon
from tilauscope.beancave_catalogue import svg_icon
from tilauscope.theme_qss import style_combo_popup, styled_popup_view, tint
from tilauscope.tilauscope_types import (THEME, literal_ampersand, standardization_map,
                                         TilauProgressRow, normalize_timeindex,
                                         RoastingPhase, show_styled_message)
from tilaucore.roast_colour import roast_agtron
from tilaucore.roast_style import recorded_style, style_note
from tilauscope.roast_timeline import RoastReadyDialog
from tilauscope.cave.common import (
    _log, _logd, _PLOT_PALETTE, _safe_filename,
    ror_span_samples, recompute_profile_deltas, ALOG_CACHE_MAX)
from tilauscope.cave.widgets import (
    ZoomToggleButton, CanvasContainer, HoverTooltip)
from tilauscope.cave.workers import (
    _AlogLoadWorker, _AlogListWorker)
from tilauscope.cave.roast_list import (
    SORT_COFFEE, SORT_OLDEST, SORT_RECENT, SVG_SEARCH, BeanFacts, RoastFilterProxy, RoastListModel,
    RoastListView, RoastRow, RoastRowDelegate, RoastSearchField, fold, roast_count_text)
from tilauscope.widgets.controls import SegmentedControl
from tilauscope.cave.blends_view import SVG_BLEND
from tilauscope.cave.viewer_detail import (
    DASH, CurveMessageLabel, KpiTile, PaletteIconButton, PrinterPaletteButton, ResultBanner, SharedBanner, TastingBanner,
    comparison_tiles, custom_range_error, energy_tile, menu_qss, palette_group, roast_facts, roast_tiles)


class ViewerMixin:
    """The Roast viewer tab: the roast list, and loading a roast off the GUI thread.

    A plain mixin, deliberately not a QDialog subclass. Qt registers the slots a
    class declares in that class's own metaobject, and a dialog built from
    several QWidget-derived bases only ever gets the first one's — so a
    @pyqtSlot living in any later slice would be unconnectable.
    """


    def setup_roast_viewer_tab_ui(self) -> None:
        self.roast_viewer_layout = QVBoxLayout()
        if getattr(self.aw, 'tilau_standalone', False):
            self.roast_viewer_layout.addWidget(self._build_awaiting_link_banner())

        # ── Helper SVG inline identique à l'onglet Green Beans ───────────────
        _FS2 = "12px"
        _R2  = "5px"

        def _vbtn(svg_d: str, label: str, stroke: str = THEME["TEXT"],
                  style_extra: str = "") -> QPushButton:
            """Bouton icône SVG + texte, style canonical application."""
            b = QPushButton()
            svg = (
                f'''<svg width="14" height="14" viewBox="0 0 14 14" fill="none"
                  xmlns="http://www.w3.org/2000/svg">
                  <path d="{svg_d}" stroke="{stroke}"
                    stroke-width="1.35" stroke-linecap="round" stroke-linejoin="round"/>
                </svg>'''
            ).encode()
            renderer = QSvgRenderer(QByteArray(svg))
            px = QPixmap(QSize(14, 14))
            px.fill(Qt.GlobalColor.transparent)
            p = QPainter(px)
            renderer.render(p)
            p.end()
            from PyQt6.QtGui import QIcon as _QI2
            b.setIcon(_QI2(px))
            b.setIconSize(QSize(14, 14))
            # Thin space Unicode entre icône et texte (Qt ne supporte pas gap CSS)
            b.setText(" " + QApplication.translate("tilauscope_beancave", label))
            # No sheet unless the caller asked for a tint: a plain toolbar
            # button is what the window's base stylesheet already draws.
            if style_extra:
                b.setStyleSheet(style_extra)
            return b

        _SS_ACCENT2 = f"""
            QPushButton {{
                background-color : {tint('ACCENT', 40)};
                color            : {THEME['ACCENT']};
                border           : 1px solid {tint('ACCENT', 100)};
                border-radius    : {_R2};
                padding          : 5px 12px;
                font-size        : {_FS2};
                font-weight      : bold;
            }}
            QPushButton:hover {{
                background-color : {tint('ACCENT', 70)};
            }}
            QPushButton:disabled {{
                color            : {THEME['SUBTEXT']};
                border-color     : {THEME['BORDER']};
                background-color : {THEME['SURFACE']};
            }}
        """
        # ── One roast's actions, beside its name ─────────────────────────────
        self.load_artisan_button_viewer = _vbtn(
            "M2 7h8M7 3l4 4-4 4M12 2v10", QT_TRANSLATE_NOOP("tilauscope_beancave", "TilauScope"),
            stroke=THEME["ACCENT"], style_extra=_SS_ACCENT2
        )
        self.load_artisan_button_viewer.clicked.connect(self.load_roast_in_artisan)
        self.load_artisan_button_viewer.setToolTip(QApplication.translate("tilauscope_beancave","Load the selected ALog file into TilauScope for detailed analysis."))
        self.load_artisan_button_viewer.setEnabled(False)

        self.load_artisan_background_button_viewer = _vbtn(
            "M3 4h8v7a1 1 0 0 1-1 1H4a1 1 0 0 1-1-1V4zM5 4V3a2 2 0 0 1 4 0v1M10 7h2M10 9.5h2",
            QT_TRANSLATE_NOOP("tilauscope_beancave", "Background")
        )
        self.load_artisan_background_button_viewer.clicked.connect(self.load_roast_in_artisan_background)
        self.load_artisan_background_button_viewer.setToolTip(QApplication.translate("tilauscope_beancave","Load the selected ALog file into TilauScope's background for comparison."))
        self.load_artisan_background_button_viewer.setEnabled(False)
        if getattr(self.aw, 'tilau_standalone', False):
            self.load_artisan_button_viewer.setText(" " + QApplication.translate("tilauscope_beancave", "Open in Artisan"))
            self.load_artisan_button_viewer.setToolTip(QApplication.translate(
                "tilauscope_beancave", "Open the selected roast in Artisan."))
            # Nothing reaches a running Artisan's background from outside it: the
            # "?template" open is lost on its way through the system. Prepare in Artisan
            # carries the reference inside the prepared roast instead.
            self.load_artisan_background_button_viewer.hide()

        # One roast's actions as a palette of icons: the name and a line of help
        # sit in each tooltip. A share strip (label, card, curve, library — and the
        # printer, whose dot tells its state) and a strip for the roast itself.
        # The QActions stay the source of truth for text and enabled state.
        def _action(text: str, slot: Any = None) -> QAction:
            act = QAction(text, self)
            if slot is not None:
                act.triggered.connect(slot)
            return act

        self.print_pdf_label_action = _action(
            QApplication.translate("tilauscope_beancave", "Label (PDF)"), self.generate_and_print_pdf_label)
        self.print_label_action = _action(
            QApplication.translate("tilauscope_beancave", "Print label"), self.generate_and_print_label)
        self.blend_action = _action(
            QApplication.translate("tilauscope_beancave", "Blend these roasts"), self.blend_selected_roasts)
        self.blend_action.setEnabled(False)
        self.roast_card_action = _action(
            QApplication.translate("tilauscope_beancave", "Roast card (PNG)"), self.on_export_roast_card)
        self.curve_image_action = _action(
            QApplication.translate("tilauscope_beancave", "Curve image (PNG)"))
        self.publish_roast_action = _action(
            QApplication.translate("tilauscope_beancave", "Publish to the library…"), self.on_publish_roast)
        self.roast_finished_action = _action(
            QApplication.translate("tilauscope_beancave", "Record result…"), self.on_roast_finished_clicked)
        self.taste_action = _action(QApplication.translate("tilauscope_beancave", "Taste…"), self._open_tasting)
        self.planning_action = _action(
            QApplication.translate("tilauscope_beancave", "Planning"), self.show_roast_ready_view)
        self.dial_in_action = _action(
            QApplication.translate("tilauscope_beancave", "Dial-in"), self.show_barista_expert_view)
        self.data_action = _action(
            QApplication.translate("tilauscope_beancave", "Data"), self.show_data_reader_view)
        self.refresh_action = _action(
            QApplication.translate("tilauscope_beancave", "Refresh list"), self.list_alog_files)
        for action in (self.print_pdf_label_action, self.print_label_action, self.roast_card_action,
                       self.curve_image_action, self.publish_roast_action, self.roast_finished_action, self.taste_action,
                       self.planning_action, self.dial_in_action, self.data_action):
            action.setEnabled(False)

        self.niimbot_overlay = PrinterPaletteButton(
            self.print_label_action,
            "M7 9V4h10v5M7 17H5a1 1 0 0 1-1-1v-6a1 1 0 0 1 1-1h14a1 1 0 0 1 1 1v6a1 1 0 0 1-1 1h-2M7 14h10v6H7z")

        self.roast_share_palette = palette_group([
            PaletteIconButton(self.print_pdf_label_action, "M7 3h7l4 4v14H7zM14 3v4h4M9.5 12.5h5M9.5 16h5",
                              QApplication.translate("tilauscope_beancave", "Save the label as a PDF")),
            self.niimbot_overlay,
            PaletteIconButton(self.roast_card_action, "M4 5h16v14H4zM4 15l4-4 4 4 3-3 5 5M15.5 9.5h.01",
                              QApplication.translate("tilauscope_beancave", "An image of this roast, to share")),
            PaletteIconButton(self.curve_image_action, "M4 4v16h16M7 16c3-1 4-7 7-8s3 2 5 1",
                              QApplication.translate("tilauscope_beancave", "The curve alone, as an image")),
            PaletteIconButton(self.publish_roast_action, "M12 15V4M8 8l4-4 4 4M5 14v5h14v-5",
                              QApplication.translate("tilauscope_beancave", "Share this roast with the community")),
        ])
        self.roast_palette = palette_group([
            PaletteIconButton(self.roast_finished_action, "M9 3h6v3H9zM7 4.5H5V21h14V4.5h-2M9 13.5l2 2 4-4",
                              QApplication.translate("tilauscope_beancave", "Colour, weight and notes after the roast")),
            PaletteIconButton(self.taste_action,
                              "M5 9h12v4a6 6 0 0 1-12 0zM17 10h1.5a2.5 2.5 0 0 1 0 5H17M8 3.5v2.5M11 3.5v2.5M14 3.5v2.5",
                              QApplication.translate("tilauscope_beancave", "Score this roast in the cup")),
            PaletteIconButton(self.planning_action, "M4 6h16v14H4zM4 10h16M8 3v4M16 3v4M8 14h3",
                              QApplication.translate("tilauscope_beancave", "When this coffee is ready to drink")),
            PaletteIconButton(self.dial_in_action, "M4 18a8 8 0 1 1 16 0M12 18l4-5M12 18h.01",
                              QApplication.translate("tilauscope_beancave", "Grind and recipe for this coffee")),
            PaletteIconButton(self.data_action, "M4 5h16v14H4zM4 10h16M4 14.5h16M10 5v14",
                              QApplication.translate("tilauscope_beancave", "Every value recorded during the roast")),
            PaletteIconButton(self.refresh_action,
                              "M20 11a8 8 0 0 0-14.5-4.5L4 8M4 4v4h4M4 13a8 8 0 0 0 14.5 4.5L20 16M20 20v-4h-4",
                              QApplication.translate("tilauscope_beancave", "Read the roast folder again")),
        ])
        # Shown while roasts are compared, for the 2 or 3 of them that make a blend.
        self.blend_palette = palette_group([PaletteIconButton(
            self.blend_action, SVG_BLEND,
            QApplication.translate("tilauscope_beancave", "2 or 3 roasts mixed after roasting: their shares, a name, a label"))])
        self.blend_palette.setVisible(False)
        self.palette_divider = QFrame()
        self.palette_divider.setFixedSize(1, 22)
        self.palette_divider.setStyleSheet(f"background:{THEME['SURFACE1']};")

        # ── The detail head: the roast on screen, or the roasts compared ──────
        self.roast_detail_title = QLabel("")
        self.roast_detail_title.setStyleSheet("font-size: 18px; font-weight: 600;")
        self.roast_detail_title.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        self.roast_detail_title.setMinimumWidth(80)
        self.roast_detail_meta = QLabel("")
        self.roast_detail_meta.setProperty('variant', 'secondary')
        self.roast_compare_chips = QLabel("")
        self.roast_compare_chips.setTextFormat(Qt.TextFormat.RichText)
        self.roast_compare_chips.setWordWrap(True)
        self.roast_compare_clear = QPushButton(
            QApplication.translate("tilauscope_common", "Clear") + " ✕")
        self.roast_compare_clear.setProperty('variant', 'ghost')
        self.roast_compare_clear.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.roast_compare_clear.clicked.connect(self._leave_comparison)
        self.roast_compare_note = QLabel("")
        self.roast_compare_note.setProperty('variant', 'caption')

        title_row = QHBoxLayout()
        title_row.setSpacing(6)
        title_row.addWidget(self.roast_detail_title, 1)
        for widget in (self.load_artisan_button_viewer, self.load_artisan_background_button_viewer,
                       self.palette_divider, self.roast_share_palette, self.roast_palette, self.blend_palette):
            title_row.addWidget(widget)
        meta_row = QHBoxLayout()
        meta_row.addWidget(self.roast_detail_meta, 1)
        meta_row.addWidget(self.roast_compare_chips, 1)
        meta_row.addWidget(self.roast_compare_clear)

        self.roast_result_banner = ResultBanner()
        self.roast_result_banner.record_requested.connect(self.on_roast_finished_clicked)
        self.roast_shared_banner = SharedBanner()
        self.roast_shared_banner.learning_toggled.connect(self._toggle_learning)
        self.roast_tasting_banner = TastingBanner()
        self.roast_tasting_banner.taste_requested.connect(self._open_tasting)
        self.roast_tasting_banner.reference_toggled.connect(self._toggle_reference)

        self.roast_tiles = [KpiTile() for _ in range(4)]
        # Energy of the roast shown; a click opens its energy sheet
        self.roast_energy_tile = KpiTile()
        self.roast_energy_tile.clicked.connect(self._open_roast_energy)
        # A widget, so the curve snapshot can grab the cards with the curve
        self._roast_tiles_strip = QWidget()
        tiles_row = QHBoxLayout(self._roast_tiles_strip)
        tiles_row.setContentsMargins(0, 0, 0, 0)
        tiles_row.setSpacing(8)
        for tile in (*self.roast_tiles, self.roast_energy_tile):
            tiles_row.addWidget(tile, 1)

        self._roast_detail_head = QWidget()
        head_layout = QVBoxLayout(self._roast_detail_head)
        head_layout.setContentsMargins(0, 0, 0, 4)
        head_layout.setSpacing(6)
        head_layout.addLayout(title_row)
        head_layout.addLayout(meta_row)
        head_layout.addWidget(self.roast_compare_note)
        head_layout.addWidget(self.roast_result_banner)
        head_layout.addWidget(self.roast_shared_banner)
        head_layout.addWidget(self._roast_tiles_strip)
        head_layout.addWidget(self.roast_tasting_banner)
        self._show_detail_none()

        splitter = QSplitter(Qt.Orientation.Horizontal) # type: ignore

        # LEFT SIDE: the roast list
        list_widget_container = self._build_roast_list_ui()

        # RIGHT SIDE: the detail head, then Plot, Info & Tabs
        plot_info_container = QWidget()
        plot_info_layout = QVBoxLayout()
        plot_info_layout.addWidget(self._roast_detail_head)

        # Profile pages share the selected roast; analysis only runs while visible.
        self.viewer_pages = QStackedWidget()

        # --- Curve page ---
        self.curve_tab = QWidget()
        self.curve_layout = QVBoxLayout(self.curve_tab)
        self.curve_layout.setContentsMargins(0, 0, 0, 0)

        self._hover_tooltip = HoverTooltip()

        # ── Bouton zoom : SVG inline, indépendant de la plateforme ──────────
        self.zoom_button = ZoomToggleButton()  # posé sur la ligne de la carte
        self.zoom_button.toggled.connect(self.toggle_canvas_zoom)

        # How several roasts are compared: overlay, consistency or aligned (the View switch).
        self._multi_view_mode = 'overlay'

        # One roast or several, the curve card draws with TilauScope's own
        # engine — the same drawing as the window the roast was driven on.
        # Imported here rather than at module level: pulling the curve engine
        # into this module's import graph creates its loggers before Artisan
        # reconfigures logging, which silences guards that must be heard.
        from tilauscope.graph.curve import RoastCurveWidget
        self.roast_curve = RoastCurveWidget(self.aw)
        self.roast_curve.hide_full_screen_button()     # the card has its own
        self.roast_curve.setMinimumSize(400, 300)
        self.roast_curve.setSizePolicy(QSizePolicy.Policy.Expanding,
                                         QSizePolicy.Policy.Expanding)
        self.canvas_stack = QStackedWidget()
        self.canvas_stack.addWidget(self.roast_curve)

        # ── Conteneur stable : canvas + overlays ──────────────────────────────
        self.canvas_container = CanvasContainer(self.canvas_stack)

        self.curve_image_action.triggered.connect(lambda _checked=False: self.take_snapshot())

        # The pill above the curve, shown while a milestone correction is staged.
        self.roast_curve.corrections_save_requested.connect(self._save_timeindex_to_alog)
        self.roast_curve.corrections_undo_requested.connect(self._undo_pending_markers)

        self.roast_plot_label = CurveMessageLabel(
            QApplication.translate("tilauscope_beancave", "Select a roast to display the graphs.")
        )
        self.curve_layout.addWidget(self.roast_plot_label)
        self.curve_layout.addWidget(self.canvas_container, 1)  # conteneur = unité de transfert
        self.viewer_pages.addWidget(self.curve_tab)

        # --- Stats Tab ---
        self.stats_tab = QWidget()
        self.stats_layout = QVBoxLayout(self.stats_tab)

        self.roast_info_text = QLabel(QApplication.translate("tilauscope_beancave","Statistics and detailed information (Delta BT, RoR, etc.) will appear here."))
        self.roast_info_text.setWordWrap(True)
        self.roast_info_text.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        self.roast_info_text.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.roast_info_text.setTextFormat(Qt.TextFormat.RichText)  # support HTML tableau multi

        self.stats_scroll = QScrollArea()
        self.stats_scroll.setWidgetResizable(True)
        self.stats_scroll.setWidget(self.roast_info_text)
        self.stats_scroll.setStyleSheet(f"QScrollArea {{ border: none; background: {THEME['BG']}; }}")

        # ── Vue multi : mini-résumé + dot plot (remplace le tableau chargé) ───
        self.stats_multi_widget = QWidget()
        _sm_layout = QVBoxLayout(self.stats_multi_widget)
        _sm_layout.setContentsMargins(0, 0, 0, 0)
        self.stats_summary = QLabel("")
        self.stats_summary.setWordWrap(True)
        self.stats_summary.setTextFormat(Qt.TextFormat.RichText)
        self.stats_summary.setAlignment(Qt.AlignmentFlag.AlignTop | Qt.AlignmentFlag.AlignLeft)
        self.stats_dot_fig = Figure(figsize=(6, 4), dpi=100, layout="constrained")
        self.stats_dot_canvas = FigureCanvas(self.stats_dot_fig)
        self.stats_dot_canvas.setStyleSheet(f"background-color: {_PLOT_PALETTE['background']};")
        _sm_layout.addWidget(self.stats_summary)
        _sm_layout.addWidget(self.stats_dot_canvas, 1)
        self.stats_multi_widget.setVisible(False)

        from tilauscope.cave.stats_view import RoastStatsSummary
        self.roast_stats_summary = RoastStatsSummary()
        self.roast_stats_summary.figures_requested.connect(lambda: self._show_all_figures(True))
        self.roast_stats_summary.setVisible(False)
        self.stats_back = QPushButton(QApplication.translate("tilauscope_beancave", "‹ Summary"))
        self.stats_back.setFlat(True)
        self.stats_back.setStyleSheet(f"color: {THEME['ACCENT']}; font-weight: 600; text-align: left; border: none;")
        self.stats_back.clicked.connect(lambda: self._show_all_figures(False))
        self.stats_back.setVisible(False)
        self.stats_layout.addWidget(self.roast_stats_summary, 1)
        self.stats_layout.addWidget(self.stats_back, 0, Qt.AlignmentFlag.AlignLeft)
        self.stats_layout.addWidget(self.stats_scroll, 1)
        self.stats_layout.addWidget(self.stats_multi_widget, 1)
        self.viewer_pages.addWidget(self.stats_tab)

        from tilauscope.cave.plan_view import RoastPlanView
        self.roast_plan_view = RoastPlanView()
        self.viewer_pages.addWidget(self.roast_plan_view)

        from tilauscope.cave.journal_view import RoastJournalView
        self.roast_journal_view = RoastJournalView()
        self.roast_journal_view.taste_requested.connect(self._open_tasting)
        self.viewer_pages.addWidget(self.roast_journal_view)

        from tilauscope.cave.analysis_view import RoastAnalysisView
        # The reference roast is read off the GUI thread; its RoR is computed on it, like the curve's.
        self.roast_analysis_view = RoastAnalysisView(
            parse=lambda fname: self.get_alog_data(Path(self.alog_directory) / fname),
            ror_of=lambda data: self.evaldeltas(data, "temp2"))
        self.roast_analysis_view.curve_requested.connect(self._show_curve_page)
        self.viewer_pages.addWidget(self.roast_analysis_view)

        # ── The curve card: Curve or Statistics, and the curve's own choices under it ──
        self.detail_page_switch = SegmentedControl(
            [QApplication.translate("tilauscope_beancave", "Curve"),
             QApplication.translate("Tab", "Statistics"),
             QApplication.translate("tilauscope_common", "Plan"),
             QApplication.translate("tilauscope_beancave", "Journal"),
             QApplication.translate("tilauscope_beancave", "Analysis")], compact=True)
        self.detail_page_switch.set_current(0)
        self.detail_page_switch.changed.connect(self._on_detail_page_changed)
        curve_card = QFrame()
        curve_card.setObjectName('roastCurveCard')
        # The card takes the figure's ground, so the plot shows no seam.
        curve_card.setStyleSheet(
            f"QFrame#roastCurveCard {{ background-color: {_PLOT_PALETTE['background']};"
            f" border: 1px solid {THEME['BORDER']}; border-radius: 8px; }}")
        card_layout = QVBoxLayout(curve_card)
        card_layout.setContentsMargins(8, 8, 8, 8)
        card_layout.setSpacing(6)
        # The card's own row: the two pages on the left, full screen on the right,
        # clear of the plot — over the canvas the button covered the temperature axis.
        self.curve_header_row = QHBoxLayout()
        self.curve_header_row.setContentsMargins(0, 0, 0, 0)
        self.curve_header_row.addWidget(self.detail_page_switch)
        self.curve_header_row.addStretch(1)
        self.curve_header_row.addWidget(self.zoom_button)
        card_layout.addLayout(self.curve_header_row)
        card_layout.addWidget(self.viewer_pages, 1)

        settings = QSettings()
        self._curve_view = settings.value(self._CURVE_VIEW_KEY, 'both', str)
        if self._curve_view not in self._CURVE_VIEWS:
            self._curve_view = 'both'
        self._curve_range = settings.value(self._CURVE_RANGE_KEY, 'auto', str)
        if self._curve_range not in self._CURVE_RANGES:
            self._curve_range = 'auto'
        self._curve_custom_range = self._parse_custom_range(settings.value(self._CURVE_CUSTOM_KEY, "", str))
        self._curve_show_settings = settings.value(self._CURVE_SETTINGS_KEY, True, bool)

        self.curve_view_switch = SegmentedControl(
            [QApplication.translate("tilauscope_beancave", "Temperatures"),
             QApplication.translate("tilauscope_common", "Rate of rise"),
             QApplication.translate("tilauscope_beancave", "Both")], compact=True)
        self.curve_view_switch.set_current(self._CURVE_VIEWS.index(self._curve_view))
        self.curve_view_switch.changed.connect(self._on_curve_view_changed)

        consistency_help = QT_TRANSLATE_NOOP("tilauscope_beancave",
            "<b>Consistency view</b><br>"
            "The reference roast as a solid line, with a shaded "
            "<b>min–max band</b> of all the selected roasts (bean temp &amp; RoR).<br>"
            "A <span style='color:#A6E3A1'>tight band</span> means your roasts are "
            "repeatable; a <span style='color:#F38BA8'>wide band</span> shows where "
            "they drift apart.")
        aligned_help = QT_TRANSLATE_NOOP("tilauscope_beancave",
            "<b>Aligned view (time-warp)</b><br>"
            "Stretches each roast in time so its milestones (CHARGE, TP, DRY END, "
            "FC start, DROP) line up with the reference.<br>"
            "Lets you compare the <b>shape of the bean-temperature rise within each "
            "phase</b>, regardless of how long that phase actually lasted.<br>"
            "<i>BT only — RoR is hidden because warping time distorts its scale.</i>")
        self.compare_view_switch = SegmentedControl(
            [QApplication.translate("tilauscope_beancave", "Overlay"),
             QApplication.translate("tilauscope_beancave", "Consistency"),
             QApplication.translate("tilauscope_beancave", "Aligned")], compact=True)
        self.compare_view_switch.set_current(0)
        self.compare_view_switch.set_tooltip(1, QApplication.translate("tilauscope_beancave", consistency_help))
        self.compare_view_switch.set_tooltip(2, QApplication.translate("tilauscope_beancave", aligned_help))
        self.compare_view_switch.changed.connect(self._on_compare_view_changed)
        self.compare_view_switch.hide()

        self.curve_range_switch = SegmentedControl(
            [QApplication.translate("CheckBox", "Auto"),
             QApplication.translate("tilauscope_beancave", "0–12 min"),
             QApplication.translate("tilauscope_beancave", "Custom…")], compact=True)
        self.curve_range_switch.set_current(self._CURVE_RANGES.index(self._curve_range))
        self.curve_range_switch.activated.connect(self._on_curve_range_activated)

        self.burner_air_button = QPushButton()
        self.burner_air_button.setObjectName('burnerAirPill')
        self.burner_air_button.setCheckable(True)
        self.burner_air_button.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.burner_air_button.setToolTip(QApplication.translate(
            "tilauscope_beancave", "Show the burner, air and drum settings under the curve."))
        self.burner_air_button.setStyleSheet(f"""
            QPushButton#burnerAirPill {{
                background: transparent; color: {THEME['SUBTEXT']};
                border: 1px solid {THEME['BORDER']}; border-radius: 13px; padding: 4px 12px;
            }}
            QPushButton#burnerAirPill:hover {{ color: {THEME['TEXT']}; }}
            QPushButton#burnerAirPill:checked {{
                background-color: {tint('ACCENT', 40)}; color: {THEME['ACCENT']};
                border-color: {tint('ACCENT', 110)};
            }}
        """)
        self.burner_air_button.setChecked(self._curve_show_settings)
        self._sync_burner_air_text()
        self.burner_air_button.toggled.connect(self._on_burner_air_toggled)
        self.roast_curve.lanes_requested.connect(lambda: self.burner_air_button.setChecked(True))

        view_caption = QLabel(QApplication.translate("Menu", "View"))
        view_caption.setProperty('variant', 'caption')
        view_switches = QHBoxLayout()
        view_switches.setSpacing(0)
        view_switches.addWidget(self.curve_view_switch)
        view_switches.addWidget(self.compare_view_switch)
        view_group = QVBoxLayout()
        view_group.setSpacing(3)
        view_group.addWidget(view_caption)
        view_group.addLayout(view_switches)
        self.curve_range_caption = QLabel(QApplication.translate("tilauscope_beancave", "Time range"))
        self.curve_range_caption.setProperty('variant', 'caption')
        range_group = QVBoxLayout()
        range_group.setSpacing(3)
        range_group.addWidget(self.curve_range_caption)
        range_group.addWidget(self.curve_range_switch)

        self.curve_bar = QWidget()
        bar = QHBoxLayout(self.curve_bar)
        bar.setContentsMargins(2, 2, 2, 0)
        bar.setSpacing(18)
        bar.addLayout(view_group)
        bar.addLayout(range_group)
        bar.addStretch(1)
        bar.addWidget(self.burner_air_button, 0, Qt.AlignmentFlag.AlignBottom)

        plot_info_layout.addWidget(curve_card, 1)
        plot_info_layout.addWidget(self.curve_bar)
        plot_info_container.setLayout(plot_info_layout)

        splitter.addWidget(list_widget_container)
        # The saved blends take the same two places when Blends is chosen above the list.
        self.roast_detail_stack = QStackedWidget()
        self.roast_detail_stack.addWidget(plot_info_container)
        self.roast_detail_stack.addWidget(self._build_blend_detail())
        splitter.addWidget(self.roast_detail_stack)
        splitter.setSizes([340, 860]) # Initial split

        self.roast_viewer_layout.addWidget(splitter, 1)

        self.roast_viewer_tab.setLayout(self.roast_viewer_layout)

        QTimer.singleShot(0, self.list_alog_files)

    #: The order the roast list was left in.
    _ROAST_SORT_KEY: str = 'Beancave/RoastListSort'
    #: What the curve shows, kept from one session to the next.
    _CURVE_VIEW_KEY: str = 'Beancave/RoastCurveView'
    _CURVE_RANGE_KEY: str = 'Beancave/RoastCurveRange'
    _CURVE_CUSTOM_KEY: str = 'Beancave/RoastCurveCustomRange'
    _CURVE_SETTINGS_KEY: str = 'Beancave/RoastCurveSettings'
    _CURVE_VIEWS: tuple[str, ...] = ('temps', 'ror', 'both')
    _CURVE_RANGES: tuple[str, ...] = ('auto', 'fixed', 'custom')

    def _build_roast_list_ui(self) -> QWidget:
        """The left side of the Roasts tab: search, coffee, order, the list and its count."""
        # The selection is kept here, not read off the view: see selected_roast_fnames.
        self._selected_fnames: list[str] = []
        self._selection_silence = 0
        self._list_scanning = False
        self._roast_folder_missing = False
        self._roast_empty_action = ""

        container = QWidget()
        layout = QVBoxLayout(container)
        layout.setContentsMargins(0, 0, 6, 0)
        layout.setSpacing(8)

        head = QHBoxLayout()
        self.roast_side_switch = SegmentedControl(
            [QApplication.translate("tilauscope_beancave", "Roasts"),
             QApplication.translate("tilauscope_beancave", "Blends")], compact=True)
        self.roast_side_switch.set_current(0)
        self.roast_side_switch.changed.connect(self._show_roast_side)
        self.roast_total_label = QLabel("")
        self.roast_total_label.setProperty('variant', 'caption')
        head.addWidget(self.roast_side_switch)
        head.addStretch(1)
        head.addWidget(self.roast_total_label)
        layout.addLayout(head)
        self.roast_side_stack = QStackedWidget()
        layout.addWidget(self.roast_side_stack, 1)
        roasts_side = QWidget()
        layout = QVBoxLayout(roasts_side)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(8)
        self.roast_side_stack.addWidget(roasts_side)
        self.roast_side_stack.addWidget(self._build_blend_list())

        self.roast_search = RoastSearchField()
        self.roast_search.setPlaceholderText(
            QApplication.translate("tilauscope_beancave", "Search coffee, process, batch #"))
        self.roast_search.setClearButtonEnabled(True)
        self.roast_search.addAction(make_icon(SVG_SEARCH, THEME['SUBTEXT'], QSize(14, 14)),
                                    QLineEdit.ActionPosition.LeadingPosition)
        self._search_debounce = QTimer(self)
        self._search_debounce.setSingleShot(True)
        self._search_debounce.setInterval(120)
        self._search_debounce.timeout.connect(self._on_roast_search_settled)
        self.roast_search.textChanged.connect(self._on_roast_search_edited)
        self.roast_search.move_to_list.connect(self._focus_roast_list)
        layout.addWidget(self.roast_search)

        filters = QHBoxLayout()
        filters.setSpacing(6)
        self.roast_coffee_combo = QComboBox()
        self.roast_coffee_combo.setView(styled_popup_view(min_width=260))
        style_combo_popup(self.roast_coffee_combo)
        self.roast_coffee_combo.addItem(QApplication.translate("tilauscope_beancave", "All coffees"), "")
        self.roast_sort_combo = QComboBox()
        self.roast_sort_combo.setView(styled_popup_view())
        style_combo_popup(self.roast_sort_combo)
        self.roast_sort_combo.addItem(QApplication.translate("tilauscope_beancave", "Most recent"), SORT_RECENT)
        self.roast_sort_combo.addItem(QApplication.translate("tilauscope_beancave", "Oldest first"), SORT_OLDEST)
        self.roast_sort_combo.addItem(QApplication.translate("tilauscope_beancave", "Coffee A–Z"), SORT_COFFEE)
        saved_sort = QSettings().value(self._ROAST_SORT_KEY, SORT_RECENT, str)
        self.roast_sort_combo.setCurrentIndex(max(self.roast_sort_combo.findData(saved_sort), 0))
        for combo in (self.roast_coffee_combo, self.roast_sort_combo):
            combo.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
            combo.setMinimumContentsLength(8)
        filters.addWidget(self.roast_coffee_combo, 3)
        filters.addWidget(self._build_coffee_chip(), 5)
        filters.addWidget(self.roast_sort_combo, 2)
        layout.addLayout(filters)

        self._roast_model = RoastListModel(self)
        self._roast_model.modelReset.connect(self._sync_planning_enabled)
        self._roast_proxy = RoastFilterProxy(self)
        self._roast_proxy.setSourceModel(self._roast_model)
        self._roast_proxy.set_sort(self.roast_sort_combo.currentData() or SORT_RECENT)
        locale_str = getattr(getattr(self.aw, 'qmc', None), 'locale_str', None)
        if isinstance(locale_str, str) and locale_str:
            self._roast_proxy.set_locale(QLocale(locale_str))
        self.roast_list_view = RoastListView()
        self.roast_list_view.setModel(self._roast_proxy)
        self.roast_list_view.setItemDelegate(RoastRowDelegate(self._roast_proxy, self.roast_list_view))
        # A Shift- or Ctrl-click changes the selection several times in a row.
        # The single-shot timer restarts on each change, so the curve loads once,
        # 80 ms after the last one.
        self._selection_debounce = QTimer(self)
        self._selection_debounce.setSingleShot(True)
        self._selection_debounce.setInterval(80)
        self._selection_debounce.timeout.connect(self.load_roast_data_and_plot)
        self.roast_list_view.selectionModel().selectionChanged.connect(self._on_selection_changed)
        self.roast_coffee_combo.currentIndexChanged.connect(self._on_roast_coffee_changed)
        self.roast_sort_combo.currentIndexChanged.connect(self._on_roast_sort_changed)

        empty = QFrame()
        empty.setProperty('variant', 'card')
        empty_layout = QVBoxLayout(empty)
        empty_layout.addStretch(1)
        self.roast_empty_title = QLabel("")
        self.roast_empty_title.setProperty('variant', 'title')
        self.roast_empty_text = QLabel("")
        self.roast_empty_text.setProperty('variant', 'secondary')
        self.roast_empty_text.setWordWrap(True)
        for label in (self.roast_empty_title, self.roast_empty_text):
            label.setAlignment(Qt.AlignmentFlag.AlignCenter)
            empty_layout.addWidget(label)
        self.roast_empty_button = QPushButton("")
        self.roast_empty_button.setProperty('variant', 'outline')
        self.roast_empty_button.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.roast_empty_button.clicked.connect(self._on_roast_empty_action)
        empty_layout.addWidget(self.roast_empty_button, 0, Qt.AlignmentFlag.AlignHCenter)
        empty_layout.addStretch(1)

        self.roast_list_stack = QStackedWidget()
        self.roast_list_stack.addWidget(self.roast_list_view)
        self.roast_list_stack.addWidget(empty)
        layout.addWidget(self.roast_list_stack, 1)

        self._multi_progress = TilauProgressRow()
        self._multi_progress.hide()
        layout.addWidget(self._multi_progress)

        footer = QHBoxLayout()
        self.roast_count_label = QLabel("")
        self.roast_count_label.setProperty('variant', 'caption')
        self.roast_clear_filters_button = QPushButton(
            QApplication.translate("tilauscope_beancave", "Clear filters"))
        self.roast_clear_filters_button.setProperty('variant', 'ghost')
        self.roast_clear_filters_button.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        self.roast_clear_filters_button.clicked.connect(self._clear_roast_filters)
        self.roast_clear_filters_button.hide()
        footer.addWidget(self.roast_count_label)
        footer.addStretch(1)
        footer.addWidget(self.roast_clear_filters_button)
        layout.addLayout(footer)

        find = QShortcut(QKeySequence(QKeySequence.StandardKey.Find), self.roast_viewer_tab)
        find.setContext(Qt.ShortcutContext.WidgetWithChildrenShortcut)
        find.activated.connect(self._focus_roast_search)
        return container

    @pyqtSlot()
    @pyqtSlot(bool)
    def toggle_canvas_zoom(self, checked: bool = False) -> None:
        self.is_zoomed = checked
        if checked:
            # Transfert du conteneur entier (canvas + bouton) dans le dialog
            self.zoom_dialog = QDialog(self)
            # Le fond du dialogue borde le canvas : sans règle il tombe sur le
            # blanc système. Même teinte que la figure → aucune couture visible.
            self.zoom_dialog.setStyleSheet(
                f"QDialog {{ background-color: {_PLOT_PALETTE['background']}; }}")
            self.zoom_dialog.setWindowTitle(
                QApplication.translate(
                    "tilauscope_beancave",
                    "Curve Full Screen - Press ESC to exit"
                )
            )
            zoom_layout = QVBoxLayout(self.zoom_dialog)
            zoom_layout.setContentsMargins(0, 0, 0, 0)
            # The button follows the curve into the dialog: it is the way back out.
            zoom_head = QHBoxLayout()
            zoom_head.setContentsMargins(8, 8, 8, 0)
            zoom_head.addStretch(1)
            zoom_head.addWidget(self.zoom_button)
            zoom_layout.addLayout(zoom_head)
            zoom_layout.addWidget(self.canvas_container)   # conteneur, pas le canvas nu
            self.zoom_dialog.showMaximized()
            self.zoom_dialog.finished.connect(self.restore_canvas_position)
        else:
            if hasattr(self, "zoom_dialog") and self.zoom_dialog:
                dlg = self.zoom_dialog
                self.zoom_dialog = None
                # Déconnecter avant close() pour éviter le double-appel via finished
                try:
                    dlg.finished.disconnect(self.restore_canvas_position)
                except (TypeError, RuntimeError):
                    pass
                dlg.close()
                self.restore_canvas_position()
                # The canvas is back in the main layout, so the dialog owns
                # nothing now. Without this it stayed parented to the Bean Cave
                # and one dead dialog piled up per full-screen cycle.
                dlg.deleteLater()
        # The curve engine repaints itself where it now lives; nothing to
        # reconnect, and no figure to redraw.

    def restore_canvas_position(self) -> None:
        """Restitue le canvas_container dans son layout d'origine."""
        self.curve_layout.insertWidget(1, self.canvas_container)
        self.curve_header_row.addWidget(self.zoom_button)  # revient sur la ligne de la carte
        # Resynchroniser l'icône si le dialog a été fermé par ESC / bouton OS
        if self.zoom_button.isChecked():
            self.zoom_button.setChecked(False)  # déclenche _sync_icon via toggled
        self.is_zoomed = False

    def show_roast_ready_view(self):
        # Utilise la liste des fichiers .alog déjà chargés par list_alog_files()
        if not self.roast_count() > 0:
            self._show_message(self, QApplication.translate("Error Message","Error"), QApplication.translate("tilauscope_beancave","No file found."), QMessageBox.Icon.Warning)
            return
        self._pending_brew_filepath = None
        self._pending_observe_filepath = None
        # each coffee's destination, read here on the GUI thread: plain values for the scan
        destinations = {u: getattr(b, 'destination', '') or '' for u, b in (getattr(self, 'uuidmap', None) or {}).items()}
        dlg = RoastReadyDialog(str(self.alog_directory), self._metadata_cache.records, None, aw=self.aw,
                               coffee_destinations=destinations)
        dlg.brew_requested.connect(self._on_timeline_brew_requested)
        dlg.observe_requested.connect(self._on_timeline_observe_requested)
        dlg.exec()
        # The timeline closes itself right after asking to brew; open the advisor
        # once exec() returns so we never stack a modal over the (stays-on-top) timeline.
        fp, self._pending_brew_filepath = self._pending_brew_filepath, None
        if fp:
            self.open_brew_advisor_for(fp)
        # Same deferral for the "observe this roast" hand-off (card title clicked).
        ofp, self._pending_observe_filepath = self._pending_observe_filepath, None
        if ofp:
            self.observe_roast_in_tilauscope(ofp)

    @pyqtSlot(str)
    def _on_timeline_brew_requested(self, filepath: str) -> None:
        self._pending_brew_filepath = filepath

    @pyqtSlot(str)
    def _on_timeline_observe_requested(self, filepath: str) -> None:
        self._pending_observe_filepath = filepath

    def observe_roast_in_tilauscope(self, filepath: str) -> None:
        """Timeline hand-off: load the roast in the main TilauScope window and
        mirror it in the Roast Viewer tab, so the profile is on screen in both
        places at once."""
        fp = Path(filepath)
        if not filepath or not fp.exists():
            self._show_message(self, QApplication.translate("Error Message", "Error"),
                               QApplication.translate("tilauscope_beancave", "Could not open this roast file."),
                               QMessageBox.Icon.Warning)
            return
        try:
            # Alone, curFile is only the roast last handed to Artisan: hand it again.
            cur_file = None if getattr(self.aw, 'tilau_standalone', False) else getattr(self.aw, 'curFile', None)
            already_open = bool(cur_file) and Path(cur_file).resolve() == fp.resolve()
            if not already_open:
                self.aw.loadFile(str(fp))
        except Exception as e:
            _logd.error(f"observe_roast_in_tilauscope: failed to load {fp}: {e}")
            self._show_message(self, QApplication.translate("tilauscope_beancave", "Loading error"),
                               QApplication.translate("tilauscope_beancave", "An error occurred while loading file") + f": {e}",
                               QMessageBox.Icon.Critical)
            return
        # Mirror the selection in the Roast Viewer tab and bring it to the front.
        try:
            self._show_roast_side(0)
            if self.select_roast(fp.name):
                self.load_roast_data_and_plot()
            tabs = getattr(self, 'tab_widget', None)
            viewer_tab = getattr(self, 'roast_viewer_tab', None)
            if tabs is not None and viewer_tab is not None:
                tabs.setCurrentWidget(viewer_tab)
        except Exception as e:
            _logd.warning(f"observe_roast_in_tilauscope: could not mirror {fp.name} in the viewer: {e}")

    def open_brew_advisor_for(self, filepath: str) -> None:
        """Timeline hand-off: pre-select the roast in the left list and open the
        Brew Advisor for it. Routes through the normal load pipeline so the profile
        is fully enriched (weight loss, phases) before advising."""
        fp = Path(filepath)
        if not filepath or not fp.exists():
            self._show_message(self, QApplication.translate("Error Message", "Error"),
                               QApplication.translate("tilauscope_beancave", "Could not open this roast file."),
                               QMessageBox.Icon.Warning)
            return
        # Already the loaded roast → advise straight away (full fidelity).
        if self.current_roast_fname() == fp.name and getattr(self, 'lastprofiledata', None):
            self.show_barista_expert_view(self.lastprofiledata)
            return
        if self.select_roast(fp.name):
            # _alog_worker_finished_on_plot_ok opens the advisor once loaded.
            self._pending_brew_after_load = fp.name
            self.load_roast_data_and_plot()
            return
        # Not in the list (rare) → load directly; advice is still valid, minus the
        # computed-only notes (weight loss / development phases).
        data = self.get_alog_data(fp)
        if data:
            self.show_barista_expert_view(data)
        else:
            self._show_message(self, QApplication.translate("Error Message", "Error"),
                               QApplication.translate("tilauscope_beancave", "Could not open this roast file."),
                               QMessageBox.Icon.Warning)

    @staticmethod
    def formater_nom_fichier_cafe(nom_fichier_brut):
        nom_intermediaire = nom_fichier_brut
#        for long_name, short_name in self.replacement_map.items():
#           nom_intermediaire = nom_intermediaire.replace(long_name, short_name)

        for variation, standard_name in standardization_map.items():
            nom_intermediaire = re.sub(re.escape(variation), standard_name, nom_intermediaire, flags=re.IGNORECASE)

        nom_nettoye = re.sub(r'[\s\-_\/]+', ' ', nom_intermediaire).strip()
        nom_nettoye = nom_nettoye.replace(' - ', ' ')
        nom_nettoye = nom_nettoye.replace('- ', ' ')
        nom_nettoye = nom_nettoye.replace(' -', ' ')

        # 3. Supprimer tout ce qui est entre parenthèses
        nom_nettoye = re.sub(r'\s*\(.*?\)', '', nom_nettoye).strip()
        date_heure_pattern = r"([\-|_|\s](\d{2}[-|\s]?\d{2}[-|\s]?\d{2})[_ -]?(\d{4})?)\.?$"
        match = re.search(date_heure_pattern, nom_nettoye)

        if match:
            suffixe_brut = match.group(1).strip()
            nom_base = nom_nettoye.replace(suffixe_brut, '').strip()
            nom_propre = re.sub(r'[.\-\s_]+$', '', nom_base).strip()

            chiffres_suffixe = re.findall(r'\d+', suffixe_brut)

            if len(chiffres_suffixe) >= 3:
                date_str = "".join(chiffres_suffixe[:3])
                heure_str = chiffres_suffixe[3] if len(chiffres_suffixe) >= 4 and len(chiffres_suffixe[3]) == 4 else "0000"

                date_format = "%y%m%d%H%M"

                try:
                    dt_objet = datetime.strptime(f"{date_str}{heure_str}", date_format)
                    date_formatee = dt_objet.strftime("%Y/%m/%d at %H:%M")

                    return f"{nom_propre} ({date_formatee})"

                except ValueError:
                    return nom_propre
            else:
                return nom_propre

        else:
            # Si aucun pattern de date/heure n'est trouvé
            return re.sub(r'[.\-\s_]+$', '', nom_nettoye).strip()

    def get_alog_data(self, file_path: str | Path) -> ProfileData | None:
        """Lit, décode et parse un fichier .alog avec mise en cache par date de modification."""
        path = Path(file_path)
        if not path.exists():
            return None

        try:
            current_mtime = path.stat().st_mtime

            # Si le fichier est déjà en cache et n'a pas été modifié.
            # Une seule opération : tester puis indexer laissait une éviction du
            # thread de chargement se glisser entre les deux, et le KeyError
            # ressortait en « lecture impossible », courbe vide.
            cached = self._alog_cache.get(str(path))
            if cached is not None:
                cached_mtime, cached_data = cached
                if current_mtime == cached_mtime:
                    return cached_data

            # Lecture et parsing — format natif Artisan : repr(dict) écrit en UTF-8
            # (cf. artisanlib.util.serialize/deserialize). NE PAS décoder en
            # unicode_escape : les octets UTF-8 des accents seraient mal interprétés
            # (mojibake « café » → « cafÃ© »). literal_eval gère les échappements.
            decoded_content = path.read_text(encoding='utf-8')
            data = cast('ProfileData', ast.literal_eval(decoded_content))

            # Mise en cache — LRU cap 5 : supprimer l'entrée la plus ancienne si nécessaire.
            # Sous verrou : ce cache est écrit par le thread de chargement ET par
            # le thread GUI, et l'éviction (itérer puis supprimer) n'est pas
            # atomique — une lecture concurrente y perdait son résultat sur un
            # « dictionary changed size during iteration ».
            with self._alog_cache_lock:
                if str(path) not in self._alog_cache and len(self._alog_cache) >= ALOG_CACHE_MAX:
                    oldest_key = next(iter(self._alog_cache))
                    del self._alog_cache[oldest_key]
                self._alog_cache[str(path)] = (current_mtime, data)
            return data

        except Exception as e:
            _log.error(f"could not read/parse {path.name}: {e}", exc_info=True)
            return None

    def peek_alog_cache(self, file_path: str | Path) -> ProfileData | None:
        """The parsed profile only if it is ALREADY cached and still current.

        ``get_alog_data`` parses on a miss, so using it as the "is it cached?"
        test made the comparison view read and parse every selected roast on the
        GUI thread — and left the worker branch behind it unreachable, since a
        None answer there means the parsing failed, not that the file was absent
        from the cache.
        """
        path = Path(file_path)
        try:
            entry = self._alog_cache.get(str(path))
            if entry is None:
                return None
            cached_mtime, cached_data = entry
            return cached_data if path.stat().st_mtime == cached_mtime else None
        except OSError:
            return None

    def _stop_list_scan(self) -> None:
        """Stop a folder scan already in flight, and forget it.

        ``list_alog_files`` is reached twice on the way in — once deferred from
        the viewer build, once when the metadata index finishes — and the second
        call used to overwrite the handle to the first. The first kept running,
        still wired to the list it was about to repaint, and invisible to
        teardown because nothing pointed at it any more.

        Every Qt access here can raise on an object ``deleteLater`` already
        collected, so the whole body is guarded: an exception escaping this far
        reaches the application's exception hook, which is not a place a routine
        refresh should ever end up.
        """
        thread = getattr(self, '_list_thread', None)
        worker = getattr(self, '_list_worker', None)
        self._list_thread = None
        self._list_worker = None
        if thread is None:
            return
        try:
            # Both handlers must go before the wait: `finished` would repaint the
            # list from a scan being abandoned, and `_on_list_thread_done` arrives
            # late enough to null the handles of the scan replacing this one.
            for owner, signal_name, slot in (
                    (worker, 'finished', self._on_alog_list_ready),
                    (thread, 'finished', self._on_list_thread_done)):
                if owner is None:
                    continue
                try:
                    getattr(owner, signal_name).disconnect(slot)
                except (TypeError, RuntimeError):
                    pass
            if thread.isRunning():
                thread.requestInterruption()   # the worker checks it as it walks
                thread.quit()
                if not thread.wait(2000):
                    # No terminate(): it kills the thread at an arbitrary
                    # instruction and can leave a Qt-internal mutex locked for
                    # good — the next Bean Cave then freezes while it builds a
                    # widget, with no crash and no log. The worker checks
                    # isInterruptionRequested as it walks, so waiting once more
                    # is the safe move.
                    _log.warning('alog list scan did not stop cooperatively — waiting once more')
                    if not thread.wait(2000):
                        _log.error('alog list scan is still running and was left to finish on its own')
        except RuntimeError:
            pass  # Qt object already collected by deleteLater

    @pyqtSlot()
    def list_alog_files(self) -> None:
        # Path("") is PosixPath("."), which is truthy and exists — so an unset
        # setting used to sail past this guard and scan the working directory
        # instead, which startup has already moved to the user data folder.
        raw_dir = str(self.alog_directory or "").strip()
        if not raw_dir or raw_dir == '.':
            _log.warning("no roast folder configured — the roast list stays empty")
            self._show_missing_roast_folder()
            return
        directory = Path(raw_dir)
        if not directory.exists() or not directory.is_dir():
            self.roast_plot_label.setText(
                QApplication.translate("tilauscope_beancave",
                    "The specified ALog directory does not exist or is not a directory."))
            self._show_missing_roast_folder()
            return
        self._roast_folder_missing = False

        # Capture the current selection + scroll BEFORE clearing so a
        # background refresh can restore the user's position (clear() wipes both,
        # so reading currentItem() after the rebuild would always return None → row 0).
        # Guarded: keeps a good snapshot rather than overwriting it with an empty one
        # (the auto-refresh already snapshotted at trigger_cache_refresh time).
        self._snapshot_list_selection()

        # Clear immediately so the UI doesn't show stale data during the scan.
        # Silently: the selection is kept, and a pending reload armed against an
        # empty list would paint "select a roast" over a rebuild the operator
        # never asked for.
        with self._silently():
            self._roast_model.set_rows([])
        self._selection_debounce.stop()

        # One scan at a time: a second one would leave the first running.
        self._stop_list_scan()
        self._list_scanning = True
        self._update_list_chrome()

        # Offload glob + regex formatting to a background thread. The generation
        # names the scan its result belongs to.
        self._list_scan_gen = getattr(self, '_list_scan_gen', 0) + 1
        self._list_thread, self._list_worker = self._launch_worker(
            _AlogListWorker(directory, self._metadata_cache.records, self._bean_facts(), self._list_scan_gen),
            on_ok=self._on_alog_list_ready,
            on_err=lambda e: _log.error(f"roast folder scan failed: {e}"),
            on_done=self._on_list_thread_done,
        )

    @pyqtSlot()
    def _on_list_thread_done(self) -> None:
        self._list_thread = None
        self._list_worker = None
        # A scan that failed painted nothing: stop waiting for it.
        if self._list_scanning:
            self._list_scanning = False
            self._update_list_chrome()

    @pyqtSlot(int, list)
    def _on_alog_list_ready(self, generation: int, items: list) -> None:
        """Called on the main thread when the background file scan is done."""
        # Drop a result from a scan that has since been replaced. Disconnecting
        # the worker cannot do this on its own: by the time a scan is abandoned
        # its result may already be queued, and a queued emission is delivered
        # whatever happens to the connection afterwards. Never sender(): the
        # worker deletes itself as it emits, so by delivery sender() can name an
        # unrelated object (the rows were dropped) or a deleted one (a crash).
        if generation != getattr(self, '_list_scan_gen', 0):
            # Dropping a replaced scan is routine — two run on the way in, and
            # the first is meant to lose. Dropping one with an empty list and no
            # scan behind it is not: nothing will paint, and the operator is
            # left with a blank list the log never mentions. Say that one out loud.
            if (self.roast_count() == 0
                    and getattr(self, '_list_worker', None) is None):
                _log.warning(
                    "a roast scan finished after being replaced, with nothing "
                    "running behind it — the roast list is left empty")
            else:
                _logd.debug("dropping the result of a roast scan that was replaced")
            return

        # This handler owns the painted list, so it replaces every row. Adding to
        # what is there leaves two results appending to each other, and every
        # roast appears twice. Silently: a rebuild is not a selection.
        with self._silently():
            self._roast_model.set_rows(items)
            self._roast_model.set_references(self._reference_uuids())
        self._selection_debounce.stop()
        self._list_scanning = False
        self._refresh_coffee_filter()
        self._update_list_chrome()

        if not items:
            _log.warning(f"roast folder scan returned nothing: {self.alog_directory}")
            return
        _log.info(f"roast list painted: {len(items)} roasts")

        if self.roast_count() > 0:
            if not self.hasfinished:
                self.select_roast(self._roast_to_select_on_open())
                self.hasfinished = True
                self.load_roast_data_and_plot()
            else:
                # Background refresh — the selection outlives the rebuild. When none
                # of it survives (its files are gone, or a concurrent startup refresh
                # left none), fall back to the roast captured before the rescan, then
                # the profile loaded in Artisan, then the order of a fresh open —
                # never blindly to the top row, which would clobber the initial
                # curFile selection.
                listed = {fname for fname, _epoch in self.listed_roasts()}
                kept = [fname for fname in self._selected_fnames if fname in listed]
                if kept:
                    changed = kept != self._selected_fnames
                    self._selected_fnames = kept
                    self._highlight_selected()
                else:
                    cur_file = Path(self.aw.curFile).name if self.aw.curFile else ""
                    target = next((fname for fname in (getattr(self, "_pending_restore_fname", ""), cur_file)
                                   if fname and fname in listed), "") or self._roast_to_select_on_open()
                    changed = self.select_roast(target)
                # Reselecting in silence is deliberate — a background refresh must
                # not reload a curve that is already right. But silence also means
                # nothing repaints, so the one case that must not be left alone is
                # a curve showing something else, or nothing at all.
                shown = self._selected_fnames
                stale = (shown[0] != self._displayed_fname) if len(shown) == 1 else changed
                if shown and stale:
                    self.load_roast_data_and_plot()
                # Restore the scroll position so the list doesn't jump under the cursor.
                self.roast_list_view.verticalScrollBar().setValue(
                    getattr(self, "_pending_restore_scroll", 0))

    @pyqtSlot()
    def _on_selection_changed(self) -> None:
        """A selection the operator made: keep it, and reload once it settles.

        Selections the code makes itself — a rebuild, a search — pass through
        silently and reload nothing.
        """
        if self._selection_silence:
            return
        self._selected_fnames = self._view_selected_fnames()
        self.roast_analysis_view.clear_profile(QApplication.translate(
            "tilauscope_beancave", "Select one roast to analyze; its readings will load first."))
        self._remember_selected_roast()
        self._selection_debounce.start()  # restarts when already running

    def _roast_uuid_of(self, filename: str) -> str:
        """The roast's own identity, which a renamed file keeps and a name does not."""
        for meta in self._metadata_cache.records.values():
            if meta.filename == filename:
                return meta.roast_uuid or ""
        return ""

    def _remember_selected_roast(self) -> None:
        """Hold the highlighted roast in memory; `save_settings` writes it out.

        Kept as an attribute rather than written on every click: the operator
        moves through the list freely, and only where they stopped is worth
        carrying to the next session.
        """
        try:
            fname = self.current_roast_fname()
            if fname:
                self._last_roast_uuid = self._roast_uuid_of(fname)
        except (RuntimeError, AttributeError):
            pass

    def _newest_roast_fname(self) -> str:
        """The most recently roasted file in the list, or "".

        The list's first row says nothing about recency: the order is the
        operator's choice. Recency is read from the roast date each row carries —
        the scan works it out from the log, or failing that from the filename.
        """
        best, best_epoch = "", None
        for fname, epoch in self.listed_roasts():
            if best_epoch is None or epoch > best_epoch:
                best, best_epoch = fname, epoch
        return best

    def _roast_to_select_on_open(self) -> str:
        """Where the roast list should land when BeanCave opens.

        In order: the roast open in TilauScope, then the one left highlighted
        last time if it is still there, then the most recent roast.
        """
        listed = {fname for fname, _epoch in self.listed_roasts()}
        cur_file = Path(self.aw.curFile).name if self.aw.curFile else ""
        if cur_file in listed:
            return cur_file

        last_uuid = getattr(self, "_last_roast_uuid", "")
        if last_uuid:
            for meta in self._metadata_cache.records.values():
                if meta.roast_uuid and meta.roast_uuid == last_uuid:
                    if meta.filename in listed:
                        return meta.filename
                    break   # known roast, no longer in this folder

        return self._newest_roast_fname()

    # ── The roast list, read and driven by file name ─────────────────────────
    # Nothing outside these helpers touches the list: printing, plotting and the
    # lifecycle ask for file names. The selection is kept here rather than read
    # off the view, so a search that hides the roast on screen leaves it selected.

    @contextmanager
    def _silently(self):  # noqa: ANN202
        """Selection changes made inside are the code's own: nothing reloads."""
        self._selection_silence += 1
        try:
            yield
        finally:
            self._selection_silence -= 1

    def listed_roasts(self) -> list[tuple[str, int]]:
        """(file name, roast date) of every roast in the folder, whatever the search hides."""
        return [(row.fname, row.epoch) for row in self._roast_model.rows()]

    def shown_roasts(self) -> list[str]:
        """File names the list shows, top to bottom."""
        return [self._roast_proxy.row_at(row).fname for row in range(self._roast_proxy.rowCount())]

    def _sync_planning_enabled(self) -> None:
        """Planning shows every roast: it needs the folder to hold some, not a selection.
        The list only ever changes by a reset, so its modelReset is the one place to follow."""
        try:
            self.planning_action.setEnabled(self.roast_count() > 0)
        except Exception:  # pylint: disable=broad-except
            _logd.exception("planning state")

    def roast_count(self) -> int:
        """How many roasts the folder holds."""
        return self._roast_model.rowCount()

    def selected_roast_fnames(self) -> list[str]:
        """The roasts the operator selected, top to bottom — kept while a search hides them."""
        return list(self._selected_fnames)

    def current_roast_fname(self) -> str:
        """The roast under the keyboard cursor, else the first one selected, or ""."""
        index = self.roast_list_view.currentIndex()
        if index.isValid():
            return self._roast_proxy.row_at(index.row()).fname
        return self._selected_fnames[0] if self._selected_fnames else ""

    def select_roast(self, fname: str) -> bool:
        """Select this roast alone and remember it, without reloading the curve.

        Silent on purpose: the caller decides whether the curve follows. A roast
        the search hides is selected all the same, only not highlighted. False
        when the folder has no such roast.
        """
        if not fname or self._roast_model.row_of(fname) < 0:
            return False
        self._selected_fnames = [fname]
        self._highlight_selected()
        self._remember_selected_roast()
        return True

    def roast_label(self, fname: str) -> str:
        """The name shown above the curve for this roast, or "" when it is not listed."""
        row = self._roast_model.row_of(fname) if fname else -1
        return self._roast_model.rows()[row].label if row >= 0 else ""

    def previous_roast(self, fname: str) -> tuple[str, str] | None:
        """(file name, label) of the latest earlier roast of the same coffee, or None."""
        rows = self._roast_model.rows()
        row = self._roast_model.row_of(fname) if fname else -1
        if row < 0 or not rows[row].group or rows[row].epoch <= 0:
            return None
        current = rows[row]
        earlier = [r for r in rows if r.group == current.group and 0 < r.epoch < current.epoch]
        if not earlier:
            return None
        previous = max(earlier, key=lambda r: r.epoch)
        return previous.fname, ' · '.join(part for part in (previous.batch, previous.label) if part)

    def reference_roast(self, fname: str) -> tuple[str, str] | None:
        """(file name, label) of the reference roast of the same coffee, or None — never the roast itself."""
        rows = self._roast_model.rows()
        row = self._roast_model.row_of(fname) if fname else -1
        if row < 0 or not rows[row].group:
            return None
        current = rows[row]
        reference = next((r for r in rows if r.group == current.group and r.fname != fname
                          and self._roast_model.is_reference(r)), None)
        if reference is None:
            return None
        return reference.fname, ' · '.join(part for part in (reference.batch, reference.label) if part)

    def _view_selected_fnames(self) -> list[str]:
        rows = sorted(index.row() for index in self.roast_list_view.selectionModel().selectedRows())
        return [self._roast_proxy.row_at(row).fname for row in rows]

    def _highlight_selected(self) -> None:
        """Show the kept selection in the list, as far as the search lets it."""
        proxy, model = self._roast_proxy, self._roast_model
        selection = QItemSelection()
        first = QModelIndex()
        for fname in self._selected_fnames:
            source_row = model.row_of(fname)
            index = proxy.mapFromSource(model.index(source_row, 0)) if source_row >= 0 else QModelIndex()
            if index.isValid():
                selection.select(index, index)
                if not first.isValid():
                    first = index
        with self._silently():
            selection_model = self.roast_list_view.selectionModel()
            selection_model.select(selection, QItemSelectionModel.SelectionFlag.ClearAndSelect)
            if first.isValid():
                selection_model.setCurrentIndex(first, QItemSelectionModel.SelectionFlag.NoUpdate)
                self.roast_list_view.scrollTo(first)
            else:
                selection_model.clearCurrentIndex()

    def _bean_facts(self) -> dict[str, BeanFacts]:
        """What the scan needs from each bean record, copied for its thread."""
        facts: dict[str, BeanFacts] = {}
        for uuid_str, bean in (getattr(self, 'uuidmap', None) or {}).items():
            try:
                facts[uuid_str] = BeanFacts(str(bean.name or ""), str(bean.process or ""),
                                            int(bean.crop or 0), str(bean.farm or ""),
                                            str(bean.country or ""))
            except (AttributeError, TypeError, ValueError):
                continue
        return facts

    def _refresh_coffee_filter(self) -> None:
        """One entry per coffee in the folder, with its roast count; the choice survives a rescan."""
        combo = self.roast_coffee_combo
        chosen = combo.currentData() or ""
        labels: dict[str, str] = {}
        counts: dict[str, int] = {}
        for row in self._roast_model.rows():
            labels.setdefault(row.group, f"{row.title} · {row.crop}" if row.crop else row.title)
            counts[row.group] = counts.get(row.group, 0) + 1
        self._coffee_labels = labels
        combo.blockSignals(True)
        try:
            combo.clear()
            combo.addItem(QApplication.translate("tilauscope_beancave", "All coffees"), "")
            for group in sorted(labels, key=lambda key: fold(labels[key])):
                combo.addItem(f"{labels[group]} ({counts[group]})", group)
            combo.setCurrentIndex(max(combo.findData(chosen), 0))
        finally:
            combo.blockSignals(False)
        if (combo.currentData() or "") != chosen:
            self._refilter_roasts(lambda: self._roast_proxy.set_group(""))
        else:
            self._update_list_chrome()

    def _build_coffee_chip(self) -> QFrame:
        """The coffee the list follows, in place of the coffee list while one is chosen."""
        self._followed_bean_name = ""
        self._coffee_labels = {}
        chip = self.roast_coffee_chip = QFrame()
        chip.setObjectName("coffeeChip")
        chip.setFixedHeight(32)
        chip.setStyleSheet(
            f"QFrame#coffeeChip {{ background:{tint('ACCENT', 0.14)};border:1px solid {THEME['ACCENT']};"
            f"border-radius:16px; }}")
        lay = QHBoxLayout(chip)
        lay.setContentsMargins(10, 0, 5, 0)
        lay.setSpacing(7)
        icon = QLabel()
        icon.setPixmap(svg_icon(
            "M5 8h11v6a5 5 0 0 1-5 5h-1a5 5 0 0 1-5-5zM16 10h2a2 2 0 0 1 0 4h-2",
            THEME['ACCENT'], 14, 1.8).pixmap(QSize(14, 14)))
        icon.setStyleSheet("background:transparent;border:none;")
        lay.addWidget(icon)
        self._coffee_chip_label = QLabel()
        self._coffee_chip_label.setStyleSheet(
            f"color:{THEME['ACCENT']};font-weight:600;background:transparent;border:none;")
        self._coffee_chip_label.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
        lay.addWidget(self._coffee_chip_label, 1)
        close = QPushButton("✕")
        close.setFixedSize(22, 22)
        close.setCursor(QCursor(Qt.CursorShape.PointingHandCursor))
        close.setToolTip(QApplication.translate("tilauscope_beancave", "Show all coffees"))
        close.setStyleSheet(
            f"QPushButton {{ background:{tint('ACCENT', 0.2)};color:{THEME['ACCENT']};border:none;"
            f"border-radius:11px;font-size:10px;font-weight:700;padding:0; }}"
            f"QPushButton:hover {{ background:{THEME['ACCENT']};color:{THEME['BG']}; }}")
        close.clicked.connect(self._show_all_coffees)
        lay.addWidget(close)
        chip.hide()
        return chip

    def follow_bean(self, bean) -> None:  # noqa: ANN001
        """Narrow the list to one coffee, on an explicit request: a double-click
        in the catalogue or All N roasts on its record."""
        uuid = getattr(bean, 'uuid', '') or ''
        if not uuid:
            return
        self._show_roast_side(0)
        crop = int(getattr(bean, 'crop', 0) or 0)
        self._followed_bean_name = f"{bean.name} · {crop}" if crop > 0 else (bean.name or "")
        group = f"bean:{uuid}"
        combo = self.roast_coffee_combo
        combo.blockSignals(True)
        try:
            # A coffee with no roast has no entry: the list stays on it, empty, and says why.
            combo.setCurrentIndex(max(combo.findData(group), 0))
        finally:
            combo.blockSignals(False)
        self._refilter_roasts(lambda: self._roast_proxy.set_group(group))
        if not self._roast_proxy.rowCount() and self._selected_fnames:
            # The roast on screen belongs to another coffee: the detail empties with the list.
            self._selected_fnames = []
            self._highlight_selected()
            self.load_roast_data_and_plot()

    @pyqtSlot()
    def _show_all_coffees(self) -> None:
        combo = self.roast_coffee_combo
        combo.blockSignals(True)
        try:
            combo.setCurrentIndex(0)
        finally:
            combo.blockSignals(False)
        self._refilter_roasts(lambda: self._roast_proxy.set_group(""))

    def _update_coffee_chip(self, shown: int) -> None:
        """The chip names the followed coffee and its roasts; the coffee list stands in for it otherwise."""
        group = self._roast_proxy.group()
        self.roast_coffee_chip.setVisible(bool(group))
        self.roast_coffee_combo.setVisible(not group)
        if not group:
            return
        name = self._coffee_labels.get(group) or self._followed_bean_name
        count = (QApplication.translate("tilauscope_beancave", "no roast") if shown == 0 else
                 QApplication.translate("tilauscope_beancave", "1 roast") if shown == 1 else
                 QApplication.translate("tilauscope_beancave", "{0} roasts").format(shown))
        self._coffee_chip_label.setText(f"{name} · {count}")
        self._coffee_chip_label.setToolTip(name)

    def _refilter_roasts(self, change) -> None:  # noqa: ANN001
        """A search, coffee or order change: the list follows, the detail stays."""
        with self._silently():
            change()
        self._highlight_selected()
        self._update_list_chrome()

    def _show_missing_roast_folder(self) -> None:
        with self._silently():
            self._roast_model.set_rows([])
        self._roast_folder_missing = True
        self._list_scanning = False
        self._refresh_coffee_filter()
        self._update_list_chrome()

    def _update_list_chrome(self) -> None:
        """The counts, Clear filters and the empty states, from what the list holds."""
        try:
            total = self._roast_model.rowCount()
            shown = self._roast_proxy.rowCount()
            filtered = self._roast_proxy.is_filtered()
            self.roast_total_label.setText(str(total) if total else "")
            if filtered:
                self.roast_count_label.setText(QApplication.translate(
                    "tilauscope_beancave", "{0} of {1} roasts").format(shown, total))
            else:
                self.roast_count_label.setText(roast_count_text(total))
            self.roast_clear_filters_button.setVisible(filtered)
            self._update_coffee_chip(shown)
            group = self._roast_proxy.group()

            text, action = "", ""
            if total == 0 and self._roast_folder_missing:
                title = QApplication.translate("tilauscope_beancave", "Roast folder not found")
                action = 'folder'
            elif total == 0 and not self._list_scanning:
                title = QApplication.translate("tilauscope_beancave", "No roasts yet")
                text = QApplication.translate("tilauscope_beancave",
                                              "Your roasts appear here once the first one is saved.")
            elif total and group and group not in self._coffee_labels:
                title = QApplication.translate("tilauscope_beancave", "{0} has no roast yet").format(
                    self._followed_bean_name)
                text = QApplication.translate("tilauscope_beancave",
                                              "Its first roast will appear here. The plan starts from its characteristics.")
                action = 'all'
            elif total and not shown and self.roast_search.text().strip():
                title = QApplication.translate("tilauscope_beancave", "No roast matches “{0}”").format(
                    self.roast_search.text().strip())
                action = 'search'
            elif total and not shown:
                title = QApplication.translate("tilauscope_beancave", "No roast matches the filters")
                action = 'filters'
            else:
                self.roast_list_stack.setCurrentIndex(0)
                return

            self.roast_empty_title.setText(title)
            self.roast_empty_text.setText(text)
            self.roast_empty_text.setVisible(bool(text))
            if action == 'folder':
                self.roast_empty_button.setText(QApplication.translate("tilauscope_beancave", "Choose folder"))
            elif action == 'search':
                self.roast_empty_button.setText(QApplication.translate("tilauscope_beancave", "Clear search"))
            elif action == 'filters':
                self.roast_empty_button.setText(QApplication.translate("tilauscope_beancave", "Clear filters"))
            elif action == 'all':
                self.roast_empty_button.setText(QApplication.translate("tilauscope_beancave", "Show all coffees"))
            self._roast_empty_action = action
            self.roast_empty_button.setVisible(bool(action))
            self.roast_list_stack.setCurrentIndex(1)
        except RuntimeError:
            pass   # the dialog is being torn down

    @pyqtSlot(str)
    def _on_roast_search_edited(self, _text: str) -> None:
        self._search_debounce.start()

    @pyqtSlot()
    def _on_roast_search_settled(self) -> None:
        self._refilter_roasts(lambda: self._roast_proxy.set_query(self.roast_search.text()))

    @pyqtSlot(int)
    def _on_roast_coffee_changed(self, _index: int) -> None:
        group = self.roast_coffee_combo.currentData() or ""
        self._refilter_roasts(lambda: self._roast_proxy.set_group(group))

    @pyqtSlot(int)
    def _on_roast_sort_changed(self, _index: int) -> None:
        mode = self.roast_sort_combo.currentData() or SORT_RECENT
        QSettings().setValue(self._ROAST_SORT_KEY, mode)
        self._refilter_roasts(lambda: self._roast_proxy.set_sort(mode))

    @pyqtSlot()
    def _clear_roast_filters(self) -> None:
        self._search_debounce.stop()
        for widget in (self.roast_search, self.roast_coffee_combo):
            widget.blockSignals(True)
        try:
            self.roast_search.clear()
            self.roast_coffee_combo.setCurrentIndex(0)
        finally:
            for widget in (self.roast_search, self.roast_coffee_combo):
                widget.blockSignals(False)

        def clear() -> None:
            self._roast_proxy.set_query("")
            self._roast_proxy.set_group("")
        self._refilter_roasts(clear)

    @pyqtSlot()
    def _on_roast_empty_action(self) -> None:
        if self._roast_empty_action == 'folder':
            self.select_alog_directory()
        elif self._roast_empty_action in ('search', 'filters'):
            self._clear_roast_filters()
        elif self._roast_empty_action == 'all':
            self._show_all_coffees()

    @pyqtSlot()
    def _focus_roast_list(self) -> None:
        view = self.roast_list_view
        view.setFocus()
        if not view.currentIndex().isValid() and self._roast_proxy.rowCount():
            view.selectionModel().setCurrentIndex(
                self._roast_proxy.index(0, 0), QItemSelectionModel.SelectionFlag.NoUpdate)

    @pyqtSlot()
    def _focus_roast_search(self) -> None:
        search = self.blend_list.search if self.roast_side_switch.current() == 1 else self.roast_search
        search.setFocus()
        search.selectAll()

    # ── The detail head ──────────────────────────────────────────────────────

    def _row_for(self, fname: str) -> RoastRow | None:
        index = self._roast_model.row_of(fname) if fname else -1
        return self._roast_model.rows()[index] if index >= 0 else None

    def _roast_meta_text(self, row: RoastRow) -> str:
        """The day, time, process, crop and batch of a roast, on one line."""
        parts: list[str] = []
        if row.epoch > 0:
            when = datetime.fromtimestamp(row.epoch)
            day = self._roast_proxy.display_locale().toString(
                QDate(when.year, when.month, when.day), 'dddd d MMMM yyyy')
            parts += [day[:1].upper() + day[1:], when.strftime('%H:%M')]
        if row.process:
            parts.append(row.process)
        if row.crop:
            parts.append(QApplication.translate("tilauscope_beancave", "Crop {0}").format(row.crop))
        if row.batch:
            parts.append(QApplication.translate("tilauscope_beancave", "Batch {0}").format(row.batch))
        return " · ".join(parts)

    def _set_detail_mode(self, mode: str) -> None:
        """Which parts of the head show: 'none', 'single' or 'compare'."""
        self._detail_mode = mode
        single, compare = mode == 'single', mode == 'compare'
        self.roast_detail_meta.setVisible(single)
        self.roast_compare_chips.setVisible(compare)
        self.roast_compare_clear.setVisible(compare)
        self.roast_compare_note.setVisible(compare and bool(self.roast_compare_note.text()))
        for tile in self.roast_tiles[:3]:
            tile.setVisible(single or compare)
        self.roast_tiles[3].setVisible(single)
        self.roast_energy_tile.setVisible(single)
        if not single:
            self.roast_result_banner.hide()
            self.roast_shared_banner.hide()
            self.roast_tasting_banner.hide()
        self._refresh_journal()
        self._refresh_plan()

    def _show_all_figures(self, on: bool) -> None:
        self._stats_all_figures = on
        self._set_stats_view(False)

    def _clear_stats_summary(self) -> None:
        """No roast on screen: the page shows the sheet's own message, not the last roast's summary."""
        # Also reached while the page is being built, before the summary exists.
        summary = getattr(self, 'roast_stats_summary', None)
        if summary is not None:
            summary.clear()
            self._set_stats_view(False)

    def _refresh_journal(self) -> None:
        """The Journal follows the roast on screen, and is read only while it shows."""
        # Reached from slots: an escape here would close the application.
        try:
            view = getattr(self, 'roast_journal_view', None)
            if view is None or self.viewer_pages.currentWidget() is not view:
                return
            profile = self.displayed_profile() if self._detail_mode == 'single' else None
            bean = self.bean_from_profile(profile) if profile else None
            if not profile:
                view.show_message(QApplication.translate(
                    "tilauscope_beancave", "Select one roast to read its coffee's journal."))
            elif bean is None:
                view.show_message(QApplication.translate(
                    "tilauscope_beancave", "This roast is not linked to a coffee."))
            else:
                from tilauscope import tasting_log  # noqa: PLC0415
                from tilaucore.roast_journal import journal_rows  # noqa: PLC0415
                rows = journal_rows(bean.uuid, self._metadata_cache.records.values(),
                                    tasting_log.load(self.beancave_directory).entries)
                view.show_rows(rows, str(profile.get('roastUUID') or ''), self.aw.qmc.mode)
        except Exception:  # noqa: BLE001  pylint: disable=broad-except
            _log.exception("the journal could not be shown")

    def _refresh_plan(self) -> None:
        """The Plan page follows the roast on screen, and is read only while it shows."""
        # Reached from slots: an escape here would close the application.
        try:
            view = getattr(self, 'roast_plan_view', None)
            if view is not None and self.viewer_pages.currentWidget() is view:
                view.show_roast(self.displayed_profile() if self._detail_mode == 'single' else None,
                                self.aw.qmc.mode)
        except Exception:  # noqa: BLE001  pylint: disable=broad-except
            _log.exception("the roast could not be shown beside its plan")

    def _show_tiles(self, texts: list) -> None:
        for tile, text in zip(self.roast_tiles, texts):
            tile.show_text(text)

    def _show_detail_none(self) -> None:
        self.roast_detail_title.setText("")
        self.roast_detail_title.setToolTip("")
        self._set_detail_mode('none')
        self._clear_stats_summary()

    def _show_detail_single(self, fname: str) -> None:
        """Open the head on one roast; its figures follow once it has loaded.

        From one roast to the next the head is left as it is and swapped in one
        step by `_fill_detail_single`: blanking it in between made it empty and
        refill, the curve jumping by a banner's height, on every click.
        """
        if getattr(self, '_detail_mode', 'none') == 'single':
            return
        self._name_detail(fname)
        self._show_tiles(roast_tiles(None))
        self.roast_energy_tile.show_text(energy_tile(None))
        self.roast_energy_tile.set_clickable(False)
        self.roast_result_banner.hide()
        self.roast_shared_banner.hide()
        self.roast_tasting_banner.hide()
        self._set_detail_mode('single')

    def _name_detail(self, fname: str) -> None:
        row = self._row_for(fname)
        title = row.title if row is not None else Path(fname).stem
        self.roast_detail_title.setText(title)
        self.roast_detail_title.setToolTip(title)
        self.roast_detail_meta.setText(self._roast_meta_text(row) if row is not None else "")

    def _fill_detail_single(self, profile) -> None:  # noqa: ANN001
        """The name and figures of the roast just loaded, and the banner when its result is missing."""
        # Reached from a load's completion slot: an escape here would close the application.
        try:
            self._name_detail(getattr(self, '_loading_fname', ''))
            facts = roast_facts(profile) if profile else None
            bean = self.bean_from_profile(profile) if profile else None
            self._show_tiles(roast_tiles(facts, float(getattr(bean, 'price_per_kg', 0.0) or 0.0)))
            self.roast_result_banner.setVisible(facts is not None and not facts.has_result)
        except Exception:  # noqa: BLE001  pylint: disable=broad-except
            _log.exception("the roast's figures could not be shown")
        try:
            self._refresh_tasting_banner(profile)
        except Exception:  # noqa: BLE001  pylint: disable=broad-except
            _log.exception("the roast's tasting could not be shown")
        self._refresh_journal()
        self._refresh_plan()
        if not profile:
            self._clear_stats_summary()
        try:
            self._refresh_shared_banner(profile)
        except Exception:  # noqa: BLE001  pylint: disable=broad-except
            _log.exception("the roast's shared state could not be shown")
        try:
            energy = energy_tile(profile)
            self.roast_energy_tile.show_text(energy)
            self.roast_energy_tile.set_clickable(
                energy.value != DASH,
                QApplication.translate("tilauscope_beancave", "Opens the energy details of this roast"))
        except Exception:  # noqa: BLE001  pylint: disable=broad-except
            _log.exception("the roast's energy could not be shown")

    @staticmethod
    def _roast_epoch(profile) -> int:  # noqa: ANN001
        epoch = int(profile.get('roastepoch') or 0)
        if epoch <= 0 and profile.get('roastisodate'):
            try:
                epoch = int(datetime.fromisoformat(str(profile['roastisodate'])).timestamp())
            except ValueError:
                epoch = 0
        return epoch

    def _refresh_tasting_banner(self, profile) -> None:  # noqa: ANN001
        """Recall the roast's tasting, or ask for one once it has rested; nothing before."""
        from tilauscope import tasting_log  # noqa: PLC0415
        from tilauscope.brew_advisor import RestStatus, rest_window  # noqa: PLC0415
        from tilauscope.cave.tasting_dialog import (  # noqa: PLC0415
            defect_labels, found_said, intention_said, verdict_labels)
        banner = self.roast_tasting_banner
        roast_uuid = str((profile or {}).get('roastUUID') or '')
        if not roast_uuid:
            banner.hide()
            return
        tasting = tasting_log.load(self.beancave_directory).entries.get(roast_uuid)
        bean = self.bean_from_profile(profile)
        is_reference = bean is not None and bean.reference_roast_uuid == roast_uuid
        shared, styled = bool(profile.get('tilau_shared')), bool(recorded_style(profile))
        learned = shared and not styled and not profile.get('tilau_exclude_learning')
        liked = tasting is not None and tasting.verdict == 'yes' and not (shared and styled)
        banner.set_reference(is_reference or (bean is not None and (learned or liked)),
                             is_reference)
        if tasting is not None:
            labels = defect_labels()
            parts = [verdict_labels().get(tasting.verdict, '')] + [labels[d] for d in tasting.defects if d in labels]
            parts += [intention_said(tasting), found_said(tasting, bean.flavour_notes if bean is not None else '')]
            verdict = " · ".join(p for p in parts if p)
            if profile.get('tilau_shared'):
                # The sender's verdict on their own cup: read, never edited as if it were the operator's.
                banner.show_state(QApplication.translate("tilauscope_beancave", "Their tasting: {0}").format(verdict), "")
            else:
                banner.show_state(QApplication.translate("tilauscope_beancave", "Tasted: {0}").format(verdict),
                                  QApplication.translate("Menu", "Edit"))
            return
        if profile.get('tilau_shared'):
            # The sender's cup cannot be tasted here: no Taste prompt, the ★ stays on the line.
            banner.show_state(QApplication.translate("tilauscope_beancave", "No tasting came with this roast."), "")
            return
        epoch = self._roast_epoch(profile)
        colour = roast_agtron(float(profile.get('ground_color') or 0), float(profile.get('whole_color') or 0),
                              str(profile.get('color_system') or ''))[0]
        # Calendar days, as the rest calendar counts them — not 24-hour slices.
        days = ((datetime.now().astimezone().date()
                 - datetime.fromtimestamp(epoch, tz=UTC).astimezone().date()).days
                if epoch > 0 else -1)
        if days >= 0 and rest_window(colour, days).status != RestStatus.FRESH:
            banner.show_state(QApplication.translate("tilauscope_beancave", "Rested and ready — how did it taste?"),
                              QApplication.translate("tilauscope_beancave", "Taste…"))
        else:
            banner.hide()

    def _refresh_shared_banner(self, profile) -> None:  # noqa: ANN001
        """On a roast from another roaster: whether the plan learns from it, and the way to change that."""
        from tilauscope.coffee_share import other_machine  # noqa: PLC0415
        banner = self.roast_shared_banner
        shared = (profile or {}).get('tilau_shared')
        if not shared:
            banner.hide()
            return
        roaster = str((shared.get('roaster') if isinstance(shared, dict) else '') or profile.get('roastertype') or '')
        elsewhere = other_machine(roaster, str(getattr(self.aw.qmc, 'roastertype_setup', '') or ''))
        if elsewhere:
            banner.show_state(QApplication.translate(
                "tilauscope_beancave",
                "Roasted on a {0}. Replay it on your roaster: the roast you make will teach your plan.").format(elsewhere), "")
        elif recorded_style(profile):   # made with a roasting style: it never teaches, there is nothing to choose
            banner.show_state(style_note(lambda pair: QApplication.translate(*pair)), "")
        elif profile.get('tilau_exclude_learning'):
            banner.show_state(QApplication.translate(
                "tilauscope_beancave",
                "Your plan does not learn from a shared roast until you choose to. Once it does, the roast can take the ★ and guide your next roasts of this coffee."),
                QApplication.translate("tilauscope_beancave", "Learn from this roast"))
        else:
            banner.show_state(QApplication.translate(
                "tilauscope_beancave",
                "Your plan learns from this roast. It can take the ★ and guide your next roasts of this coffee."),
                QApplication.translate("tilauscope_beancave", "Stop learning from this roast"))

    @pyqtSlot()
    def _toggle_learning(self) -> None:
        """The shared banner's button: learn from the roast on screen, or stop."""
        # Reached from a click slot: an escape here would close the application.
        try:
            from tilauscope.coffee_share import learn_from  # noqa: PLC0415
            profile, path = self.displayed_profile() or {}, self.displayed_profile_path()
            if not profile.get('tilau_shared') or path is None:
                return
            learn = bool(profile.get('tilau_exclude_learning'))
            roast_uuid = str(profile.get('roastUUID') or '')
            bean = self.bean_from_profile(profile)
            if not learn and bean is not None and roast_uuid and bean.reference_roast_uuid == roast_uuid:
                reply = show_styled_message(
                    self, QApplication.translate("tilauscope_beancave", "Reference roast"),
                    QApplication.translate("tilauscope_beancave",
                                           "This roast is the reference of this coffee. Stop learning from it and remove its ★?"),
                    QMessageBox.Icon.Question, width=420,
                    buttons=[QApplication.translate("tilauscope_beancave", "Stop learning"),
                             QApplication.translate("Button", "Cancel")])
                if reply != 0 or not self._set_reference_roast(bean, roast_uuid, False):
                    return
            learn_from(path, learn)
            profile = self.displayed_profile() or {}
            self._refresh_shared_banner(profile)
            self._refresh_tasting_banner(profile)
            self.trigger_cache_refresh()
        except Exception:  # noqa: BLE001  pylint: disable=broad-except
            _log.exception("learning from the shared roast could not be changed")
            self._show_message(self, QApplication.translate("tilauscope_beancave", "Reference roast"),
                               QApplication.translate("tilauscope_common", "An unexpected error occurred"),
                               QMessageBox.Icon.Warning)

    def _open_tasting(self) -> None:
        """The tasting form of the roast on screen."""
        from tilauscope.cave.tasting_dialog import TastingDialog  # noqa: PLC0415
        # Not `lastprofiledata`: the Roast Plan tab points it at its own reference roast.
        profile = self.displayed_profile() or {}
        roast_uuid = str(profile.get('roastUUID') or '')
        if not roast_uuid:
            self._show_message(self, QApplication.translate("tilauscope_beancave", "Tasting"),
                               QApplication.translate("tilauscope_beancave", "Please select a roast file first."))
            return
        bean = self.bean_from_profile(profile)
        coffee = (bean.name if bean is not None else '') or str(profile.get('title') or '')
        dlg = TastingDialog(self, directory=str(self.beancave_directory), roast_uuid=roast_uuid,
                            bean_uuid=(bean.uuid if bean is not None else ''), coffee=coffee,
                            roast_epoch=self._roast_epoch(profile), mode=self.aw.qmc.mode,
                            is_reference=bean is not None and bean.reference_roast_uuid == roast_uuid,
                            intention=(bean.intention if bean is not None else ''),
                            announced=(bean.flavour_notes if bean is not None else ''))
        if dlg.exec():
            choice = dlg.reference_choice()
            if choice is not None and bean is not None:
                self._set_reference_roast(bean, roast_uuid, choice)
            self._repaint_references()
            self._refresh_tasting_banner(profile)
            self._refresh_journal()

    @pyqtSlot(bool)
    def _toggle_reference(self, on: bool) -> None:
        """The banner's star: mark or clear the roast on screen as its coffee's reference."""
        # Reached from a click slot: an escape here would close the application.
        try:
            profile = self.displayed_profile() or {}
            roast_uuid = str(profile.get('roastUUID') or '')
            bean = self.bean_from_profile(profile)
            if bean is not None and roast_uuid:
                self._set_reference_roast(bean, roast_uuid, on)
            # Whatever happened — saved, refused or cancelled — the star shows the record.
            self._refresh_tasting_banner(profile)
        except Exception:  # noqa: BLE001  pylint: disable=broad-except
            _log.exception("the reference roast could not be changed")

    def _open_roast_energy(self) -> None:
        """The energy sheet of the roast on screen, read from its own profile."""
        try:
            profile = self.displayed_profile()   # not the Roast Plan tab's reference roast
            if not profile:
                return
            from tilauscope.energy_panel import EnergyPanel
            EnergyPanel(self.aw, self, profile=profile).show()
        except Exception:  # noqa: BLE001  pylint: disable=broad-except
            _log.exception("the roast's energy sheet could not be opened")

    def _compare_chips_html(self, fnames: list[str]) -> str:
        """Each compared roast, named in its curve's colour."""
        chips = []
        for position, fname in enumerate(fnames):
            row = self._row_for(fname)
            hue = self._comparison_colour(position)
            name = html.escape(row.title if row is not None else Path(fname).stem)
            when = (datetime.fromtimestamp(row.epoch).strftime('%H:%M')
                    if row is not None and row.epoch > 0 else "")
            chips.append(f'<span style="color:{hue};">●</span>&nbsp;{name}'
                         f'&nbsp;<span style="color:{THEME["SUBTEXT"]};">{when}</span>')
        return "&nbsp;&nbsp;&nbsp; ".join(chips)

    def _show_detail_multi(self, fnames: list[str], selected_count: int) -> None:
        """Name the compared roasts at once; their ranges follow once they have loaded."""
        self.roast_detail_title.setText(
            QApplication.translate("tilauscope_beancave", "{0} roasts compared").format(len(fnames)))
        self.roast_detail_title.setToolTip("")
        self.roast_compare_chips.setText(self._compare_chips_html(fnames))
        self.roast_compare_note.setText(
            QApplication.translate("tilauscope_beancave", "Only the first five selected roasts are drawn.")
            if selected_count > len(fnames) else "")
        self._show_tiles(comparison_tiles(None))
        self._set_detail_mode('compare')

    def _fill_detail_multi(self) -> None:
        """The ranges across the roasts that loaded, named as the curves are drawn."""
        # Reached from a load's completion slot: an escape here would close the application.
        try:
            if not self._multi_curves:
                return
            fnames = [Path(curve['filepath']).name for curve in self._multi_curves]
            self.roast_detail_title.setText(
                QApplication.translate("tilauscope_beancave", "{0} roasts compared").format(len(fnames)))
            self.roast_compare_chips.setText(self._compare_chips_html(fnames))
            facts = [roast_facts(curve['data']) for curve in self._multi_curves if curve.get('data')]
            self._show_tiles(comparison_tiles(facts))
        except Exception:  # noqa: BLE001  pylint: disable=broad-except
            _log.exception("the comparison figures could not be shown")

    @pyqtSlot()
    def _leave_comparison(self) -> None:
        """Clear: the first roast of the comparison, on its own."""
        if len(self._selected_fnames) > 1 and self.select_roast(self._selected_fnames[0]):
            self.load_roast_data_and_plot()

    # ── The curve card's choices ─────────────────────────────────────────────

    @staticmethod
    def _parse_custom_range(text: str) -> tuple[float, float]:
        """A saved "start,end" in seconds, or 0–12 min when there is none to read."""
        try:
            start, end = (float(part) for part in text.split(','))
            if 0 <= start < end:
                return start, end
        except ValueError:
            pass
        return 0.0, 720.0

    @pyqtSlot()
    def _show_curve_page(self) -> None:
        self.detail_page_switch.set_current(0)
        self._on_detail_page_changed(0)

    @pyqtSlot(int)
    def _on_detail_page_changed(self, index: int) -> None:
        self.viewer_pages.setCurrentIndex(index)
        # Full screen expands the curve, and Statistics holds none: left on that
        # page the button opened a curve the card was not showing.
        self.zoom_button.setVisible(index == 0)
        self.curve_bar.setVisible(index == 0)
        self._refresh_journal()
        self._refresh_plan()

    @pyqtSlot(int)
    def _on_curve_view_changed(self, index: int) -> None:
        self._curve_view = self._CURVE_VIEWS[index]
        QSettings().setValue(self._CURVE_VIEW_KEY, self._curve_view)
        # A slot: an escape here would close the application.
        try:
            self._apply_curve_view()
        except Exception:  # noqa: BLE001  pylint: disable=broad-except
            _log.exception("the curve view could not be changed")

    @pyqtSlot(int)
    def _on_compare_view_changed(self, index: int) -> None:
        self._multi_view_mode = ('overlay', 'consistency', 'align')[index]
        if self._multi_curves:
            self._plot_multi_curves()

    @pyqtSlot(int)
    def _on_curve_range_activated(self, index: int) -> None:
        mode = self._CURVE_RANGES[index]
        if mode == 'custom' and not self._ask_custom_range():
            # Dismissed: the range in force stays lit.
            self.curve_range_switch.set_current(self._CURVE_RANGES.index(self._curve_range))
            return
        if mode == self._curve_range and mode != 'custom':
            return
        self._curve_range = mode
        QSettings().setValue(self._CURVE_RANGE_KEY, mode)
        try:
            self._apply_time_range()
        except Exception:  # noqa: BLE001  pylint: disable=broad-except
            _log.exception("the curve's time range could not be changed")

    def _ask_custom_range(self) -> bool:
        """Custom…: a start and an end in m:ss, under the switch. False when dismissed."""
        start_s, end_s = self._curve_custom_range
        menu = QMenu(self.curve_range_switch)
        menu.setStyleSheet(menu_qss())
        panel = QWidget()
        grid = QGridLayout(panel)
        grid.setContentsMargins(10, 8, 10, 8)
        start = QTimeEdit(QTime(0, 0).addSecs(int(start_s)))
        end = QTimeEdit(QTime(0, 0).addSecs(int(end_s)))
        for field in (start, end):
            field.setDisplayFormat("m:ss")
        grid.addWidget(QLabel(QApplication.translate("Label", "From")), 0, 0)
        grid.addWidget(start, 0, 1)
        grid.addWidget(QLabel(QApplication.translate("tilauscope_beancave", "To")), 1, 0)
        grid.addWidget(end, 1, 1)
        apply_button = QPushButton(QApplication.translate("Button", "Apply"))
        apply_button.setProperty('variant', 'primary')
        hint = QLabel("")
        hint.setProperty('variant', 'caption')
        hint.setWordWrap(True)
        hint.setStyleSheet(f"color: {THEME['WARNING']};")
        hint.hide()
        applied: list[bool] = []

        def apply() -> None:
            # A range that cannot be read says so here, and the fields stay open:
            # closing on it snapped the switch back with nothing to act on.
            problem = custom_range_error(QTime(0, 0).secsTo(start.time()),
                                         QTime(0, 0).secsTo(end.time()))
            hint.setText(problem)
            hint.setVisible(bool(problem))
            if problem:
                return
            applied.append(True)
            menu.close()

        apply_button.clicked.connect(apply)
        grid.addWidget(apply_button, 2, 0, 1, 2)
        grid.addWidget(hint, 3, 0, 1, 2)
        holder = QWidgetAction(menu)
        holder.setDefaultWidget(panel)
        menu.addAction(holder)
        menu.exec(self.curve_range_switch.mapToGlobal(QPoint(0, self.curve_range_switch.height())))
        menu.deleteLater()   # built per use; deferred, so the fields are still read below
        if not applied:
            return False
        low = QTime(0, 0).secsTo(start.time())
        high = QTime(0, 0).secsTo(end.time())
        self._curve_custom_range = (float(low), float(high))
        QSettings().setValue(self._CURVE_CUSTOM_KEY, f"{low},{high}")
        return True

    @pyqtSlot(bool)
    def _on_burner_air_toggled(self, checked: bool) -> None:
        self._curve_show_settings = checked
        QSettings().setValue(self._CURVE_SETTINGS_KEY, checked)
        self._sync_burner_air_text()
        self._replot_single()

    def _sync_burner_air_text(self) -> None:
        label = literal_ampersand(
            QApplication.translate("tilauscope_beancave", "Burner & air"))
        self.burner_air_button.setText(f"✓  {label}" if self.burner_air_button.isChecked() else label)



    def load_roast_data_and_plot(self) -> None:
        selected = self.selected_roast_fnames()
        self.roast_analysis_view.clear_profile(QApplication.translate(
            "tilauscope_beancave", "Select one roast to analyze; its readings will load first."))
        if not selected:
            self.roast_plot_label.setText(QApplication.translate("tilauscope_beancave","Select a roast file to see the curve preview."))
            self.roast_info_text.setText(QApplication.translate("tilauscope_beancave","Roast Information will appear here."))
            self._set_viewer_buttons_enabled(False, multi=False)
            self._show_detail_none()
            self.canvas_container.hide()
            self.roast_plot_label.setAlignment(Qt.AlignmentFlag.AlignCenter)   # alone in the card
            return

        self.canvas_container.show()
        self.roast_plot_label.setAlignment(Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter)
        self.is_zoomed = False

        if len(selected) == 1:
            # ── MODE MONO — comportement original ────────────────────────────
            self._multi_mode = False
            self._multi_curves.clear()
            self._multi_progress.hide()
            self._set_viewer_buttons_enabled(True, multi=False)
            self._show_detail_single(selected[0])

            # The roast to draw is the SELECTED one, not the current one. Qt
            # tracks the two apart: the current item is the keyboard cursor, and
            # it is None right after the list is rebuilt and stale after a
            # ctrl-click that drops the row it still points at. Reading it here
            # drew another roast than the highlighted one, or raised on None and
            # left the canvas exactly as it was — a blank curve, no log line.
            filepath = Path(self.alog_directory) / selected[0]
            if not filepath.exists():
                _log.error(f"File not found in beancave plot routine: {filepath}")
                self._drop_displayed_roast()
                return
            self._cancel_alog_thread()
            self._start_alog_load(filepath,
                                  on_ok=self._alog_worker_finished_on_plot_ok,
                                  on_err=self._alog_worker_finished_on_plot_error)
        else:
            # ── MODE MULTI — comparaison ──────────────────────────────────────
            self._multi_mode = True
            self._multi_curves.clear()
            self._set_viewer_buttons_enabled(False, multi=True)
            # Annuler tout chargement en cours (mono ou multi précédent)
            self._cancel_alog_thread()
            # Réinitialiser la queue APRÈS l'annulation
            self._multi_load_queue = []
            self._multi_load_idx = 0

            filepaths = [str(fp) for fp in (Path(self.alog_directory) / fname for fname in selected)
                         if fp.exists()]

            filepaths = filepaths[:5]  # cap à 5 courbes
            if not filepaths:
                return
            self._show_detail_multi([Path(fp).name for fp in filepaths], len(selected))
            self._multi_load_queue = filepaths
            self._multi_progress.setMaximum(len(filepaths))
            self._multi_progress.setValue(0)
            self._multi_progress.show()
            self._load_next_multi_curve(self._multi_load_gen)

    # ── Helpers factored out ─────────────────────────────────────────────────

    def _on_multi_alog_thread_done(self, gen: int) -> None:
        """Null-ifie les refs multi quand le thread Qt est terminé."""
        if gen == self._multi_load_gen:   # never the handles of the comparison replacing it
            self._multi_alog_thread = None
            self._multi_alog_worker = None

    def _cancel_alog_thread(self) -> None:
        """Cancel any in-flight load thread (mono or multi).

        The final wait() is unbounded on purpose: this runs on every selection
        change, and returning while the load is still going lets the next one
        start beside it. Threads then pile up reading profiles and connecting
        signals, and Qt deadlocks the next widget construction against them —
        measured at 4 hangs in 10 opens when this wait was bounded.
        """
        # Chemin mono
        if hasattr(self, '_alog_thread') and self._alog_thread is not None:
            try:
                # its result, even one already queued, is dropped by the load number (_start_alog_load)
                if self._alog_thread.isRunning():
                    self._alog_thread.requestInterruption()
                    self._alog_thread.quit()
                    if not self._alog_thread.wait(2000):
                        _log.warning("alog load cancellation is still pending")
                        self._alog_thread.wait()
            except (AttributeError, RuntimeError):
                # C++ object already deleted by deleteLater
                pass
            self._alog_thread = None
            self._alog_worker = None
        # Chemin multi — every step already queued by the comparison being
        # replaced (curve, thread end, next load) carries the old number
        self._multi_load_gen += 1
        if hasattr(self, '_multi_alog_thread') and self._multi_alog_thread is not None:
            try:
                if self._multi_alog_thread.isRunning():
                    self._multi_alog_thread.requestInterruption()
                    self._multi_alog_thread.quit()
                    if not self._multi_alog_thread.wait(2000):
                        _log.warning("multi alog load cancellation is still pending")
                        self._multi_alog_thread.wait()
            except (AttributeError, RuntimeError):
                pass
            self._multi_alog_thread = None
            self._multi_alog_worker = None

    def _start_alog_load(self, filepath: Path, on_ok, on_err,
                         multi: bool = False) -> None:
        """Spin up _AlogLoadWorker for a single file.

        multi=True : chemin comparaison — pas de _on_alog_thread_done ni deleteLater
                     immédiat, le cleanup est géré par _on_multi_curve_loaded.
        multi=False : chemin mono — cleanup complet via _on_alog_thread_done.
        """
        worker = _AlogLoadWorker(parent=self, filepath=filepath, aw=self.aw)
        thread = QThread(self)
        worker.moveToThread(thread)
        # the worker goes with its thread object, never by its own deleteLater (see _launch_worker)
        thread._worker = worker
        thread.started.connect(worker.run)
        if multi:
            # En mode multi : le thread se quitte sur finished/error,
            # puis est détruit proprement ; les refs Python sont gérées
            # par _on_multi_curve_loaded / _on_multi_curve_error.
            gen = self._multi_load_gen
            worker.finished.connect(partial(self._if_current_comparison, gen, on_ok))
            worker.error.connect(partial(self._if_current_comparison, gen, on_err))
            worker.finished.connect(thread.quit)
            worker.error.connect(thread.quit)
            worker.cancelled.connect(thread.quit)
            self._multi_alog_thread = thread
            self._multi_alog_worker = worker
            thread.finished.connect(partial(self._on_multi_alog_thread_done, gen))
            thread.finished.connect(thread.deleteLater)
        else:
            # Chemin mono — disconnect never withdraws a call already queued, so
            # every result and thread end carries its load number: only the
            # latest one may paint or clear the handles.
            self._alog_load_gen += 1
            gen = self._alog_load_gen
            worker.finished.connect(partial(self._if_current_load, gen, on_ok))
            worker.error.connect(partial(self._if_current_load, gen, on_err))
            worker.finished.connect(thread.quit)
            worker.error.connect(thread.quit)
            worker.cancelled.connect(thread.quit)
            worker.cancelled.connect(partial(self._alog_load_cancelled, filepath.name))
            thread.finished.connect(partial(self._on_alog_thread_done, gen))
            thread.finished.connect(thread.deleteLater)
            self._alog_thread = thread
            self._alog_worker = worker
            # The roast this load is for. The completion handler cannot ask the
            # list any more: by then the list may have been rebuilt underneath.
            self._loading_fname = filepath.name
        thread.start()

    def _alog_load_cancelled(self, filename: str) -> None:
        """A roast load that was dropped before it produced anything.

        Cancelling is ordinary: clicking down the list replaces one load with the
        next, and the next one paints. What is not ordinary is a cancellation
        with nothing loading behind it — the curve then keeps whatever was on it,
        the operator is told nothing, and the log stays silent. That is exactly
        how a blank viewer with a clean log happens, so it is said out loud here.
        """
        if getattr(self, '_alog_thread', None) is not None:
            _logd.debug(f"roast load of '{filename}' replaced by a newer one")
            return
        _log.warning(
            f"roast load of '{filename}' was cancelled and nothing replaced it — "
            f"the curve is left as it was")
        self.roast_plot_label.setText(QApplication.translate(
            "tilauscope_beancave",
            "Loading was interrupted — select the roast again to see its curve."))

    def _set_viewer_buttons_enabled(self, enabled: bool, multi: bool) -> None:
        """Enable the actions for what is selected: one roast, several, or none."""
        self.refresh_action.setEnabled(True)
        self.zoom_button.setEnabled(enabled or multi)
        # Toggles Consistance / Aligné : visibles uniquement en comparaison multi
        # The view choices follow what is drawn: one roast's curves, or a comparison.
        self.curve_view_switch.setVisible(not multi)
        self.compare_view_switch.setVisible(multi)
        # A comparison is framed on its roasts, never on a chosen window.
        self.curve_range_caption.setVisible(not multi)
        self.curve_range_switch.setVisible(not multi)
        self.burner_air_button.setVisible(not multi)
        # One roast's actions: greyed with none selected, out of the way while comparing.
        mono = enabled and not multi
        alone = getattr(self.aw, 'tilau_standalone', False)
        for button in (self.load_artisan_button_viewer, self.load_artisan_background_button_viewer):
            button.setVisible(not multi and not (alone and button is self.load_artisan_background_button_viewer))
            button.setEnabled(mono)
        self.roast_share_palette.setVisible(not multi)
        self.palette_divider.setVisible(not multi)
        for action in (self.roast_finished_action, self.taste_action, self.print_pdf_label_action,
                       self.dial_in_action, self.curve_image_action, self.roast_card_action,
                       self.publish_roast_action, self.data_action):
            action.setEnabled(mono)
        # The printed label also needs the printer ready (heartbeat answered).
        self.print_label_action.setEnabled(mono and getattr(self, "_niimbot_connected", False))
        self.blend_palette.setVisible(multi)
        self._update_blend_actions()

    def _if_current_comparison(self, gen: int, slot: Any, *args: Any) -> None:
        if gen == self._multi_load_gen:
            slot(*args)

    def _load_next_multi_curve(self, gen: int) -> None:
        """Charge séquentiellement la prochaine courbe de la queue multi.
        Le cache est consulté dans le thread UI — thread-safe.
        Si cache hit : on injecte directement les données sans lancer de thread.
        Si cache miss : on lance _AlogLoadWorker."""
        if gen != self._multi_load_gen:   # a step queued by a replaced comparison
            return
        if self._multi_load_idx >= len(self._multi_load_queue):
            self._multi_progress.hide()
            self._plot_multi_curves()
            self._fill_detail_multi()
            return

        fp_str = self._multi_load_queue[self._multi_load_idx]
        fp = Path(fp_str)

        # Cache lookup dans le thread UI — consultation seule, jamais de parsing
        cached_data = self.peek_alog_cache(fp)
        if cached_data is not None:
            # Cache hit — calculer les deltas directement ici (thread UI, safe)
            _logd.debug(f"Multi cache hit: {fp.name}")
            try:
                deltabt = self.evaldeltas(cached_data, "temp2")
                deltaet = self.evaldeltas(cached_data, "temp1")
            except Exception as e:
                _logd.warning(f"evaldeltas cache hit failed: {e}")
                deltabt = None
                deltaet = None
            self._on_multi_curve_loaded(cached_data, deltaet, deltabt)
            return

        # Cache miss — lancer le worker
        _logd.debug(f"Multi cache miss, loading: {fp.name}")
        self._start_alog_load(fp,
                              on_ok=self._on_multi_curve_loaded,
                              on_err=self._on_multi_curve_error,
                              multi=True)

    @pyqtSlot(object, object, object)
    def _on_multi_curve_loaded(self, profiledata, deltaet, deltabt) -> None:
        """Slot appelé quand une courbe multi est chargée (thread ou cache hit)."""
        if self._multi_load_idx >= len(self._multi_load_queue):
            return
        fp = self._multi_load_queue[self._multi_load_idx]
        _logd.debug(f"Multi curve loaded [{self._multi_load_idx+1}/{len(self._multi_load_queue)}]: {Path(fp).name}")
        self._multi_curves.append({
            'filepath': fp,
            'data': profiledata,
            'deltabt': deltabt,
            'deltaet': deltaet,
            'title': profiledata.get('title', Path(fp).stem) if profiledata else Path(fp).stem,
        })
        self._multi_load_idx += 1
        self._multi_progress.setValue(self._multi_load_idx)
        # singleShot(0) laisse le thread courant terminer son cleanup si applicable
        QTimer.singleShot(0, partial(self._load_next_multi_curve, self._multi_load_gen))

    @pyqtSlot(str)
    def _on_multi_curve_error(self, err: str) -> None:
        _log.warning(f"Multi load error (skipped): {err}")
        self._multi_load_idx += 1
        self._multi_progress.setValue(self._multi_load_idx)
        QTimer.singleShot(0, partial(self._load_next_multi_curve, self._multi_load_gen))

    @pyqtSlot()
    def on_roast_finished_clicked(self) -> None:
        # In comparison mode `lastprofiledata` holds a roast that is not on screen.
        if getattr(self, "_multi_mode", False):
            return
        selected = self.selected_roast_fnames()
        if not selected:
            self._show_message(self,
                                QApplication.translate("Error Message","Error"),
                                QApplication.translate("tilauscope_beancave","Please, select a roast session first."), QMessageBox.Icon.Warning)
            return

        # 1. The roast on screen — not `lastprofiledata`, which the Roast Plan
        #    tab points at its own reference roast
        data = self.displayed_profile()
        if not data:
            return

        # 2. Load the roast in Artisan only if it is not already the open profile.
        ##   TILAU ## reloading from disk would discard any unsaved edits already
        ##   sitting in qmc (e.g. ground/whole colour) — the dialog must work from
        ##   the live qmc when the profile is already open.
        try:
            # The selected roast, not the current one: the current item is the
            # keyboard cursor and is None right after the list is rebuilt, which
            # made the button do nothing at all (the raise below is swallowed).
            filepath = Path(self.alog_directory) / selected[0]
            filename = filepath.name
            cur_file = getattr(self.aw, 'curFile', None)
            already_open = bool(cur_file) and Path(cur_file).resolve() == filepath.resolve()
            if getattr(self.aw, 'tilau_standalone', False):
                # Alone, no Artisan window holds the roast: the stand-in holds it,
                # and writes the result back into its file.
                self.aw.hold_roast(str(filepath), data)
            elif not already_open:
                self.aw.loadFile(str(filepath))
        except Exception as e:
            _logd.error(f"on_roast_finished_clicked: failed to load: {e}")
            return

        # 3. Identify the bean using cached UUID index or parsing
        target_bean = None
        target_uuid = self._alog_file_uuid.get(filename) or self.bean_uuid_from_profile(data)

        if target_uuid:
            target_bean = self.uuidmap.get(target_uuid)

        if target_bean is None:
            selected_rows = self.datatable.selectionModel().selectedRows()
            if selected_rows:
                target_bean = self.cave.green_beans[selected_rows[0].row()]

        if target_bean is None:
            self._show_message(self,
                QApplication.translate("tilauscope_beancave", "Missing Bean"),
                QApplication.translate("tilauscope_beancave", "This roast is not linked to any bean in your cave. Please select the bean in the 'Green Beans' tab first."),
                QMessageBox.Icon.Warning)
            return

        # 4. Get Green Weight
        green_weight = 0.0
        try:
            # weight: [in, out, unit]
            w_info = data.get("weight", [0.0, 0.0, "g"])
            green_weight = float(w_info[0])
        except (ValueError, TypeError, IndexError):
            pass

        from tilauscope.roast_properties import RoastResultDialog
        dlg = RoastResultDialog(target_bean, self.aw, green_weight=green_weight)
        if dlg.exec() != QDialog.DialogCode.Accepted:
            return

        # RoastResultDialog has saved the changed profile. Drop it from the read cache, reload the viewer
        # (curve + Advanced Stats) and re-index so the roast list and the
        # reference corpus follow the edit.
        self._alog_cache.pop(str(filepath), None)
        self.load_roast_data_and_plot()
        self.trigger_cache_refresh()

    @pyqtSlot()
    # Export the selected roast as a high-resolution portrait PNG
    def on_publish_roast(self, _checked: bool = False) -> None:
        """Export › Publish to the library: the roast on screen; the Library tab then shows it being sent."""
        try:
            profile = self.displayed_profile()
            bean = self.bean_from_profile(profile) if profile else None
            if self.library_tab_widget.publish_roast(bean, self.displayed_profile_path()):
                self.tab_widget.setCurrentWidget(self.library_tab)
        except Exception:  # noqa: BLE001  pylint: disable=broad-except
            _log.exception("publishing a roast failed")

    def on_export_roast_card(self) -> None:
        # In comparison mode `lastprofiledata` holds a roast that is not on screen.
        if getattr(self, "_multi_mode", False):
            return
        if not self.selected_roast_fnames():
            self._show_message(
                self,
                QApplication.translate("Error Message", "Error"),
                QApplication.translate("tilauscope_beancave", "Please, select a roast session first."),
                QMessageBox.Icon.Warning)
            return
        data = self.displayed_profile()   # not the Roast Plan tab's reference roast
        if not data:
            return

        # the live green bean record behind this roast, when its UUID resolves
        bean = self.bean_from_profile(data)

        # RoR is not stored in the .alog — recompute it the way the viewer does
        deltabt = None
        try:
            deltabt = self.evaldeltas(data, "temp2")
        except Exception as e:  # noqa: BLE001  pylint: disable=broad-except
            _logd.debug(f"roast card: RoR unavailable: {e}")
        energy = energy_tile(data).value
        energy = '' if energy == DASH else energy

        title = str(data.get('title') or 'roast')
        safe_name = _safe_filename(title, "roast")
        downloads_dir = QStandardPaths.writableLocation(QStandardPaths.StandardLocation.DownloadLocation)
        if not downloads_dir:
            downloads_dir = str(Path.home() / "Downloads")
        file_path = self._open_file_dialog_save(
            QApplication.translate("tilauscope_beancave", "Save Roast Card"),
            str(Path(downloads_dir) / f"{safe_name}.png"),
            QApplication.translate("tilauscope_beancave", "PNG Images (*.png)"))
        if not file_path:
            return

        try:
            from tilauscope.beancave_roast_card import RoastSocialCard
            if not file_path.lower().endswith(".png"):
                file_path += ".png"
            ok = RoastSocialCard().save_png(
                data, file_path, bean=bean, deltabt=deltabt, ror_unit=self.aw.qmc.mode, energy=energy,
                lane_colors=list(self.aw.qmc.EvalueColor))
        except Exception as e:
            _logd.error(f"Roast card export failed: {e}", exc_info=True)
            ok = False

        if ok:
            self._show_message(
                self,
                QApplication.translate("tilauscope_common", "Success"),
                QApplication.translate("tilauscope_beancave", "Roast card saved to") + f" {file_path}")
            self.try_to_open_file(file_path)
        else:
            self._show_message(
                self,
                QApplication.translate("Error Message", "Error"),
                QApplication.translate("tilauscope_beancave", "The roast card could not be generated."),
                QMessageBox.Icon.Warning)

    def show_data_reader_view(self) -> None:
        """Open the data reader on the roast the canvas shows.

        One reader at a time. It is not modal, so it follows the roast list:
        each roast that loads while it is open is shown in it.
        """
        if not self.selected_roast_fnames():
            self._show_message(
                self,
                QApplication.translate("Error Message", "Error"),
                QApplication.translate("tilauscope_beancave", "Please, select a roast session first."),
                QMessageBox.Icon.Warning)
            return
        # Not `lastprofiledata`: the Roast Plan tab points it at its own reference roast.
        data = self.displayed_profile()
        if not data:
            return
        title = self._displayed_roast_label()
        if self._data_reader is None:
            from tilauscope.roast_properties import RoastDataReaderDialog
            self._data_reader = RoastDataReaderDialog(dict(data), title=title, parent=self)
        else:
            self._data_reader.set_profile(dict(data), title=title)
        self._data_reader.show()
        self._data_reader.raise_()

    def _refresh_data_reader(self, profiledata) -> None:
        """Show the roast that just loaded in the data reader, when it is open."""
        reader = self._data_reader
        if reader is None or not profiledata:
            return
        try:
            if reader.isVisible():
                reader.set_profile(dict(profiledata), title=self._displayed_roast_label())
        except RuntimeError:
            self._data_reader = None   # C++ side already collected
        except Exception as e:  # noqa: BLE001  pylint: disable=broad-except
            # Called from a Qt slot: an escape would reach the excepthook and close the app.
            _logd.warning(f"data reader refresh failed: {e}")

    def _displayed_roast_label(self) -> str:
        """List label of the roast on the canvas, or "" when it is not in the list."""
        return self.roast_label(getattr(self, '_displayed_fname', ''))

    @pyqtSlot(str)
    def _alog_worker_finished_on_plot_error(self, filename:str):
        _logd.warning(f"Unable to read or decode alog file '{filename}'")
        self.roast_plot_label.setText(QApplication.translate("tilauscope_beancave","Error reading/parsing file"))
        self.roast_info_text.setText(QApplication.translate("tilauscope_beancave","Error reading/parsing file."))
        self.roast_analysis_view.clear_profile(QApplication.translate(
            "tilauscope_beancave", "The roast could not be read. Select it again to retry."))
        self._fill_detail_single(None)
        self._drop_displayed_roast()

    def _drop_displayed_roast(self) -> None:
        """The curve left on screen belongs to the previous roast: nothing may act on it under the new name."""
        self._displayed_fname = ""
        self.roast_curve.release_editor()
        self._set_viewer_buttons_enabled(False, multi=False)

    @pyqtSlot(object, object, object)
    def _alog_worker_finished_on_plot_ok(self, profiledata, deltaet, deltabt):
        _logd.debug("finished worker")
        self.lastprofiledata = profiledata
        # What is on the canvas is what this load carried. Asking the list here
        # answered "" whenever a background refresh had rebuilt it in the
        # meantime, and a blank booking makes the next refresh believe the
        # canvas shows another roast than it does.
        fname = getattr(self, '_loading_fname', '')
        if fname != self._displayed_fname:
            # Staged on the roast leaving the canvas and never saved: it belongs to that roast only.
            self._pending_timeindex = None
        self._displayed_fname = fname
        label = self.roast_label(self._displayed_fname)
        self.remember_deltas(profiledata, 'temp1', deltaet)
        self.remember_deltas(profiledata, 'temp2', deltabt)
        # Draws the roast and fills its sheet (display_roast_info) in one pass.
        try:   # a Qt slot: an escape would close the application
            self.plot_bt_curve_preview(self.lastprofiledata, deltaet, deltabt)  # type: ignore
        except Exception:  # noqa: BLE001  pylint: disable=broad-except
            _log.exception("the loaded roast could not be drawn")
        # ── Update header label with roast display name ──────────────────────
        # The detail head names it: the line above the curve is for messages only.
        self.roast_plot_label.setText("")
        self._fill_detail_single(profiledata)
        self._refresh_data_reader(profiledata)
        # ── Timeline hand-off: profile now fully loaded → open the Brew Advisor ──
        pend = getattr(self, "_pending_brew_after_load", None)
        if pend:
            self._pending_brew_after_load = None
            if label and self._displayed_fname == pend:
                self.show_barista_expert_view(self.lastprofiledata)

    def _if_current_load(self, gen: int, slot: Any, *args: Any) -> None:
        if gen == self._alog_load_gen:
            slot(*args)

    def _on_alog_thread_done(self, gen: int) -> None:
        """Clear refs after alog thread finishes normally so _cancel_threads
        and the next file selection won't see a stale thread handle."""
        if gen == self._alog_load_gen:   # a replaced load's end must not clear its successor's
            self._alog_thread = None
            self._alog_worker = None

    def displayed_profile(self) -> ProfileData | None:
        """The profile the canvas is actually showing, read back from its file.

        ``lastprofiledata`` is shared with the Roast Plan tab, which points it at
        its own reference roast. Anything that edits or overwrites the drawn
        roast must resolve it from the file on the canvas instead of trusting
        that handle, or it writes one roast into another one's file.
        """
        fname = getattr(self, '_displayed_fname', '')
        if not fname:
            return None
        try:
            return self.get_alog_data(Path(self.alog_directory) / fname)
        except Exception as e:
            _logd.warning(f"displayed_profile: could not read '{fname}': {e}")
            return None

    def selected_roast_path(self) -> Path | None:
        """Path of the roast selected in the list, or None.

        The guard and the action have to read the same thing. Testing
        ``selectedItems()`` and then acting on ``currentItem()`` answered two
        different roasts as soon as a ctrl-click dropped the current row, or the
        list was rebuilt underneath — so "Load in Artisan", the background curve
        and both labels could be produced for a roast the operator had not
        picked. The placeholder row carries no filename and yields None.
        """
        selected = self.selected_roast_fnames()
        return Path(self.alog_directory) / selected[0] if selected else None

    def displayed_profile_path(self) -> Path | None:
        """Path of the roast on the canvas, or None when nothing is displayed."""
        fname = getattr(self, '_displayed_fname', '')
        return Path(self.alog_directory) / fname if fname else None

    def evaldeltas(self, data: dict, deltaname:str):
        """The recomputed RoR series for one channel of a loaded profile.

        Smoothing the whole roast is the heaviest thing on this path and it runs
        on the GUI thread, so the result is memoised: selecting a roast, editing
        a milestone and drawing the stats all asked for the same series over and
        over, once per repaint. The key carries every setting that changes the
        outcome, so a unit or smoothing change recomputes rather than serving a
        stale curve.
        """
        qmc = self.aw.qmc
        ds = ror_span_samples(qmc, data, deltaname)
        cache_key = self._deltas_key(data, deltaname, ds)
        for cached_data, key, cached_deltas in self._deltas_cache:
            if cached_data is data and key == cache_key:
                return cached_deltas

        deltas = recompute_profile_deltas(qmc, data, deltaname, ds)
        self.remember_deltas(data, deltaname, deltas)
        return deltas

    def _deltas_key(self, data: dict, deltaname: str, ds: int) -> tuple:
        qmc = self.aw.qmc
        # CHARGE and DROP bound the series; a saved milestone edit moves them in place.
        ti = normalize_timeindex(list(data.get('timeindex') or []))
        return (deltaname, qmc.mode, qmc.curvefilter,
                bool(qmc.interpolateDropsflag), bool(qmc.optimalSmoothing), ds,
                ti[RoastingPhase.CHARGE], ti[RoastingPhase.DROP])

    def remember_deltas(self, data: dict, deltaname: str, deltas) -> None:
        """Hand evaldeltas a series already computed for ``data`` the same way —
        the load worker's — so the sheet does not smooth the roast a second time."""
        ds = ror_span_samples(self.aw.qmc, data, deltaname)
        self._deltas_cache.append((data, self._deltas_key(data, deltaname, ds), deltas))
        del self._deltas_cache[:-5]
