from PySide6.QtWidgets import QDialog, QLabel, QVBoxLayout

from vm_tool.config import Config


class SettingsDialog(QDialog):
    def __init__(self, config: Config, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Paramètres")
        self.result_config = config
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("Dialog paramètres (à implémenter)"))
