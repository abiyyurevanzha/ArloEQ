"""Main dark-mode PySide6 desktop window and profile dialogs for ArloEQ."""

from __future__ import annotations

import logging
import subprocess
from pathlib import Path
from typing import Sequence

from PySide6.QtCore import Qt, QSize, QTimer
from PySide6.QtGui import QCloseEvent, QIcon, QPixmap
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFileDialog,
    QFormLayout,
    QFrame,
    QGridLayout,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMainWindow,
    QMessageBox,
    QPlainTextEdit,
    QPushButton,
    QSlider,
    QSystemTrayIcon,
    QTableWidget,
    QTableWidgetItem,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from core.apo_diagnostics import APODiagnostics, check_apo_health
from core.apo_writer import APOWriter, format_apo_profile
from core.audio_capture import AudioCaptureWorker
from core.constants import (
    APP_NAME,
    COLOR_ACCENT_BLUE,
    COLOR_ACCENT_TEAL,
    COLOR_BG,
    COLOR_BORDER,
    COLOR_CARD,
    COLOR_CARD_ALT,
    COLOR_TEXT,
    COLOR_TEXT_MUTED,
    COLOR_WARNING,
    DEFAULT_APO_PROFILE_PATH,
    DEFAULT_PRESET_NAME,
    FREQ_LABELS,
    GAIN_MAX_DB,
    GAIN_MIN_DB,
    LOGO_ICO_PATH,
    LOGO_PNG_PATH,
    LOGO_SVG_PATH,
    NUM_BANDS,
    ActiveMode,
    AppConfig,
    EQFormat,
    EQUpdate,
    MediaInfo,
    OperationMode,
    SpectrumFrame,
    WriteResult,
)
from core.eq_engine import EQEngine
from core.media_detector import MediaDetectorWorker
from core.profile_manager import ProfileManager
from ui.spectrum_widget import SpectrumWidget
from ui.tray_icon import ArloTrayIcon

logger = logging.getLogger(__name__)

DARK_STYLESHEET = f"""
QWidget {{
    background-color: {COLOR_BG};
    color: {COLOR_TEXT};
    font-family: "Segoe UI", sans-serif;
    font-size: 13px;
}}
QMainWindow, QDialog {{
    background-color: {COLOR_BG};
}}
QFrame#Card {{
    background-color: {COLOR_CARD};
    border: 1px solid {COLOR_BORDER};
    border-radius: 12px;
}}
QFrame#HeaderCard {{
    background-color: {COLOR_CARD};
    border: 1px solid {COLOR_BORDER};
    border-radius: 12px;
}}
QFrame#BannerWarning {{
    background-color: #2B2111;
    border: 1px solid {COLOR_WARNING};
    border-radius: 8px;
}}
QLabel {{
    background-color: transparent;
}}
QLabel#BrandTitle {{
    font-size: 19px;
    font-weight: 700;
    color: {COLOR_TEXT};
}}
QLabel#MediaLabel {{
    font-size: 13px;
    color: {COLOR_TEXT_MUTED};
}}
QLabel#SectionTitle {{
    font-size: 12px;
    font-weight: 700;
    color: {COLOR_TEXT_MUTED};
    letter-spacing: 0.6px;
}}
QLabel#GainValue {{
    font-size: 11px;
    font-weight: 600;
    color: #93C5FD;
}}
QLabel#FreqLabel {{
    font-size: 11px;
    font-weight: 600;
    color: {COLOR_TEXT_MUTED};
}}
QLabel#PreampPill {{
    background-color: {COLOR_CARD_ALT};
    border: 1px solid {COLOR_BORDER};
    border-radius: 8px;
    padding: 5px 12px;
    font-weight: 600;
    color: #6EE7B7;
}}
QTabWidget::pane {{
    border: none;
    background-color: transparent;
}}
QTabBar::tab {{
    background-color: {COLOR_CARD};
    color: {COLOR_TEXT_MUTED};
    border: 1px solid {COLOR_BORDER};
    border-radius: 8px;
    padding: 7px 18px;
    margin-right: 6px;
    font-weight: 600;
}}
QTabBar::tab:selected {{
    background-color: {COLOR_ACCENT_BLUE};
    color: #FFFFFF;
    border-color: {COLOR_ACCENT_BLUE};
}}
QTabBar::tab:hover:!selected {{
    border-color: #475569;
    color: {COLOR_TEXT};
}}
QPushButton {{
    background-color: {COLOR_CARD_ALT};
    color: {COLOR_TEXT};
    border: 1px solid {COLOR_BORDER};
    border-radius: 8px;
    padding: 7px 14px;
    font-weight: 600;
}}
QPushButton:hover {{
    background-color: #252A33;
    border-color: #475569;
}}
QPushButton#PrimaryBtn {{
    background-color: {COLOR_ACCENT_BLUE};
    border-color: {COLOR_ACCENT_BLUE};
    color: #FFFFFF;
}}
QPushButton#PrimaryBtn:hover {{
    background-color: #2563EB;
}}
QPushButton#AutoToggle {{
    background-color: #27303D;
    border: 1px solid #3B4656;
    border-radius: 16px;
    padding: 6px 16px;
    font-weight: 700;
    color: {COLOR_TEXT_MUTED};
}}
QPushButton#AutoToggle:checked {{
    background-color: {COLOR_ACCENT_TEAL};
    border-color: {COLOR_ACCENT_TEAL};
    color: #062119;
}}
QComboBox, QLineEdit, QDoubleSpinBox, QPlainTextEdit {{
    background-color: {COLOR_CARD_ALT};
    color: {COLOR_TEXT};
    border: 1px solid {COLOR_BORDER};
    border-radius: 8px;
    padding: 6px 10px;
}}
QComboBox:focus, QLineEdit:focus, QDoubleSpinBox:focus {{
    border-color: {COLOR_ACCENT_BLUE};
}}
QComboBox::drop-down {{
    border: none;
    width: 24px;
}}
QComboBox QAbstractItemView {{
    background-color: {COLOR_CARD};
    color: {COLOR_TEXT};
    border: 1px solid {COLOR_BORDER};
    selection-background-color: {COLOR_ACCENT_BLUE};
}}
QSlider::groove:vertical {{
    width: 6px;
    background: #272D37;
    border-radius: 3px;
}}
QSlider::sub-page:vertical {{
    background: #272D37;
    border-radius: 3px;
}}
QSlider::add-page:vertical {{
    background: qlineargradient(x1:0, y1:1, x2:0, y2:0,
        stop:0 {COLOR_ACCENT_BLUE}, stop:1 {COLOR_ACCENT_TEAL});
    border-radius: 3px;
}}
QSlider::handle:vertical {{
    background: #F8FAFC;
    border: 2px solid {COLOR_ACCENT_BLUE};
    height: 14px;
    width: 14px;
    margin: 0 -6px;
    border-radius: 8px;
}}
QSlider::groove:horizontal {{
    height: 6px;
    background: #272D37;
    border-radius: 3px;
}}
QSlider::sub-page:horizontal {{
    background: qlineargradient(x1:0, y1:0, x2:1, y2:0,
        stop:0 {COLOR_ACCENT_BLUE}, stop:1 {COLOR_ACCENT_TEAL});
    border-radius: 3px;
}}
QSlider::handle:horizontal {{
    background: #F8FAFC;
    border: 2px solid {COLOR_ACCENT_TEAL};
    width: 14px;
    height: 14px;
    margin: -5px 0;
    border-radius: 8px;
}}
QCheckBox {{
    spacing: 8px;
    background-color: transparent;
}}
QCheckBox::indicator {{
    width: 18px;
    height: 18px;
    border-radius: 5px;
    border: 1px solid #475569;
    background-color: {COLOR_CARD_ALT};
}}
QCheckBox::indicator:checked {{
    background-color: {COLOR_ACCENT_BLUE};
    border-color: {COLOR_ACCENT_BLUE};
}}
QTableWidget {{
    background-color: {COLOR_CARD_ALT};
    border: 1px solid {COLOR_BORDER};
    border-radius: 8px;
    gridline-color: {COLOR_BORDER};
}}
QHeaderView::section {{
    background-color: {COLOR_CARD};
    color: {COLOR_TEXT_MUTED};
    padding: 6px;
    border: none;
    border-bottom: 1px solid {COLOR_BORDER};
    font-weight: 600;
}}
"""


def load_brand_icon() -> QIcon:
    """Load the best available ArloEQ icon asset."""
    for candidate in (LOGO_ICO_PATH, LOGO_PNG_PATH, LOGO_SVG_PATH):
        if candidate.exists():
            icon = QIcon(str(candidate))
            if not icon.isNull():
                return icon
    return QIcon()


class SaveSongProfileDialog(QDialog):
    """Modal dialog to save current 10-band EQ curve as a matched song/artist profile."""

    def __init__(
        self,
        media: MediaInfo,
        gains_db: Sequence[float],
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Save Current as Song Profile")
        self.setMinimumWidth(420)
        self.setStyleSheet(DARK_STYLESHEET)

        layout = QVBoxLayout(self)
        form = QFormLayout()
        form.setSpacing(10)

        self.title_edit = QLineEdit(media.title)
        self.title_edit.setPlaceholderText("e.g., Blinding Lights")
        self.artist_edit = QLineEdit(media.artist)
        self.artist_edit.setPlaceholderText("e.g., The Weeknd")
        self.keywords_edit = QLineEdit()
        self.keywords_edit.setPlaceholderText("Optional comma-separated keywords (e.g., remix, live)")

        form.addRow("Song Title:", self.title_edit)
        form.addRow("Artist:", self.artist_edit)
        form.addRow("Keywords:", self.keywords_edit)
        layout.addLayout(form)

        preview_text = "  |  ".join(f"{lbl}: {g:+.1f}" for lbl, g in zip(FREQ_LABELS, gains_db))
        preview_lbl = QLabel(f"Curve (dB): {preview_text}")
        preview_lbl.setWordWrap(True)
        preview_lbl.setStyleSheet(f"color: {COLOR_TEXT_MUTED}; font-size: 11px; padding: 6px 0;")
        layout.addWidget(preview_lbl)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self._validate_and_accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def _validate_and_accept(self) -> None:
        if not (
            self.title_edit.text().strip()
            or self.artist_edit.text().strip()
            or self.keywords_edit.text().strip()
        ):
            QMessageBox.warning(self, APP_NAME, "Enter at least a song title, artist, or keyword.")
            return
        self.accept()

    def values(self) -> tuple[str, str, list[str]]:
        keywords = [k.strip() for k in self.keywords_edit.text().split(",") if k.strip()]
        return self.title_edit.text().strip(), self.artist_edit.text().strip(), keywords


class ManageSongProfilesDialog(QDialog):
    """Manager dialog to inspect, preview, apply, and delete saved SMTC song profiles."""

    def __init__(self, profile_manager: ProfileManager, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._pm = profile_manager
        self.applied_gains: list[float] | None = None
        self.applied_label: str = ""
        self.setWindowTitle("Saved Song Profiles")
        self.resize(760, 380)
        self.setStyleSheet(DARK_STYLESHEET)

        layout = QVBoxLayout(self)
        self._table = QTableWidget(0, 5)
        self._table.setHorizontalHeaderLabels(["Title", "Artist", "Keywords", "Curve (dB)", "Updated"])
        self._table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeMode.Stretch)
        self._table.setSelectionBehavior(QTableWidget.SelectionBehavior.SelectRows)
        self._table.setSelectionMode(QTableWidget.SelectionMode.SingleSelection)
        self._table.setEditTriggers(QTableWidget.EditTrigger.NoEditTriggers)
        layout.addWidget(self._table)

        btn_row = QHBoxLayout()
        self._apply_btn = QPushButton("Apply Now")
        self._apply_btn.setObjectName("PrimaryBtn")
        self._apply_btn.clicked.connect(self._apply_selected)
        self._delete_btn = QPushButton("Delete Selected")
        self._delete_btn.clicked.connect(self._delete_selected)
        close_btn = QPushButton("Close")
        close_btn.clicked.connect(self.accept)
        btn_row.addWidget(self._apply_btn)
        btn_row.addWidget(self._delete_btn)
        btn_row.addStretch()
        btn_row.addWidget(close_btn)
        layout.addLayout(btn_row)

        self._profiles = []
        self._reload()

    def _reload(self) -> None:
        self._profiles = self._pm.list_song_profiles()
        self._table.setRowCount(len(self._profiles))
        for row, prof in enumerate(self._profiles):
            curve_text = " ".join(f"{g:+.1f}" for g in prof.gains_db)
            self._table.setItem(row, 0, QTableWidgetItem(prof.title))
            self._table.setItem(row, 1, QTableWidgetItem(prof.artist))
            self._table.setItem(row, 2, QTableWidgetItem(", ".join(prof.keywords)))
            self._table.setItem(row, 3, QTableWidgetItem(curve_text))
            self._table.setItem(row, 4, QTableWidgetItem(prof.updated_at))

    def _apply_selected(self) -> None:
        row = self._table.currentRow()
        if row < 0 or row >= len(self._profiles):
            return
        prof = self._profiles[row]
        self.applied_gains = list(prof.gains_db)
        self.applied_label = prof.title or prof.artist or ", ".join(prof.keywords)
        self.accept()

    def _delete_selected(self) -> None:
        row = self._table.currentRow()
        if row < 0 or row >= len(self._profiles):
            return
        self._pm.delete_song_profile(self._profiles[row].id)
        self._reload()


class MainWindow(QMainWindow):
    """Primary ArloEQ dark-mode desktop window orchestrating audio, SMTC, engine, and APO."""

    def __init__(
        self,
        profile_manager: ProfileManager | None = None,
        start_workers: bool = True,
    ) -> None:
        super().__init__()
        self.profile_manager = profile_manager or ProfileManager()
        self.config: AppConfig = self.profile_manager.get_config()
        self.apo_writer = APOWriter()
        self._is_shutting_down = False
        self._last_media = MediaInfo()
        self._last_diagnostics: APODiagnostics | None = None

        # Debounce timers prevent excessive SSD fsync calls during rapid slider drags.
        self._config_save_timer = QTimer(self)
        self._config_save_timer.setSingleShot(True)
        self._config_save_timer.setInterval(250)
        self._config_save_timer.timeout.connect(self._flush_config_save)

        self._apo_write_timer = QTimer(self)
        self._apo_write_timer.setSingleShot(True)
        self._apo_write_timer.setInterval(40)
        self._apo_write_timer.timeout.connect(self._flush_pending_apo_write)

        presets = self.profile_manager.list_presets()
        active_preset = self.profile_manager.get_preset(self.config.active_preset)
        if active_preset is None:
            active_preset = presets[0]
            self.config.active_preset = active_preset.name

        self.engine = EQEngine(
            config=self.config,
            target_preset_name=active_preset.name,
            target_curve=active_preset.gains_db,
        )

        self.setWindowTitle(f"{APP_NAME} — Adaptive Equalizer")
        self.setWindowIcon(load_brand_icon())
        self.resize(1000, 745)
        self.setMinimumSize(880, 660)
        self.setStyleSheet(DARK_STYLESHEET)

        self._eq_sliders: list[QSlider] = []
        self._gain_labels: list[QLabel] = []

        self._build_ui()
        self._setup_tray()
        self._sync_preset_dropdown()
        self._sync_controls_from_config()

        initial_state = self.engine.get_state()
        self._apply_eq_update_to_ui(initial_state)
        self._commit_apo(initial_state)

        self.audio_worker = AudioCaptureWorker(
            silence_threshold_dbfs=self.config.silence_threshold_dbfs
        )
        self.audio_worker.spectrum_ready.connect(self._on_spectrum_frame)
        self.audio_worker.device_status.connect(self._on_audio_status)
        self.audio_worker.error_occurred.connect(lambda msg: logger.debug("Audio worker: %s", msg))

        self.media_worker = MediaDetectorWorker(
            poll_interval_sec=self.config.smtc_poll_interval_sec
        )
        self.media_worker.media_changed.connect(self._on_media_changed)
        self.media_worker.status_message.connect(self._on_smtc_status)

        if start_workers:
            self.audio_worker.start()
            self.media_worker.start()
            self._run_apo_health_check(show_dialog=False)

    # ---- UI construction ----

    def _build_ui(self) -> None:
        central = QWidget()
        self.setCentralWidget(central)
        root = QVBoxLayout(central)
        root.setContentsMargins(16, 14, 16, 12)
        root.setSpacing(12)

        root.addWidget(self._build_header_card())

        # Warning banner for PermissionError or Equalizer APO hook diagnostics
        self._perm_banner = QFrame()
        self._perm_banner.setObjectName("BannerWarning")
        banner_layout = QHBoxLayout(self._perm_banner)
        banner_layout.setContentsMargins(12, 6, 12, 6)
        self._perm_banner_label = QLabel("")
        self._perm_banner_label.setWordWrap(True)
        self._perm_banner_label.setStyleSheet(f"color: {COLOR_WARNING}; font-weight: 600;")
        self._open_selector_btn = QPushButton("Open Device Selector")
        self._open_selector_btn.setVisible(False)
        self._open_selector_btn.clicked.connect(self._on_open_device_selector)
        dismiss_btn = QPushButton("Dismiss")
        dismiss_btn.setMaximumWidth(86)
        dismiss_btn.clicked.connect(lambda: self._perm_banner.setVisible(False))
        banner_layout.addWidget(self._perm_banner_label, 1)
        banner_layout.addWidget(self._open_selector_btn)
        banner_layout.addWidget(dismiss_btn)
        self._perm_banner.setVisible(False)
        root.addWidget(self._perm_banner)

        self._tabs = QTabWidget()
        self._tabs.addTab(self._build_equalizer_tab(), "Equalizer")
        self._tabs.addTab(self._build_settings_tab(), "Settings")
        root.addWidget(self._tabs, 1)

        # Footer status strip
        footer = QHBoxLayout()
        footer.setContentsMargins(4, 0, 4, 0)
        self._audio_status_lbl = QLabel("Audio: Initializing...")
        self._audio_status_lbl.setStyleSheet(f"color: {COLOR_TEXT_MUTED}; font-size: 11px;")
        self._smtc_status_lbl = QLabel("SMTC: Initializing...")
        self._smtc_status_lbl.setStyleSheet(f"color: {COLOR_TEXT_MUTED}; font-size: 11px;")
        self._write_status_lbl = QLabel("APO: Ready")
        self._write_status_lbl.setStyleSheet(f"color: {COLOR_TEXT_MUTED}; font-size: 11px;")
        footer.addWidget(self._audio_status_lbl)
        footer.addStretch()
        footer.addWidget(self._smtc_status_lbl)
        footer.addStretch()
        footer.addWidget(self._write_status_lbl)
        root.addLayout(footer)

    def _build_header_card(self) -> QFrame:
        card = QFrame()
        card.setObjectName("HeaderCard")
        layout = QHBoxLayout(card)
        layout.setContentsMargins(16, 12, 16, 12)
        layout.setSpacing(14)

        # Logo pixmap
        logo_lbl = QLabel()
        logo_lbl.setFixedSize(44, 44)
        pix = self._load_header_pixmap(44)
        if not pix.isNull():
            logo_lbl.setPixmap(pix)
        layout.addWidget(logo_lbl)

        # Title + media metadata
        title_col = QVBoxLayout()
        title_col.setSpacing(2)
        brand_lbl = QLabel(APP_NAME)
        brand_lbl.setObjectName("BrandTitle")
        self._media_lbl = QLabel("No Media Detected / General Audio")
        self._media_lbl.setObjectName("MediaLabel")
        title_col.addWidget(brand_lbl)
        title_col.addWidget(self._media_lbl)
        layout.addLayout(title_col, 1)

        # Status badges
        self._mode_badge = QLabel("[Adaptive FFT]")
        self._dry_run_badge = QLabel("[Dry-Run]")
        self._set_badge_style(self._dry_run_badge, COLOR_WARNING, "#2B2111")
        layout.addWidget(self._mode_badge)
        layout.addWidget(self._dry_run_badge)

        # Primary Auto-EQ toggle button
        self._auto_eq_btn = QPushButton("Auto-EQ: ON")
        self._auto_eq_btn.setObjectName("AutoToggle")
        self._auto_eq_btn.setCheckable(True)
        self._auto_eq_btn.setChecked(self.config.auto_eq_enabled)
        self._auto_eq_btn.setMinimumWidth(124)
        self._auto_eq_btn.toggled.connect(self._on_auto_eq_toggled)
        layout.addWidget(self._auto_eq_btn)

        return card

    def _build_equalizer_tab(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 8, 0, 0)
        layout.setSpacing(12)

        # Spectrum visualizer
        self.spectrum_widget = SpectrumWidget()
        layout.addWidget(self.spectrum_widget)

        # 10-band slider card
        eq_card = QFrame()
        eq_card.setObjectName("Card")
        eq_layout = QVBoxLayout(eq_card)
        eq_layout.setContentsMargins(18, 14, 18, 14)
        eq_layout.setSpacing(10)

        top_bar = QHBoxLayout()
        sec_title = QLabel("10-BAND GRAPHIC EQUALIZER (dB)")
        sec_title.setObjectName("SectionTitle")
        self._preamp_lbl = QLabel("Preamp: -0.5 dB")
        self._preamp_lbl.setObjectName("PreampPill")
        self._save_song_btn = QPushButton("Save Current as Song Profile")
        self._save_song_btn.setObjectName("PrimaryBtn")
        self._save_song_btn.clicked.connect(self._on_save_song_profile)
        self._reset_flat_btn = QPushButton("Reset Flat (0.0 dB)")
        self._reset_flat_btn.clicked.connect(self._on_reset_flat)

        top_bar.addWidget(sec_title)
        top_bar.addSpacing(10)
        top_bar.addWidget(self._preamp_lbl)
        top_bar.addStretch()
        top_bar.addWidget(self._reset_flat_btn)
        top_bar.addWidget(self._save_song_btn)
        eq_layout.addLayout(top_bar)

        sliders_grid = QGridLayout()
        sliders_grid.setHorizontalSpacing(10)
        sliders_grid.setVerticalSpacing(6)
        self._eq_sliders.clear()
        self._gain_labels.clear()

        for idx, freq_lbl in enumerate(FREQ_LABELS):
            gain_lbl = QLabel("+0.0 dB")
            gain_lbl.setObjectName("GainValue")
            gain_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)
            gain_lbl.setMinimumWidth(56)

            slider = QSlider(Qt.Orientation.Vertical)
            slider.setRange(int(GAIN_MIN_DB * 10), int(GAIN_MAX_DB * 10))
            slider.setSingleStep(1)
            slider.setPageStep(10)
            slider.setMinimumHeight(150)
            slider.setValue(0)
            slider.valueChanged.connect(lambda val, b=idx: self._on_slider_moved(b, val))

            f_lbl = QLabel(f"{freq_lbl} Hz" if freq_lbl.isdigit() else f"{freq_lbl}Hz")
            f_lbl.setObjectName("FreqLabel")
            f_lbl.setAlignment(Qt.AlignmentFlag.AlignCenter)

            sliders_grid.addWidget(gain_lbl, 0, idx, Qt.AlignmentFlag.AlignHCenter)
            sliders_grid.addWidget(slider, 1, idx, Qt.AlignmentFlag.AlignHCenter)
            sliders_grid.addWidget(f_lbl, 2, idx, Qt.AlignmentFlag.AlignHCenter)

            self._gain_labels.append(gain_lbl)
            self._eq_sliders.append(slider)

        eq_layout.addLayout(sliders_grid)
        layout.addWidget(eq_card, 1)

        # Quick Tone & Spatial Enhancements card (Nahimic-inspired Voices, Bass, Treble, Surround, Loudness)
        fx_card = QFrame()
        fx_card.setObjectName("Card")
        fx_layout = QHBoxLayout(fx_card)
        fx_layout.setContentsMargins(16, 10, 16, 10)
        fx_layout.setSpacing(18)

        def _make_macro(label_text: str, min_val: int, max_val: int, callback) -> tuple[QVBoxLayout, QSlider, QLabel]:
            col = QVBoxLayout()
            col.setSpacing(3)
            hdr = QHBoxLayout()
            lbl = QLabel(label_text)
            lbl.setObjectName("FreqLabel")
            val_lbl = QLabel("+0.0 dB")
            val_lbl.setObjectName("GainValue")
            hdr.addWidget(lbl)
            hdr.addStretch()
            hdr.addWidget(val_lbl)
            sld = QSlider(Qt.Orientation.Horizontal)
            sld.setRange(min_val, max_val)
            sld.setMinimumWidth(115)
            sld.valueChanged.connect(callback)
            col.addLayout(hdr)
            col.addWidget(sld)
            return col, sld, val_lbl

        voices_col, self._voices_slider, self._voices_val_lbl = _make_macro(
            "Voices", -60, 120, lambda v: self._on_macro_changed("voices", v)
        )
        bass_col, self._bass_slider, self._bass_val_lbl = _make_macro(
            "Bass", -60, 120, lambda v: self._on_macro_changed("bass", v)
        )
        treble_col, self._treble_slider, self._treble_val_lbl = _make_macro(
            "Treble", -60, 120, lambda v: self._on_macro_changed("treble", v)
        )
        loud_col, self._loudness_slider, self._loudness_val_lbl = _make_macro(
            "Loudness Lift (cap 0 dB)", 0, 60, lambda v: self._on_macro_changed("loudness", v)
        )
        self._loudness_slider.setToolTip(
            "Reclaims anti-clipping preamp attenuation safely up to 0.0 dB without clipping."
        )

        fx_layout.addLayout(voices_col, 1)
        fx_layout.addLayout(bass_col, 1)
        fx_layout.addLayout(treble_col, 1)
        fx_layout.addLayout(loud_col, 1)

        self._surround_btn = QPushButton("Surround: OFF")
        self._surround_btn.setObjectName("AutoToggle")
        self._surround_btn.setCheckable(True)
        self._surround_btn.setMinimumWidth(130)
        self._surround_btn.toggled.connect(self._on_surround_toggled)
        fx_layout.addWidget(self._surround_btn, 0, Qt.AlignmentFlag.AlignVCenter)

        layout.addWidget(fx_card)

        # Controls card
        ctrl_card = QFrame()
        ctrl_card.setObjectName("Card")
        ctrl_layout = QHBoxLayout(ctrl_card)
        ctrl_layout.setContentsMargins(16, 10, 16, 10)
        ctrl_layout.setSpacing(14)

        preset_col = QVBoxLayout()
        preset_col.setSpacing(4)
        preset_lbl = QLabel("Target Curve")
        preset_lbl.setObjectName("FreqLabel")
        self._preset_combo = QComboBox()
        self._preset_combo.setMinimumWidth(190)
        self._preset_combo.currentTextChanged.connect(self._on_preset_selected)
        preset_col.addWidget(preset_lbl)
        preset_col.addWidget(self._preset_combo)
        ctrl_layout.addLayout(preset_col)

        mode_col = QVBoxLayout()
        mode_col.setSpacing(4)
        mode_lbl = QLabel("Operation Mode")
        mode_lbl.setObjectName("FreqLabel")
        self._op_mode_combo = QComboBox()
        self._op_mode_combo.addItem("Hybrid (SMTC + FFT)", OperationMode.HYBRID.value)
        self._op_mode_combo.addItem("Always Adaptive (FFT)", OperationMode.ALWAYS_ADAPTIVE.value)
        self._op_mode_combo.currentIndexChanged.connect(self._on_operation_mode_changed)
        mode_col.addWidget(mode_lbl)
        mode_col.addWidget(self._op_mode_combo)
        ctrl_layout.addLayout(mode_col)

        alpha_col = QVBoxLayout()
        alpha_col.setSpacing(4)
        alpha_header = QHBoxLayout()
        alpha_title = QLabel("Smoothing / Responsiveness (EMA α)")
        alpha_title.setObjectName("FreqLabel")
        self._alpha_val_lbl = QLabel(f"{self.config.ema_alpha:.2f}")
        self._alpha_val_lbl.setObjectName("GainValue")
        alpha_header.addWidget(alpha_title)
        alpha_header.addStretch()
        alpha_header.addWidget(self._alpha_val_lbl)
        self._alpha_slider = QSlider(Qt.Orientation.Horizontal)
        self._alpha_slider.setRange(5, 80)  # 0.05 .. 0.80
        self._alpha_slider.setMinimumWidth(170)
        self._alpha_slider.valueChanged.connect(self._on_ema_alpha_changed)
        alpha_col.addLayout(alpha_header)
        alpha_col.addWidget(self._alpha_slider)
        ctrl_layout.addLayout(alpha_col, 1)

        manage_btn = QPushButton("Manage Profiles")
        manage_btn.clicked.connect(self._on_manage_profiles)
        ctrl_layout.addWidget(manage_btn, 0, Qt.AlignmentFlag.AlignBottom)

        layout.addWidget(ctrl_card)
        return page

    def _build_settings_tab(self) -> QWidget:
        page = QWidget()
        layout = QVBoxLayout(page)
        layout.setContentsMargins(0, 8, 0, 0)
        layout.setSpacing(12)

        apo_card = QFrame()
        apo_card.setObjectName("Card")
        apo_layout = QVBoxLayout(apo_card)
        apo_layout.setContentsMargins(16, 14, 16, 14)
        apo_layout.setSpacing(10)

        apo_title = QLabel("EQUALIZER APO INTEGRATION")
        apo_title.setObjectName("SectionTitle")
        apo_layout.addWidget(apo_title)

        path_row = QHBoxLayout()
        self._apo_path_edit = QLineEdit(self.config.apo_profile_path)
        self._apo_path_edit.editingFinished.connect(self._on_settings_changed)
        browse_btn = QPushButton("Browse...")
        browse_btn.clicked.connect(self._on_browse_apo_path)
        test_btn = QPushButton("Test Write")
        test_btn.clicked.connect(self._on_test_apo_write)
        health_btn = QPushButton("Check APO Health")
        health_btn.clicked.connect(lambda: self._run_apo_health_check(show_dialog=True))
        path_row.addWidget(self._apo_path_edit, 1)
        path_row.addWidget(browse_btn)
        path_row.addWidget(test_btn)
        path_row.addWidget(health_btn)
        apo_layout.addLayout(path_row)

        opts_row = QHBoxLayout()
        opts_row.setSpacing(20)
        fmt_lbl = QLabel("Output Format:")
        self._format_combo = QComboBox()
        self._format_combo.addItem("GraphicEQ (10-band)", EQFormat.GRAPHIC.value)
        self._format_combo.addItem("Parametric PEQ", EQFormat.PARAMETRIC.value)
        self._format_combo.currentIndexChanged.connect(self._on_settings_changed)
        self._dry_run_chk = QCheckBox("Dry-Run Mode (simulate without writing file)")
        self._dry_run_chk.toggled.connect(self._on_dry_run_toggled)
        self._tray_chk = QCheckBox("Minimize to System Tray on Close")
        self._tray_chk.toggled.connect(self._on_settings_changed)

        opts_row.addWidget(fmt_lbl)
        opts_row.addWidget(self._format_combo)
        opts_row.addSpacing(12)
        opts_row.addWidget(self._dry_run_chk)
        opts_row.addStretch()
        opts_row.addWidget(self._tray_chk)
        apo_layout.addLayout(opts_row)

        layout.addWidget(apo_card)

        # Advanced DSP card
        dsp_card = QFrame()
        dsp_card.setObjectName("Card")
        dsp_layout = QGridLayout(dsp_card)
        dsp_layout.setContentsMargins(16, 14, 16, 14)
        dsp_layout.setHorizontalSpacing(18)
        dsp_layout.setVerticalSpacing(10)

        dsp_title = QLabel("ADAPTIVE DSP PARAMETERS")
        dsp_title.setObjectName("SectionTitle")
        dsp_layout.addWidget(dsp_title, 0, 0, 1, 6)

        self._damping_spin = QDoubleSpinBox()
        self._damping_spin.setRange(0.10, 0.80)
        self._damping_spin.setSingleStep(0.05)
        self._damping_spin.setDecimals(2)
        self._damping_spin.valueChanged.connect(self._on_settings_changed)

        self._hysteresis_spin = QDoubleSpinBox()
        self._hysteresis_spin.setRange(0.10, 2.00)
        self._hysteresis_spin.setSingleStep(0.10)
        self._hysteresis_spin.setDecimals(2)
        self._hysteresis_spin.setSuffix(" dB")
        self._hysteresis_spin.valueChanged.connect(self._on_settings_changed)

        self._silence_spin = QDoubleSpinBox()
        self._silence_spin.setRange(-90.0, -25.0)
        self._silence_spin.setSingleStep(1.0)
        self._silence_spin.setDecimals(1)
        self._silence_spin.setSuffix(" dBFS")
        self._silence_spin.valueChanged.connect(self._on_settings_changed)

        self._q_factor_spin = QDoubleSpinBox()
        self._q_factor_spin.setRange(0.50, 4.00)
        self._q_factor_spin.setSingleStep(0.05)
        self._q_factor_spin.setDecimals(2)
        self._q_factor_spin.valueChanged.connect(self._on_settings_changed)

        self._smtc_poll_spin = QDoubleSpinBox()
        self._smtc_poll_spin.setRange(0.50, 5.00)
        self._smtc_poll_spin.setSingleStep(0.25)
        self._smtc_poll_spin.setDecimals(2)
        self._smtc_poll_spin.setSuffix(" s")
        self._smtc_poll_spin.valueChanged.connect(self._on_settings_changed)

        dsp_layout.addWidget(QLabel("Damping Factor:"), 1, 0)
        dsp_layout.addWidget(self._damping_spin, 1, 1)
        dsp_layout.addWidget(QLabel("Hysteresis Deadband:"), 1, 2)
        dsp_layout.addWidget(self._hysteresis_spin, 1, 3)
        dsp_layout.addWidget(QLabel("Silence Gate:"), 1, 4)
        dsp_layout.addWidget(self._silence_spin, 1, 5)

        dsp_layout.addWidget(QLabel("PEQ Q-Factor:"), 2, 0)
        dsp_layout.addWidget(self._q_factor_spin, 2, 1)
        dsp_layout.addWidget(QLabel("SMTC Poll Interval:"), 2, 2)
        dsp_layout.addWidget(self._smtc_poll_spin, 2, 3)

        reset_defaults_btn = QPushButton("Restore Default Settings")
        reset_defaults_btn.clicked.connect(self._on_restore_defaults)
        dsp_layout.addWidget(reset_defaults_btn, 2, 4, 1, 2, Qt.AlignmentFlag.AlignRight)

        layout.addWidget(dsp_card)

        # Live Equalizer APO Preview
        preview_card = QFrame()
        preview_card.setObjectName("Card")
        preview_layout = QVBoxLayout(preview_card)
        preview_layout.setContentsMargins(16, 12, 16, 12)
        preview_layout.setSpacing(6)
        preview_title = QLabel("LIVE EQUALIZER APO OUTPUT PREVIEW")
        preview_title.setObjectName("SectionTitle")
        self._apo_preview = QPlainTextEdit()
        self._apo_preview.setReadOnly(True)
        self._apo_preview.setMinimumHeight(130)
        self._apo_preview.setStyleSheet(
            f'font-family: "Consolas", "Cascadia Mono", monospace; font-size: 12px; color: #A7F3D0;'
        )
        preview_layout.addWidget(preview_title)
        preview_layout.addWidget(self._apo_preview)
        layout.addWidget(preview_card, 1)

        return page

    def _setup_tray(self) -> None:
        self.tray_icon = ArloTrayIcon(self)
        self.tray_icon.show_requested.connect(self.toggle_visibility)
        self.tray_icon.toggle_auto_eq_requested.connect(self._on_auto_eq_toggled)
        self.tray_icon.toggle_surround_requested.connect(self._on_surround_toggled)
        self.tray_icon.preset_selected.connect(self._on_preset_selected)
        self.tray_icon.toggle_dry_run_requested.connect(self._on_dry_run_toggled)
        self.tray_icon.exit_requested.connect(self._on_tray_exit)

        if QSystemTrayIcon.isSystemTrayAvailable():
            self.tray_icon.show()

    @staticmethod
    def _load_header_pixmap(size: int) -> QPixmap:
        for path in (LOGO_PNG_PATH, LOGO_ICO_PATH, LOGO_SVG_PATH):
            if path.exists():
                icon = QIcon(str(path))
                if not icon.isNull():
                    return icon.pixmap(QSize(size, size))
        return QPixmap()

    @staticmethod
    def _set_badge_style(label: QLabel, text_color: str, bg_color: str) -> None:
        label.setStyleSheet(
            f"background-color: {bg_color}; color: {text_color}; "
            f"border: 1px solid {text_color}; border-radius: 10px; "
            f"padding: 3px 10px; font-size: 11px; font-weight: 700;"
        )

    def _sync_preset_dropdown(self) -> None:
        presets = [p.name for p in self.profile_manager.list_presets()]
        self._preset_combo.blockSignals(True)
        self._preset_combo.clear()
        self._preset_combo.addItems(presets)
        idx = self._preset_combo.findText(self.config.active_preset)
        self._preset_combo.setCurrentIndex(idx if idx >= 0 else 0)
        self._preset_combo.blockSignals(False)
        self.tray_icon.set_presets(presets, self.config.active_preset)

    def _sync_controls_from_config(self) -> None:
        self._auto_eq_btn.blockSignals(True)
        self._auto_eq_btn.setChecked(self.config.auto_eq_enabled)
        self._auto_eq_btn.setText("Auto-EQ: ON" if self.config.auto_eq_enabled else "Auto-EQ: OFF")
        self._auto_eq_btn.blockSignals(False)

        self._op_mode_combo.blockSignals(True)
        op_idx = self._op_mode_combo.findData(self.config.operation_mode)
        self._op_mode_combo.setCurrentIndex(max(0, op_idx))
        self._op_mode_combo.blockSignals(False)

        self._alpha_slider.blockSignals(True)
        self._alpha_slider.setValue(int(round(self.config.ema_alpha * 100)))
        self._alpha_slider.blockSignals(False)
        self._alpha_val_lbl.setText(f"{self.config.ema_alpha:.2f}")

        self._apo_path_edit.blockSignals(True)
        self._apo_path_edit.setText(self.config.apo_profile_path)
        self._apo_path_edit.blockSignals(False)

        self._format_combo.blockSignals(True)
        fmt_idx = self._format_combo.findData(self.config.eq_format)
        self._format_combo.setCurrentIndex(max(0, fmt_idx))
        self._format_combo.blockSignals(False)

        self._dry_run_chk.blockSignals(True)
        self._dry_run_chk.setChecked(self.config.dry_run)
        self._dry_run_chk.blockSignals(False)
        self._dry_run_badge.setVisible(self.config.dry_run)

        self._tray_chk.blockSignals(True)
        self._tray_chk.setChecked(self.config.minimize_to_tray)
        self._tray_chk.blockSignals(False)

        self._damping_spin.blockSignals(True)
        self._damping_spin.setValue(self.config.damping_factor)
        self._damping_spin.blockSignals(False)

        self._hysteresis_spin.blockSignals(True)
        self._hysteresis_spin.setValue(self.config.hysteresis_db)
        self._hysteresis_spin.blockSignals(False)

        self._silence_spin.blockSignals(True)
        self._silence_spin.setValue(self.config.silence_threshold_dbfs)
        self._silence_spin.blockSignals(False)

        self._q_factor_spin.blockSignals(True)
        self._q_factor_spin.setValue(self.config.q_factor)
        self._q_factor_spin.setEnabled(self.config.eq_format == EQFormat.PARAMETRIC.value)
        self._q_factor_spin.blockSignals(False)

        self._smtc_poll_spin.blockSignals(True)
        self._smtc_poll_spin.setValue(self.config.smtc_poll_interval_sec)
        self._smtc_poll_spin.blockSignals(False)

        self._voices_slider.blockSignals(True)
        self._voices_slider.setValue(int(round(self.config.voices_boost_db * 10)))
        self._voices_slider.blockSignals(False)
        self._voices_val_lbl.setText(f"{self.config.voices_boost_db:+.1f} dB")

        self._bass_slider.blockSignals(True)
        self._bass_slider.setValue(int(round(self.config.bass_boost_db * 10)))
        self._bass_slider.blockSignals(False)
        self._bass_val_lbl.setText(f"{self.config.bass_boost_db:+.1f} dB")

        self._treble_slider.blockSignals(True)
        self._treble_slider.setValue(int(round(self.config.treble_boost_db * 10)))
        self._treble_slider.blockSignals(False)
        self._treble_val_lbl.setText(f"{self.config.treble_boost_db:+.1f} dB")

        self._loudness_slider.blockSignals(True)
        self._loudness_slider.setValue(int(round(self.config.loudness_boost_db * 10)))
        self._loudness_slider.blockSignals(False)
        self._loudness_val_lbl.setText(f"+{self.config.loudness_boost_db:.1f} dB")

        self._surround_btn.blockSignals(True)
        self._surround_btn.setChecked(self.config.surround_enabled)
        self._surround_btn.setText("Surround: ON" if self.config.surround_enabled else "Surround: OFF")
        self._surround_btn.blockSignals(False)

    # ---- Worker signal handlers ----

    def _on_spectrum_frame(self, frame: SpectrumFrame) -> None:
        update = self.engine.process_spectrum(frame)
        self.spectrum_widget.update_data(
            band_dbfs=frame.band_dbfs,
            eq_gains=update.gains_db,
            rms_dbfs=frame.rms_dbfs,
            is_silent=frame.is_silent,
        )
        self._apply_eq_update_to_ui(update)
        if update.should_write:
            self._commit_apo(update)

    def _on_media_changed(self, media: MediaInfo) -> None:
        self._last_media = media
        status_suffix = f"  ({media.status.value})" if media.has_media else ""
        self._media_lbl.setText(f"{media.display_text}{status_suffix}")

        matched = self.profile_manager.match_song_profile(media.title, media.artist)
        update = self.engine.process_media(media, matched)
        self._apply_eq_update_to_ui(update)
        if update.should_write:
            self._commit_apo(update)

    def _on_audio_status(self, message: str) -> None:
        self._audio_status_lbl.setText(message)

    def _on_smtc_status(self, message: str) -> None:
        self._smtc_status_lbl.setText(message)

    # ---- UI interaction handlers ----

    def _on_auto_eq_toggled(self, enabled: bool) -> None:
        self.config.auto_eq_enabled = bool(enabled)
        self._auto_eq_btn.blockSignals(True)
        self._auto_eq_btn.setChecked(enabled)
        self._auto_eq_btn.setText("Auto-EQ: ON" if enabled else "Auto-EQ: OFF")
        self._auto_eq_btn.blockSignals(False)

        update = self.engine.set_auto_eq(enabled)
        if enabled:
            matched = self.profile_manager.match_song_profile(
                self._last_media.title, self._last_media.artist
            )
            update = self.engine.process_media(self._last_media, matched)
        self._apply_eq_update_to_ui(update)
        if update.should_write:
            self._commit_apo(update)
        self.profile_manager.save_config(self.config)

    def _schedule_config_save(self) -> None:
        """Debounce config.json writes to prevent excessive disk fsyncs during slider drags."""
        self._config_save_timer.start()

    def _flush_config_save(self) -> None:
        try:
            self.profile_manager.save_config(self.config)
        except Exception as exc:
            logger.debug("Config save failed: %s", exc)

    def _schedule_apo_write(self) -> None:
        """Coalesce rapid slider ticks before atomically writing Equalizer APO."""
        self._apo_write_timer.start()

    def _flush_pending_apo_write(self) -> None:
        self._commit_apo(self.engine.get_state())

    def _on_slider_moved(self, band_index: int, raw_value: int) -> None:
        gains = self.engine.get_effective_gains()
        gains[band_index] = round(raw_value / 10.0, 1)
        self._gain_labels[band_index].setText(f"{gains[band_index]:+.1f} dB")

        # Moving an individual 10-band slider commits the exact displayed curve and clears macros.
        self.config.voices_boost_db = 0.0
        self.config.bass_boost_db = 0.0
        self.config.treble_boost_db = 0.0
        self.config.auto_eq_enabled = False
        self.engine.update_config(self.config)

        update = self.engine.set_manual_gains(gains, force_write=True)
        self._sync_controls_from_config()
        self.spectrum_widget.set_eq_gains(update.gains_db)
        self._apply_eq_update_to_ui(update)
        self._schedule_apo_write()
        self._schedule_config_save()

    def _on_macro_changed(self, kind: str, raw_value: int) -> None:
        val = round(raw_value / 10.0, 1)
        if kind == "voices":
            self.config.voices_boost_db = val
            self._voices_val_lbl.setText(f"{val:+.1f} dB")
        elif kind == "bass":
            self.config.bass_boost_db = val
            self._bass_val_lbl.setText(f"{val:+.1f} dB")
        elif kind == "treble":
            self.config.treble_boost_db = val
            self._treble_val_lbl.setText(f"{val:+.1f} dB")
        elif kind == "loudness":
            self.config.loudness_boost_db = val
            self._loudness_val_lbl.setText(f"+{val:.1f} dB")
        self.config = self.config.validated()
        self.engine.update_config(self.config)
        update = self.engine.get_state()
        self._apply_eq_update_to_ui(update)
        self._schedule_apo_write()
        self._schedule_config_save()

    def _on_surround_toggled(self, enabled: bool) -> None:
        self.config.surround_enabled = bool(enabled)
        self._surround_btn.blockSignals(True)
        self._surround_btn.setChecked(enabled)
        self._surround_btn.setText("Surround: ON" if enabled else "Surround: OFF")
        self._surround_btn.blockSignals(False)
        self.engine.update_config(self.config)
        self.profile_manager.save_config(self.config)
        update = self.engine.get_state()
        self._apply_eq_update_to_ui(update)
        self._commit_apo(update)

    def _on_preset_selected(self, name: str) -> None:
        if not name:
            return
        preset = self.profile_manager.get_preset(name)
        if preset is None:
            return
        self.config.active_preset = preset.name
        self.profile_manager.save_config(self.config)

        update = self.engine.set_target_preset(preset.name, preset.gains_db, apply_now=True)
        self._preset_combo.blockSignals(True)
        idx = self._preset_combo.findText(preset.name)
        if idx >= 0:
            self._preset_combo.setCurrentIndex(idx)
        self._preset_combo.blockSignals(False)

        self._apply_eq_update_to_ui(update)
        self._commit_apo(update)

    def _on_operation_mode_changed(self) -> None:
        mode = self._op_mode_combo.currentData()
        if mode:
            self.config.operation_mode = str(mode)
            self.engine.update_config(self.config)
            self.profile_manager.save_config(self.config)
            matched = self.profile_manager.match_song_profile(
                self._last_media.title, self._last_media.artist
            )
            update = self.engine.process_media(self._last_media, matched)
            self._apply_eq_update_to_ui(update)
            if update.should_write:
                self._commit_apo(update)

    def _on_ema_alpha_changed(self, value: int) -> None:
        alpha = round(value / 100.0, 2)
        self.config.ema_alpha = alpha
        self._alpha_val_lbl.setText(f"{alpha:.2f}")
        self.engine.update_config(self.config)
        self._schedule_config_save()

    def _on_reset_flat(self) -> None:
        self.config.auto_eq_enabled = False
        self.config.voices_boost_db = 0.0
        self.config.bass_boost_db = 0.0
        self.config.treble_boost_db = 0.0
        self.config.loudness_boost_db = 0.0
        self.config.surround_enabled = False
        self.engine.update_config(self.config)
        update = self.engine.reset_flat()
        self._sync_controls_from_config()
        self.spectrum_widget.set_eq_gains(update.gains_db)
        self._apply_eq_update_to_ui(update)
        self._commit_apo(update)
        self.profile_manager.save_config(self.config)

    def _on_save_song_profile(self) -> None:
        gains = self.engine.get_effective_gains()
        dialog = SaveSongProfileDialog(self._last_media, gains, self)
        if dialog.exec() == QDialog.DialogCode.Accepted:
            title, artist, keywords = dialog.values()
            saved = self.profile_manager.save_song_profile(
                title=title,
                artist=artist,
                gains_db=gains,
                keywords=keywords,
            )
            self._write_status_lbl.setText(f"Saved profile: {saved.title or saved.artist}")
            if self.config.auto_eq_enabled and self.config.operation_mode == OperationMode.HYBRID.value:
                matched = self.profile_manager.match_song_profile(
                    self._last_media.title, self._last_media.artist
                )
                update = self.engine.process_media(self._last_media, matched)
                self._apply_eq_update_to_ui(update)

    def _on_manage_profiles(self) -> None:
        dialog = ManageSongProfilesDialog(self.profile_manager, self)
        dialog.exec()
        if dialog.applied_gains is not None:
            self.config.voices_boost_db = 0.0
            self.config.bass_boost_db = 0.0
            self.config.treble_boost_db = 0.0
            self.config.auto_eq_enabled = False
            self.engine.update_config(self.config)
            update = self.engine.set_manual_gains(dialog.applied_gains, force_write=True)
            self._sync_controls_from_config()
            self._apply_eq_update_to_ui(update)
            self._commit_apo(update)
            self._write_status_lbl.setText(f"Applied profile: {dialog.applied_label}")
            self.profile_manager.save_config(self.config)
            return
        matched = self.profile_manager.match_song_profile(
            self._last_media.title, self._last_media.artist
        )
        update = self.engine.process_media(self._last_media, matched)
        self._apply_eq_update_to_ui(update)

    def _on_dry_run_toggled(self, checked: bool) -> None:
        self.config.dry_run = bool(checked)
        if not checked:
            self._perm_banner.setVisible(False)
        self._sync_controls_from_config()
        self.profile_manager.save_config(self.config)
        self._commit_apo(self.engine.get_state())

    def _on_settings_changed(self) -> None:
        path_text = self._apo_path_edit.text().strip() or DEFAULT_APO_PROFILE_PATH
        self.config.apo_profile_path = path_text
        self.config.eq_format = str(self._format_combo.currentData() or EQFormat.GRAPHIC.value)
        self.config.minimize_to_tray = self._tray_chk.isChecked()
        self.config.damping_factor = round(self._damping_spin.value(), 2)
        self.config.hysteresis_db = round(self._hysteresis_spin.value(), 2)
        self.config.silence_threshold_dbfs = round(self._silence_spin.value(), 1)
        self.config.q_factor = round(self._q_factor_spin.value(), 2)
        self.config.smtc_poll_interval_sec = round(self._smtc_poll_spin.value(), 2)
        self.config = self.config.validated()

        self._q_factor_spin.setEnabled(self.config.eq_format == EQFormat.PARAMETRIC.value)
        self.engine.update_config(self.config)
        self.audio_worker.set_silence_threshold(self.config.silence_threshold_dbfs)
        self.media_worker.set_poll_interval(self.config.smtc_poll_interval_sec)
        self._schedule_config_save()
        self._commit_apo(self.engine.get_state())

    def _on_browse_apo_path(self) -> None:
        current = Path(self._apo_path_edit.text().strip() or DEFAULT_APO_PROFILE_PATH)
        start_dir = str(current.parent if current.parent.exists() else Path.home())
        selected, _ = QFileDialog.getSaveFileName(
            self,
            "Select Equalizer APO Profile File",
            str(Path(start_dir) / current.name),
            "Text Files (*.txt);;All Files (*.*)",
        )
        if selected:
            self._apo_path_edit.setText(selected)
            self._on_settings_changed()

    def _on_test_apo_write(self) -> None:
        target = self._apo_path_edit.text().strip() or DEFAULT_APO_PROFILE_PATH
        ok, msg = APOWriter.test_write_access(target)
        if ok:
            QMessageBox.information(self, APP_NAME, msg)
        else:
            QMessageBox.warning(self, APP_NAME, msg)

    def _run_apo_health_check(self, show_dialog: bool = False) -> APODiagnostics:
        diag = check_apo_health(self.config.apo_profile_path)
        self._last_diagnostics = diag
        if not diag.healthy:
            summary = " | ".join(diag.issues)
            self._perm_banner_label.setText(summary)
            self._open_selector_btn.setVisible(bool(diag.device_selector_path))
            self._perm_banner.setVisible(True)
            if show_dialog:
                QMessageBox.warning(self, f"{APP_NAME} — APO Health", "\n\n".join(diag.issues))
        else:
            self._open_selector_btn.setVisible(False)
            self._perm_banner.setVisible(False)
            if show_dialog:
                devices = ", ".join(diag.hooked_active_devices) or "OK"
                QMessageBox.information(
                    self,
                    f"{APP_NAME} — APO Health",
                    f"Equalizer APO is configured and hooked on:\n{devices}",
                )
        return diag

    def _on_open_device_selector(self) -> None:
        selector = (
            self._last_diagnostics.device_selector_path
            if self._last_diagnostics
            else ""
        )
        if selector and Path(selector).exists():
            try:
                subprocess.Popen([selector])
            except OSError as exc:
                QMessageBox.warning(
                    self,
                    APP_NAME,
                    f"Could not launch DeviceSelector.exe automatically ({exc}).\n"
                    f"Run it manually as Administrator:\n{selector}",
                )

    def _on_restore_defaults(self) -> None:
        defaults = AppConfig()
        defaults.active_preset = DEFAULT_PRESET_NAME
        self.config = defaults
        self.profile_manager.save_config(self.config)
        self.engine.update_config(self.config)
        self.audio_worker.set_silence_threshold(self.config.silence_threshold_dbfs)
        self.media_worker.set_poll_interval(self.config.smtc_poll_interval_sec)
        self._sync_controls_from_config()
        self._on_preset_selected(DEFAULT_PRESET_NAME)

    # ---- Applying state & writing APO ----

    def _apply_eq_update_to_ui(self, update: EQUpdate) -> None:
        for idx, (slider, label) in enumerate(zip(self._eq_sliders, self._gain_labels)):
            gain = update.gains_db[idx]
            slider.blockSignals(True)
            slider.setValue(int(round(gain * 10)))
            slider.blockSignals(False)
            label.setText(f"{gain:+.1f} dB")

        self._preamp_lbl.setText(f"Preamp: {update.preamp_db:.1f} dB")
        self.spectrum_widget.set_eq_gains(update.gains_db)

        if update.active_mode == ActiveMode.MATCHED_PROFILE:
            self._mode_badge.setText("[Matched Profile]")
            self._set_badge_style(self._mode_badge, "#6EE7B7", "#0C2920")
        elif update.active_mode == ActiveMode.ADAPTIVE_FFT:
            suffix = " • Gate" if update.is_frozen else ""
            self._mode_badge.setText(f"[Adaptive FFT{suffix}]")
            self._set_badge_style(self._mode_badge, "#93C5FD", "#11223A")
        else:
            self._mode_badge.setText("[Manual]")
            self._set_badge_style(self._mode_badge, "#E2E8F0", "#252A33")

        self._dry_run_badge.setVisible(self.config.dry_run)
        self.tray_icon.update_state(
            auto_eq_enabled=self.config.auto_eq_enabled,
            dry_run=self.config.dry_run,
            active_preset=self.config.active_preset,
            mode_label=update.active_mode.value,
            surround_enabled=self.config.surround_enabled,
        )

        # Keep live preview fresh even when hysteresis skips disk writes.
        preview_content = format_apo_profile(
            gains=update.gains_db,
            eq_format=self.config.eq_format,
            q_factor=self.config.q_factor,
            mode_label=update.active_mode.value,
            preset_label=update.matched_profile_name or update.target_preset_name,
            surround_enabled=self.config.surround_enabled,
            loudness_boost_db=self.config.loudness_boost_db,
        )
        if self._apo_preview.toPlainText() != preview_content:
            vbar = self._apo_preview.verticalScrollBar()
            prev_scroll = vbar.value()
            self._apo_preview.setPlainText(preview_content)
            vbar.setValue(prev_scroll)

    def _commit_apo(self, update: EQUpdate) -> WriteResult:
        preset_label = update.matched_profile_name or update.target_preset_name
        result = self.apo_writer.write(
            path=self.config.apo_profile_path,
            gains=update.gains_db,
            eq_format=self.config.eq_format,
            q_factor=self.config.q_factor,
            dry_run=self.config.dry_run,
            mode_label=update.active_mode.value,
            preset_label=preset_label,
            surround_enabled=self.config.surround_enabled,
            loudness_boost_db=self.config.loudness_boost_db,
        )
        if result.success:
            self.engine.mark_written(update.gains_db)
            self._write_status_lbl.setText(result.message)
        else:
            self._write_status_lbl.setText(result.message)
            if result.permission_error:
                self.config.dry_run = True
                self._sync_controls_from_config()
                self._perm_banner_label.setText(result.message)
                self._open_selector_btn.setVisible(False)
                self._perm_banner.setVisible(True)
                self.tray_icon.update_state(
                    auto_eq_enabled=self.config.auto_eq_enabled,
                    dry_run=True,
                    active_preset=self.config.active_preset,
                    mode_label=update.active_mode.value,
                    surround_enabled=self.config.surround_enabled,
                )
        return result

    # ---- Window / tray lifecycle ----

    def toggle_visibility(self) -> None:
        if self.isVisible() and not self.isMinimized():
            self.hide()
        else:
            self.restore_from_tray()

    def restore_from_tray(self) -> None:
        self.showNormal()
        self.raise_()
        self.activateWindow()

    def _on_tray_exit(self) -> None:
        self._is_shutting_down = True
        self.shutdown()
        self.close()
        from PySide6.QtWidgets import QApplication

        app = QApplication.instance()
        if app is not None:
            app.quit()

    def closeEvent(self, event: QCloseEvent) -> None:  # noqa: N802
        if (
            not self._is_shutting_down
            and self.config.minimize_to_tray
            and QSystemTrayIcon.isSystemTrayAvailable()
        ):
            event.ignore()
            self.hide()
            return
        self.shutdown()
        event.accept()

    def shutdown(self) -> None:
        """Gracefully stop background workers, persist config, and hide system tray icon."""
        if getattr(self, "_shutdown_done", False):
            return
        self._shutdown_done = True
        self._is_shutting_down = True

        try:
            self._config_save_timer.stop()
            self._apo_write_timer.stop()
            self.profile_manager.save_config(self.config)
        except Exception as exc:
            logger.debug("Config save during shutdown failed: %s", exc)

        for worker in (self.audio_worker, self.media_worker):
            try:
                worker.stop()
                if worker.isRunning():
                    worker.wait(2000)
            except Exception as exc:
                logger.debug("Worker stop error: %s", exc)

        try:
            self.tray_icon.hide()
        except Exception:
            pass
