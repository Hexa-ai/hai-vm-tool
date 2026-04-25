"""Backup tab: local → NAS (via staging copy)."""
from __future__ import annotations

import logging
import os
import shutil
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QButtonGroup,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QRadioButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from vm_tool.libvirt_ctrl.domains import list_all_domains
from vm_tool.libvirt_ctrl.helper import HelperError, call_helper
from vm_tool.nas import listing as nas_listing
from vm_tool.nas import mount as nas_mount
from vm_tool.naming import next_version_filename
from vm_tool.ui.progress_dialog import ProgressDialog
from vm_tool.workers.copy import CopyWorker

log = logging.getLogger(__name__)


class BackupTab(QWidget):
    def __init__(self, main_window, parent=None):
        super().__init__(parent)
        self._main = main_window
        self._build_ui()
        self.refresh_listing()

    def _build_ui(self) -> None:
        vms_box = QGroupBox("VM à sauvegarder")
        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["Nom", "État", "Taille"])
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.table.itemSelectionChanged.connect(self._on_selection_changed)
        refresh = QPushButton("Rafraîchir")
        refresh.clicked.connect(self.refresh_listing)
        warn = QLabel("⚠ Les VM démarrées ne peuvent pas être sauvegardées.")

        v = QVBoxLayout(vms_box)
        v.addWidget(self.table)
        h = QHBoxLayout()
        h.addWidget(warn)
        h.addStretch()
        h.addWidget(refresh)
        v.addLayout(h)

        dst_box = QGroupBox("Destination NAS")
        self.radio_masters = QRadioButton("Masters (commun)")
        self.radio_perso = QRadioButton("Mes VM personnelles")
        self.radio_perso.setChecked(True)  # default safer
        grp = QButtonGroup(self)
        grp.addButton(self.radio_masters)
        grp.addButton(self.radio_perso)
        self.radio_masters.toggled.connect(self._refresh_name_suggestion)
        self.filename_edit = QLineEdit()
        self.filename_edit.textChanged.connect(self._on_filename_changed)
        self.overwrite_label = QLabel()
        self.status_label = QLabel()
        self.status_label.setStyleSheet("color: #c44;")

        dform = QFormLayout(dst_box)
        row = QHBoxLayout()
        row.addWidget(self.radio_masters)
        row.addWidget(self.radio_perso)
        row.addStretch()
        dform.addRow(row)
        dform.addRow("Nom du fichier :", self.filename_edit)
        dform.addRow(self.overwrite_label)
        dform.addRow(self.status_label)

        self.backup_btn = QPushButton("Sauvegarder ▶")
        self.backup_btn.setEnabled(False)
        self.backup_btn.clicked.connect(self._on_backup)

        actions = QHBoxLayout()
        actions.addStretch()
        actions.addWidget(self.backup_btn)

        root = QVBoxLayout(self)
        root.addWidget(vms_box, 1)
        root.addWidget(dst_box)
        root.addLayout(actions)

    # ----- listing -----

    def refresh_listing(self) -> None:
        self.table.setRowCount(0)
        conn = self._main.libvirt_conn()
        if not conn:
            return
        for info in list_all_domains(conn):
            if not info.primary_disk:
                continue
            row = self.table.rowCount()
            self.table.insertRow(row)
            name_item = QTableWidgetItem(info.name)
            state_item = QTableWidgetItem("⏵ Démarrée" if info.is_running else "● Arrêtée")
            try:
                size = os.path.getsize(info.primary_disk)
                size_str = f"{size / (1024 ** 3):.1f} Go"
            except OSError:
                size = 0
                size_str = "?"
            size_item = QTableWidgetItem(size_str)
            if info.is_running:
                for it in (name_item, state_item, size_item):
                    it.setFlags(Qt.ItemIsEnabled)
                    it.setToolTip("Éteindre la VM avant de la sauvegarder")
            name_item.setData(Qt.UserRole, info.primary_disk)
            name_item.setData(Qt.UserRole + 1, size)
            name_item.setData(Qt.UserRole + 2, info.name)
            self.table.setItem(row, 0, name_item)
            self.table.setItem(row, 1, state_item)
            self.table.setItem(row, 2, size_item)

    # ----- selection -----

    def _on_selection_changed(self) -> None:
        self._refresh_name_suggestion()
        self._refresh_validity()

    def _selected_vm_name(self) -> str | None:
        row = self.table.currentRow()
        if row < 0:
            return None
        item = self.table.item(row, 0)
        if item is None or not (item.flags() & Qt.ItemIsSelectable):
            return None
        return item.data(Qt.UserRole + 2)

    def _selected_disk_path(self) -> str | None:
        row = self.table.currentRow()
        if row < 0:
            return None
        item = self.table.item(row, 0)
        return item.data(Qt.UserRole) if item else None

    def _selected_size(self) -> int:
        row = self.table.currentRow()
        if row < 0:
            return 0
        item = self.table.item(row, 0)
        return int(item.data(Qt.UserRole + 1) or 0) if item else 0

    def _current_nas_mount(self) -> str | None:
        cfg = self._main.config.nas
        if not cfg.username:
            return None
        share = cfg.masters_share if self.radio_masters.isChecked() else cfg.personal_folder
        if not share or not nas_mount.is_mounted(cfg.server, share, cfg.username):
            return None
        return nas_mount.mount_point_path(cfg.server, share, cfg.username)

    def _refresh_name_suggestion(self) -> None:
        vm_name = self._selected_vm_name()
        mount = self._current_nas_mount()
        if not vm_name:
            self.filename_edit.clear()
            return
        existing = [e.name for e in nas_listing.list_qcow2_files(mount)] if mount else []
        self.filename_edit.setText(next_version_filename(vm_name, existing))

    def _on_filename_changed(self) -> None:
        self._refresh_validity()
        mount = self._current_nas_mount()
        name = self.filename_edit.text().strip()
        if mount and name and os.path.exists(os.path.join(mount, name)):
            self.overwrite_label.setText(f"⚠ {name} existe déjà sur le NAS — sera écrasé.")
        else:
            self.overwrite_label.setText("")

    def _refresh_validity(self) -> None:
        vm_name = self._selected_vm_name()
        size = self._selected_size()
        name = self.filename_edit.text().strip()
        mount = self._current_nas_mount()

        reason = self._first_blocker(vm_name, size, name, mount)
        self.status_label.setText(reason or "")
        self.backup_btn.setEnabled(reason is None)

    def _first_blocker(self, vm_name, size, name, mount) -> str | None:
        if not vm_name:
            return "Sélectionne une VM arrêtée dans la liste."
        if not name.endswith(".qcow2"):
            return "Le nom de fichier doit se terminer par .qcow2."
        if not mount:
            cfg = self._main.config.nas
            target = "Masters" if self.radio_masters.isChecked() else "Perso"
            share = cfg.masters_share if self.radio_masters.isChecked() else cfg.personal_folder
            if not share:
                return f"Partage {target} non renseigné dans Paramètres."
            return f"Partage {target} ({share}) non monté — ouvre Paramètres et clique « Tester la connexion »."
        staging = os.path.expanduser(self._main.config.advanced.staging_dir)
        os.makedirs(staging, exist_ok=True)
        try:
            free_staging = shutil.disk_usage(staging).free
        except OSError:
            free_staging = size  # let it through; failure will surface at copy time
        if free_staging < size:
            need = size / (1024 ** 3)
            free = free_staging / (1024 ** 3)
            return f"Espace staging insuffisant ({free:.1f} Go libres, {need:.1f} Go nécessaires)."
        # GVFS often reports unreliable stats; skip NAS-side capacity check.
        return None

    # ----- action -----

    def _on_backup(self) -> None:
        vm_name = self._selected_vm_name()
        src_disk = self._selected_disk_path()
        if not vm_name or not src_disk:
            return
        staging = Path(os.path.expanduser(self._main.config.advanced.staging_dir))
        staged = staging / os.path.basename(src_disk)
        # Step 1: helper copy from images to staging (owned by user)
        try:
            call_helper("copy-from-images", os.path.basename(src_disk), str(staged))
        except HelperError as e:
            QMessageBox.warning(self, "Annulé" if e.cancelled else "Échec", str(e))
            return

        # Step 2: QThread copy staged -> NAS
        mount = self._current_nas_mount()
        dst = os.path.join(mount, self.filename_edit.text().strip())
        # Overwrite confirmation
        if os.path.exists(dst):
            btn = QMessageBox.question(
                self,
                "Écraser ?",
                f"{os.path.basename(dst)} existe déjà sur le NAS (modifié le "
                f"{os.path.getmtime(dst):.0f}). Écraser ?",
                QMessageBox.Yes | QMessageBox.No,
            )
            if btn != QMessageBox.Yes:
                staged.unlink(missing_ok=True)
                return

        self._dlg = ProgressDialog("Sauvegarde vers NAS", self)
        self._worker = CopyWorker(str(staged), dst, self)
        self._worker.progress.connect(self._dlg.set_progress)
        self._worker.finished_ok.connect(lambda: self._on_done(staged))
        self._worker.failed.connect(lambda msg: self._on_fail(msg, staged))
        self._dlg.cancel_button().clicked.connect(self._worker.cancel)
        self._worker.start()
        self._dlg.exec()

    def _on_done(self, staged: Path) -> None:
        self._dlg.close()
        staged.unlink(missing_ok=True)
        QMessageBox.information(self, "Terminé", "Sauvegarde réussie.")

    def _on_fail(self, msg: str, staged: Path) -> None:
        self._dlg.close()
        staged.unlink(missing_ok=True)
        QMessageBox.warning(self, "Échec", msg)
