"""Main application window: header, three tabs, status bar."""
from __future__ import annotations

import logging
import os
import subprocess
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QStatusBar,
    QTabWidget,
    QVBoxLayout,
    QWidget,
)

from vm_tool.config import Config, load_config
from vm_tool.nas import mount as nas_mount
from vm_tool.ui.widgets.disk_gauge import DiskGauge
from vm_tool.ui.widgets.nas_indicator import NasIndicator
from vm_tool.ui.restore_tab import RestoreTab
from vm_tool.ui.backup_tab import BackupTab
from vm_tool.ui.maintenance_tab import MaintenanceTab
from vm_tool.ui.settings_dialog import SettingsDialog

log = logging.getLogger(__name__)


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("vm-tool")
        self.resize(900, 650)

        self.config: Config = load_config()
        self._libvirt_conn = self._open_libvirt()

        header = QWidget()
        header_layout = QHBoxLayout(header)
        header_layout.setContentsMargins(0, 0, 0, 0)
        header_layout.addWidget(QLabel("<h2>vm-tool</h2>"))
        header_layout.addStretch()
        self.nas_indicator = NasIndicator()
        header_layout.addWidget(self.nas_indicator)
        settings_btn = QPushButton("⚙ Paramètres")
        settings_btn.clicked.connect(self._open_settings)
        header_layout.addWidget(settings_btn)

        self.tabs = QTabWidget()
        self.restore_tab = RestoreTab(self)
        self.backup_tab = BackupTab(self)
        self.maintenance_tab = MaintenanceTab(self)
        self.tabs.addTab(self.restore_tab, "Restauration")
        self.tabs.addTab(self.backup_tab, "Sauvegarde")
        self.tabs.addTab(self.maintenance_tab, "Maintenance")

        central = QWidget()
        central_layout = QVBoxLayout(central)
        central_layout.addWidget(header)
        central_layout.addWidget(self.tabs)
        self.setCentralWidget(central)

        self.tabs.currentChanged.connect(lambda _i: self._refresh_nas_status())

        sb = QStatusBar()
        self.disk_gauge = DiskGauge(
            path="/", warning_pct=self.config.advanced.disk_warning_threshold_pct
        )
        sb.addWidget(self.disk_gauge, 1)
        logs_btn = QPushButton("Voir les logs")
        logs_btn.clicked.connect(self._open_logs)
        sb.addPermanentWidget(logs_btn)
        self.setStatusBar(sb)

        self._refresh_nas_status()

    # ----- helpers -----

    def _open_libvirt(self):
        try:
            import libvirt
        except ImportError:
            log.warning("python-libvirt not available; running without libvirt")
            return None
        try:
            return libvirt.open("qemu:///system")
        except libvirt.libvirtError:
            log.exception("libvirt.open failed")
            return None

    def _open_settings(self) -> None:
        dlg = SettingsDialog(self.config, self)
        if dlg.exec():
            self.config = dlg.result_config
            self._refresh_nas_status()

    def _open_logs(self) -> None:
        state = os.environ.get("XDG_STATE_HOME") or str(Path.home() / ".local" / "state")
        path = Path(state) / "vm-tool" / "vm-tool.log"
        subprocess.Popen(["xdg-open", str(path)])

    def _refresh_nas_status(self) -> None:
        c = self.config.nas
        if c.username and nas_mount.is_mounted(c.server, c.masters_share, c.username):
            self.nas_indicator.set_connected()
        else:
            self.nas_indicator.set_disconnected()

    # ----- public API for tabs -----

    def libvirt_conn(self):
        return self._libvirt_conn
