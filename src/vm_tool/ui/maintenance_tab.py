"""Maintenance tab: list local images, flag orphans, delete with NAS verification."""
from __future__ import annotations

import logging
import os
from datetime import datetime

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from vm_tool.libvirt_ctrl.domains import list_all_domains
from vm_tool.libvirt_ctrl.images import IMAGES_DIR, list_local_images
from vm_tool.libvirt_ctrl.orphans import ImageStatus, classify_images
from vm_tool.nas import listing as nas_listing
from vm_tool.nas import mount as nas_mount
from vm_tool.ui.widgets.disk_gauge import DiskGauge
from vm_tool.workers.delete import DeleteWorker

log = logging.getLogger(__name__)


class MaintenanceTab(QWidget):
    def __init__(self, main_window, parent=None):
        super().__init__(parent)
        self._main = main_window
        self._build_ui()
        self.refresh_listing()

    def _build_ui(self) -> None:
        self.gauge = DiskGauge(
            path="/", warning_pct=self._main.config.advanced.disk_warning_threshold_pct
        )

        box = QGroupBox("Fichiers dans /var/lib/libvirt/images/")
        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["", "Nom", "Taille", "Modifié", "État"])
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)

        self.select_orphans_btn = QPushButton("Tout sélectionner les orphelins")
        self.select_orphans_btn.clicked.connect(self._select_orphans)
        self.clear_btn = QPushButton("Désélectionner")
        self.clear_btn.clicked.connect(self._clear_selection)
        self.selection_label = QLabel("Sélection : 0 fichiers, 0 Go")

        v = QVBoxLayout(box)
        v.addWidget(self.table)
        row = QHBoxLayout()
        row.addWidget(self.select_orphans_btn)
        row.addWidget(self.clear_btn)
        row.addStretch()
        row.addWidget(self.selection_label)
        v.addLayout(row)

        safety_box = QGroupBox("Vérification NAS")
        self.verify_cb = QCheckBox(
            "Avant suppression, vérifier que le fichier existe sur le NAS (même nom, taille ±5 %)"
        )
        self.verify_cb.setChecked(True)
        sv = QVBoxLayout(safety_box)
        sv.addWidget(self.verify_cb)

        self.refresh_btn = QPushButton("Rafraîchir")
        self.refresh_btn.clicked.connect(self.refresh_listing)
        self.delete_btn = QPushButton("Supprimer la sélection ✗")
        self.delete_btn.clicked.connect(self._on_delete)

        actions = QHBoxLayout()
        actions.addStretch()
        actions.addWidget(self.refresh_btn)
        actions.addWidget(self.delete_btn)

        root = QVBoxLayout(self)
        root.addWidget(self.gauge)
        root.addWidget(box, 1)
        root.addWidget(safety_box)
        root.addLayout(actions)

        self.table.itemChanged.connect(self._update_selection_label)

    # ----- listing -----

    def refresh_listing(self) -> None:
        self.table.blockSignals(True)
        self.table.setRowCount(0)
        images = list_local_images()
        conn = self._main.libvirt_conn()
        domains = list_all_domains(conn) if conn else []
        classified = classify_images(images, domains)
        for c in classified:
            row = self.table.rowCount()
            self.table.insertRow(row)
            cb = QTableWidgetItem()
            cb.setFlags(cb.flags() | Qt.ItemIsUserCheckable)
            if c.status == ImageStatus.ORPHAN:
                cb.setCheckState(Qt.Checked)
            else:
                cb.setCheckState(Qt.Unchecked)
                cb.setFlags(Qt.ItemIsEnabled)
            self.table.setItem(row, 0, cb)

            name_item = QTableWidgetItem(c.entry.name)
            name_item.setData(Qt.UserRole, c.entry.size)
            name_item.setData(Qt.UserRole + 1, c.status.value)
            self.table.setItem(row, 1, name_item)
            self.table.setItem(
                row, 2, QTableWidgetItem(f"{c.entry.size / (1024 ** 3):.1f} Go")
            )
            self.table.setItem(
                row,
                3,
                QTableWidgetItem(datetime.fromtimestamp(c.entry.mtime).strftime("%Y-%m-%d")),
            )
            state_text = "⚠ ORPHELIN" if c.status == ImageStatus.ORPHAN else "✓ Utilisé"
            self.table.setItem(row, 4, QTableWidgetItem(state_text))
        self.table.blockSignals(False)
        self._update_selection_label()
        self.gauge.refresh()

    def _iter_selection(self):
        for row in range(self.table.rowCount()):
            cb = self.table.item(row, 0)
            name_item = self.table.item(row, 1)
            if cb and cb.checkState() == Qt.Checked:
                yield row, name_item.text(), int(name_item.data(Qt.UserRole) or 0)

    def _update_selection_label(self, *_args) -> None:
        items = list(self._iter_selection())
        total_gb = sum(s for _, _, s in items) / (1024 ** 3)
        self.selection_label.setText(
            f"Sélection : {len(items)} fichiers, {total_gb:.1f} Go à libérer"
        )

    def _select_orphans(self) -> None:
        for row in range(self.table.rowCount()):
            name_item = self.table.item(row, 1)
            if name_item and name_item.data(Qt.UserRole + 1) == ImageStatus.ORPHAN.value:
                self.table.item(row, 0).setCheckState(Qt.Checked)

    def _clear_selection(self) -> None:
        for row in range(self.table.rowCount()):
            cb = self.table.item(row, 0)
            if cb and cb.flags() & Qt.ItemIsUserCheckable:
                cb.setCheckState(Qt.Unchecked)

    # ----- delete action -----

    def _on_delete(self) -> None:
        selection = list(self._iter_selection())
        if not selection:
            return

        filtered = selection
        if self.verify_cb.isChecked():
            filtered = self._verify_against_nas(selection)
            removed = len(selection) - len(filtered)
            if removed:
                QMessageBox.information(
                    self,
                    "Vérification NAS",
                    f"{removed} fichier(s) non trouvés sur le NAS — retirés de la sélection.",
                )
            if not filtered:
                return

        total_gb = sum(s for _, _, s in filtered) / (1024 ** 3)
        names = "\n".join(f"• {n} ({sz / (1024 ** 3):.1f} Go)" for _, n, sz in filtered)
        btn = QMessageBox.question(
            self,
            "Confirmer suppression",
            f"Supprimer ces {len(filtered)} fichiers ({total_gb:.1f} Go) ?\n\n{names}\n\n"
            "Cette action est irréversible.",
            QMessageBox.Yes | QMessageBox.No,
        )
        if btn != QMessageBox.Yes:
            return

        self._worker = DeleteWorker([n for _, n, _ in filtered], self)
        self._worker.finished_ok.connect(self._on_delete_done)
        self._worker.failed.connect(self._on_delete_failed)
        self._worker.start()

    def _verify_against_nas(self, selection):
        cfg = self._main.config.nas
        if not cfg.username:
            return []
        name_to_sizes: dict[str, list[int]] = {}
        for share in (cfg.masters_share, cfg.personal_folder):
            if not share:
                continue
            if not nas_mount.is_mounted(cfg.server, share, cfg.username):
                continue
            mount = nas_mount.mount_point_path(cfg.server, share, cfg.username)
            for e in nas_listing.list_qcow2_files(mount):
                name_to_sizes.setdefault(e.name, []).append(e.size)

        verified = []
        for row, name, size in selection:
            sizes = name_to_sizes.get(name, [])
            ok = any(abs(s - size) <= max(size * 0.05, 1024) for s in sizes)
            if ok:
                verified.append((row, name, size))
        return verified

    def _on_delete_done(self, count: int) -> None:
        QMessageBox.information(self, "Supprimé", f"{count} fichier(s) supprimé(s).")
        self.refresh_listing()

    def _on_delete_failed(self, msg: str, cancelled: bool) -> None:
        QMessageBox.warning(self, "Annulé" if cancelled else "Échec", msg)
