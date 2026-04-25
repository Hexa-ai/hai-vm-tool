"""Settings dialog: NAS credentials, VM defaults, advanced options."""
from __future__ import annotations

from copy import deepcopy

from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
)

from vm_tool.config import Config, save_config
from vm_tool.nas import credentials as nas_credentials
from vm_tool.nas import mount as nas_mount


class SettingsDialog(QDialog):
    def __init__(self, config: Config, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Paramètres")
        self.setMinimumWidth(460)
        self.result_config: Config = deepcopy(config)

        # NAS group
        nas_box = QGroupBox("NAS")
        self.server = QLineEdit(config.nas.server)
        self.masters = QLineEdit(config.nas.masters_share)
        self.personal = QLineEdit(config.nas.personal_folder)
        self.username = QLineEdit(config.nas.username)
        self.password = QLineEdit()
        self.password.setEchoMode(QLineEdit.Password)
        existing = nas_credentials.get_password(config.nas.username) if config.nas.username else None
        if existing:
            self.password.setPlaceholderText("●●●●●●●● (stocké)")
        self.store_pw = QCheckBox("Stocker dans le keyring")
        self.store_pw.setChecked(True)
        self.test_btn = QPushButton("Tester la connexion")
        self.test_btn.clicked.connect(self._test_connection)

        nas_form = QFormLayout()
        nas_form.addRow("Serveur :", self.server)
        nas_form.addRow("Partage Masters :", self.masters)
        nas_form.addRow("Dossier perso :", self.personal)
        nas_form.addRow("Utilisateur :", self.username)
        pw_row = QHBoxLayout()
        pw_row.addWidget(self.password)
        pw_row.addWidget(self.store_pw)
        nas_form.addRow("Mot de passe :", pw_row)
        nas_form.addRow(self.test_btn)
        nas_box.setLayout(nas_form)

        # VM defaults
        defaults_box = QGroupBox("VM par défaut")
        self.ram = QSpinBox()
        self.ram.setRange(1024, 65536)
        self.ram.setSingleStep(512)
        self.ram.setSuffix(" Mo")
        self.ram.setValue(config.vm_defaults.ram_mb)
        self.cpu = QSpinBox()
        self.cpu.setRange(1, 32)
        self.cpu.setValue(config.vm_defaults.cpu_cores)
        dform = QFormLayout()
        dform.addRow("RAM :", self.ram)
        dform.addRow("CPU :", self.cpu)
        defaults_box.setLayout(dform)

        # Advanced
        adv_box = QGroupBox("Avancé")
        self.staging = QLineEdit(config.advanced.staging_dir)
        self.threshold = QSpinBox()
        self.threshold.setRange(1, 90)
        self.threshold.setSuffix(" %")
        self.threshold.setValue(config.advanced.disk_warning_threshold_pct)
        aform = QFormLayout()
        aform.addRow("Dossier staging :", self.staging)
        aform.addRow("Seuil alerte disque :", self.threshold)
        adv_box.setLayout(aform)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self._accept)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addWidget(nas_box)
        layout.addWidget(defaults_box)
        layout.addWidget(adv_box)
        layout.addWidget(buttons)

    def _test_connection(self) -> None:
        username = self.username.text().strip()
        server = self.server.text().strip()
        masters = self.masters.text().strip()
        personal = self.personal.text().strip()
        pw = self.password.text() or (nas_credentials.get_password(username) or "")

        results = []
        for label, share in (("Masters", masters), ("Perso", personal)):
            if not share:
                continue
            try:
                nas_mount.mount_smb(
                    server=server, share=share, username=username, password=pw,
                )
                results.append(f"✓ {label} ({share})")
            except Exception as e:
                results.append(f"✗ {label} ({share}) : {e}")

        if not results:
            QMessageBox.warning(self, "Rien à tester", "Aucun partage renseigné.")
            return
        if all(r.startswith("✓") for r in results):
            QMessageBox.information(self, "Succès", "\n".join(results))
        else:
            QMessageBox.warning(self, "Résultat partiel", "\n".join(results))

    def _accept(self) -> None:
        cfg = self.result_config
        cfg.nas.server = self.server.text().strip()
        cfg.nas.masters_share = self.masters.text().strip()
        cfg.nas.personal_folder = self.personal.text().strip()
        cfg.nas.username = self.username.text().strip()
        cfg.vm_defaults.ram_mb = self.ram.value()
        cfg.vm_defaults.cpu_cores = self.cpu.value()
        cfg.advanced.staging_dir = self.staging.text().strip()
        cfg.advanced.disk_warning_threshold_pct = self.threshold.value()

        if self.store_pw.isChecked() and cfg.nas.username and self.password.text():
            nas_credentials.set_password(cfg.nas.username, self.password.text())

        save_config(cfg)
        self.accept()
