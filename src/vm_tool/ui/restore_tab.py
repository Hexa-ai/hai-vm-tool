"""Restore tab: NAS → local /var/lib/libvirt/images."""
from __future__ import annotations

import logging
import os
import shutil
from datetime import datetime
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QButtonGroup,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QRadioButton,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from vm_tool.libvirt_ctrl.domains import lookup_domain
from vm_tool.libvirt_ctrl.helper import HelperError, call_helper
from vm_tool.libvirt_ctrl.images import IMAGES_DIR
from vm_tool.libvirt_ctrl import virt_manager as vm_integration
from vm_tool.nas import listing as nas_listing
from vm_tool.nas import mount as nas_mount
from vm_tool.naming import is_valid_vm_name, sanitize_vm_name
from vm_tool.ui.progress_dialog import ProgressDialog
from vm_tool.workers.copy import CopyWorker

log = logging.getLogger(__name__)


class RestoreTab(QWidget):
    def __init__(self, main_window, parent=None):
        super().__init__(parent)
        self._main = main_window
        self._build_ui()
        self.refresh_listing()

    def _build_ui(self) -> None:
        # Source
        src_box = QGroupBox("Source NAS")
        self.radio_masters = QRadioButton("Masters (commun)")
        self.radio_perso = QRadioButton("Mes VM personnelles")
        self.radio_masters.setChecked(True)
        src_group = QButtonGroup(self)
        src_group.addButton(self.radio_masters)
        src_group.addButton(self.radio_perso)
        self.radio_masters.toggled.connect(self.refresh_listing)

        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["Nom", "Taille", "Modifié"])
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.table.itemSelectionChanged.connect(self._on_selection_changed)

        refresh_btn = QPushButton("Rafraîchir")
        refresh_btn.clicked.connect(self.refresh_listing)

        src_layout = QVBoxLayout(src_box)
        row = QHBoxLayout()
        row.addWidget(self.radio_masters)
        row.addWidget(self.radio_perso)
        row.addStretch()
        row.addWidget(refresh_btn)
        src_layout.addLayout(row)
        src_layout.addWidget(self.table)

        # Destination
        dst_box = QGroupBox("Destination")
        self.name_edit = QLineEdit()
        self.name_edit.textChanged.connect(self._on_name_changed)
        self.space_label = QLabel()
        dform = QFormLayout(dst_box)
        dform.addRow("Nom de la VM :", self.name_edit)
        dform.addRow(self.space_label)

        # Config VM (hybride)
        self.cfg_box = QGroupBox("Configuration VM")
        self.cfg_info = QLabel()
        self.ram_spin = QSpinBox()
        self.ram_spin.setRange(1024, 65536)
        self.ram_spin.setSingleStep(512)
        self.ram_spin.setSuffix(" Mo")
        self.cpu_spin = QSpinBox()
        self.cpu_spin.setRange(1, 32)
        cfg_form = QFormLayout(self.cfg_box)
        cfg_form.addRow(self.cfg_info)
        cfg_form.addRow("RAM :", self.ram_spin)
        cfg_form.addRow("CPU :", self.cpu_spin)

        # Actions
        self.restore_btn = QPushButton("Restaurer ▶")
        self.restore_btn.setEnabled(False)
        self.restore_btn.clicked.connect(self._on_restore)
        actions = QHBoxLayout()
        actions.addStretch()
        actions.addWidget(self.restore_btn)

        root = QVBoxLayout(self)
        root.addWidget(src_box, 1)
        root.addWidget(dst_box)
        root.addWidget(self.cfg_box)
        root.addLayout(actions)

    # ----- listing -----

    def _current_mount_dir(self) -> str | None:
        cfg = self._main.config.nas
        if not cfg.username:
            return None
        if self.radio_masters.isChecked():
            share = cfg.masters_share
        else:
            share = cfg.personal_folder
        if not share:
            return None
        if not nas_mount.is_mounted(cfg.server, share, cfg.username):
            return None
        return nas_mount.mount_point_path(cfg.server, share, cfg.username)

    def refresh_listing(self) -> None:
        self.table.setRowCount(0)
        mount = self._current_mount_dir()
        if not mount:
            self.table.setRowCount(1)
            self.table.setItem(0, 0, QTableWidgetItem("NAS non monté — ouvrir Paramètres"))
            self.table.item(0, 0).setFlags(Qt.ItemIsEnabled)
            return
        for entry in nas_listing.list_qcow2_files(mount):
            row = self.table.rowCount()
            self.table.insertRow(row)
            self.table.setItem(row, 0, QTableWidgetItem(entry.name))
            gb = entry.size / (1024 ** 3)
            self.table.setItem(row, 1, QTableWidgetItem(f"{gb:.1f} Go"))
            ts = datetime.fromtimestamp(entry.mtime).strftime("%Y-%m-%d")
            self.table.setItem(row, 2, QTableWidgetItem(ts))
            # stash path on the first cell
            self.table.item(row, 0).setData(Qt.UserRole, entry.path)
            self.table.item(row, 0).setData(Qt.UserRole + 1, entry.size)

    # ----- selection handling -----

    def _on_selection_changed(self) -> None:
        row = self.table.currentRow()
        if row < 0:
            return
        name_item = self.table.item(row, 0)
        if name_item is None:
            return
        self.name_edit.setText(sanitize_vm_name(name_item.text()))

    def _on_name_changed(self) -> None:
        name = self.name_edit.text().strip()
        valid = is_valid_vm_name(name)
        # Space check
        size = self._selected_size()
        if size:
            usage = shutil.disk_usage(os.path.dirname(IMAGES_DIR))
            need_gb = size / (1024 ** 3)
            free_gb = usage.free / (1024 ** 3)
            ok = usage.free >= size
            icon = "✓" if ok else "⚠"
            self.space_label.setText(
                f"{icon} Requis : {need_gb:.1f} Go — Dispo : {free_gb:.1f} Go"
            )
        else:
            self.space_label.setText("")

        # Hybrid config
        conn = self._main.libvirt_conn()
        existing = None
        if conn and valid:
            existing = lookup_domain(conn, name)
        if existing:
            self.cfg_info.setText(
                "ℹ La VM existe déjà dans libvirt. Le disque actuel sera remplacé."
            )
            self.ram_spin.setEnabled(False)
            self.cpu_spin.setEnabled(False)
        else:
            self.cfg_info.setText(
                "ℹ Aucune définition libvirt — la VM sera créée avec les paramètres ci-dessous."
            )
            self.ram_spin.setEnabled(True)
            self.cpu_spin.setEnabled(True)
            self.ram_spin.setValue(self._main.config.vm_defaults.ram_mb)
            self.cpu_spin.setValue(self._main.config.vm_defaults.cpu_cores)

        size_ok = bool(size) and (shutil.disk_usage(os.path.dirname(IMAGES_DIR)).free >= size)
        self.restore_btn.setEnabled(valid and bool(size) and size_ok)

    def _selected_size(self) -> int:
        row = self.table.currentRow()
        if row < 0:
            return 0
        item = self.table.item(row, 0)
        if item is None:
            return 0
        return int(item.data(Qt.UserRole + 1) or 0)

    def _selected_path(self) -> str:
        row = self.table.currentRow()
        item = self.table.item(row, 0)
        return str(item.data(Qt.UserRole))

    # ----- restore action -----

    def _on_restore(self) -> None:
        name = self.name_edit.text().strip()
        src = self._selected_path()
        staging_dir = Path(os.path.expanduser(self._main.config.advanced.staging_dir))
        staging_dir.mkdir(parents=True, exist_ok=True)
        staged = staging_dir / f"{name}.qcow2"

        # Overwrite check
        final_path = f"{IMAGES_DIR}/{name}.qcow2"
        if os.path.exists(final_path):
            btn = QMessageBox.question(
                self,
                "Fichier existant",
                f"{final_path} existe déjà. Écraser ?",
                QMessageBox.Yes | QMessageBox.No,
            )
            if btn != QMessageBox.Yes:
                return

        self._dlg = ProgressDialog("Restauration", self)
        self._worker = CopyWorker(src, str(staged), self)
        self._worker.progress.connect(self._dlg.set_progress)
        self._worker.finished_ok.connect(lambda: self._on_copy_done(str(staged), name))
        self._worker.failed.connect(self._on_copy_failed)
        self._dlg.cancel_button().clicked.connect(self._worker.cancel)
        self._worker.start()
        self._dlg.exec()

    def _on_copy_done(self, staged: str, name: str) -> None:
        self._dlg.close()
        try:
            call_helper("move-to-images", staged, f"{name}.qcow2")
        except HelperError as e:
            QMessageBox.warning(
                self,
                "Annulé" if e.cancelled else "Échec",
                str(e),
            )
            return

        conn = self._main.libvirt_conn()
        existing = lookup_domain(conn, name) if conn else None
        if existing:
            QMessageBox.information(
                self,
                "Terminé",
                f"VM {name} prête. Ouvrir Virt-Manager pour démarrer.",
            )
        else:
            try:
                vm_integration.define_vm_via_virt_install(
                    name=name,
                    disk_path=f"{IMAGES_DIR}/{name}.qcow2",
                    ram_mb=self.ram_spin.value(),
                    cpu_cores=self.cpu_spin.value(),
                )
                QMessageBox.information(
                    self,
                    "Terminé",
                    f"VM {name} définie. Ouvrir Virt-Manager pour démarrer.",
                )
            except Exception as e:
                log.exception("virt-install failed; falling back to wizard")
                QMessageBox.warning(
                    self,
                    "Assistant manuel",
                    f"virt-install a échoué ({e}). Ouverture de l'assistant Virt-Manager.",
                )
                vm_integration.open_virt_manager_wizard(
                    disk_path=f"{IMAGES_DIR}/{name}.qcow2",
                    ram_mb=self.ram_spin.value(),
                    cpu_cores=self.cpu_spin.value(),
                )
        self.refresh_listing()

    def _on_copy_failed(self, message: str) -> None:
        self._dlg.close()
        QMessageBox.warning(self, "Copie échouée", message)
