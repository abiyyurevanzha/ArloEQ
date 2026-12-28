"""Windows 11 System Tray icon and quick-control menu for ArloEQ."""

from __future__ import annotations

from typing import Sequence

from PySide6.QtCore import Signal
from PySide6.QtGui import QAction, QActionGroup, QIcon
from PySide6.QtWidgets import QMenu, QSystemTrayIcon, QWidget

from core.constants import (
    APP_NAME,
    LOGO_ICO_PATH,
    LOGO_PNG_PATH,
    TRAY_SVG_PATH,
)


def _load_tray_icon() -> QIcon:
    """Load high-contrast tray icon with graceful fallback chain."""
    for path in (TRAY_SVG_PATH, LOGO_ICO_PATH, LOGO_PNG_PATH):
        if path.exists():
            icon = QIcon(str(path))
            if not icon.isNull():
                return icon
    return QIcon()


class ArloTrayIcon(QSystemTrayIcon):
    """System tray icon offering Show/Hide, Auto-EQ toggle, quick presets, Dry-Run, and Exit."""

    show_requested = Signal()
    toggle_auto_eq_requested = Signal(bool)
    toggle_surround_requested = Signal(bool)
    preset_selected = Signal(str)
    toggle_dry_run_requested = Signal(bool)
    exit_requested = Signal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(_load_tray_icon(), parent)
        self.setToolTip(f"{APP_NAME} — Adaptive Equalizer")

        self._menu = QMenu(parent)
        self._show_action = QAction("Show / Hide ArloEQ", self._menu)
        self._show_action.triggered.connect(self.show_requested.emit)
        self._menu.addAction(self._show_action)

        self._menu.addSeparator()

        self._auto_eq_action = QAction("Auto-EQ Enabled", self._menu)
        self._auto_eq_action.setCheckable(True)
        self._auto_eq_action.triggered.connect(self.toggle_auto_eq_requested.emit)
        self._menu.addAction(self._auto_eq_action)

        self._surround_action = QAction("Surround Sound", self._menu)
        self._surround_action.setCheckable(True)
        self._surround_action.triggered.connect(self.toggle_surround_requested.emit)
        self._menu.addAction(self._surround_action)

        self._dry_run_action = QAction("Dry-Run Mode", self._menu)
        self._dry_run_action.setCheckable(True)
        self._dry_run_action.triggered.connect(self.toggle_dry_run_requested.emit)
        self._menu.addAction(self._dry_run_action)

        self._preset_menu = self._menu.addMenu("Quick Preset")
        self._preset_group = QActionGroup(self._preset_menu)
        self._preset_group.setExclusive(True)
        self._preset_actions: dict[str, QAction] = {}

        self._menu.addSeparator()

        self._exit_action = QAction("Exit ArloEQ", self._menu)
        self._exit_action.triggered.connect(self.exit_requested.emit)
        self._menu.addAction(self._exit_action)

        self.setContextMenu(self._menu)
        self.activated.connect(self._on_activated)

    def _on_activated(self, reason: QSystemTrayIcon.ActivationReason) -> None:
        if reason in (
            QSystemTrayIcon.ActivationReason.Trigger,
            QSystemTrayIcon.ActivationReason.DoubleClick,
        ):
            self.show_requested.emit()

    def set_presets(self, preset_names: Sequence[str], active_name: str) -> None:
        """Populate the Quick Preset submenu and check the active preset."""
        self._preset_menu.clear()
        for act in list(self._preset_actions.values()):
            self._preset_group.removeAction(act)
        self._preset_actions.clear()

        for name in preset_names:
            action = QAction(name, self._preset_menu)
            action.setCheckable(True)
            action.setChecked(name == active_name)
            action.triggered.connect(lambda checked, p=name: checked and self.preset_selected.emit(p))
            self._preset_group.addAction(action)
            self._preset_menu.addAction(action)
            self._preset_actions[name] = action

    def update_state(
        self,
        auto_eq_enabled: bool,
        dry_run: bool,
        active_preset: str,
        mode_label: str = "",
        surround_enabled: bool = False,
    ) -> None:
        """Synchronize tray menu checkboxes and tooltip with current engine state."""
        self._auto_eq_action.blockSignals(True)
        self._auto_eq_action.setChecked(auto_eq_enabled)
        self._auto_eq_action.blockSignals(False)

        self._surround_action.blockSignals(True)
        self._surround_action.setChecked(surround_enabled)
        self._surround_action.blockSignals(False)

        self._dry_run_action.blockSignals(True)
        self._dry_run_action.setChecked(dry_run)
        self._dry_run_action.blockSignals(False)

        for name, action in self._preset_actions.items():
            action.blockSignals(True)
            action.setChecked(name == active_preset)
            action.blockSignals(False)

        state_bits = [APP_NAME]
        if mode_label:
            state_bits.append(mode_label)
        if surround_enabled:
            state_bits.append("Surround")
        if dry_run:
            state_bits.append("Dry-Run")
        self.setToolTip(" | ".join(state_bits))
