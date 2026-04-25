from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget


class BackupTab(QWidget):
    def __init__(self, main_window, parent=None):
        super().__init__(parent)
        self._main = main_window
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("Onglet Sauvegarde (à implémenter)"))
