"""LED-style status indicator for NAS connection."""
from __future__ import annotations

from PySide6.QtWidgets import QLabel


class NasIndicator(QLabel):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.set_disconnected()

    def set_connected(self) -> None:
        self.setText("● NAS connecté")
        self.setStyleSheet("color: #2a8; font-weight: bold;")

    def set_disconnected(self) -> None:
        self.setText("● NAS déconnecté")
        self.setStyleSheet("color: #c44; font-weight: bold;")
