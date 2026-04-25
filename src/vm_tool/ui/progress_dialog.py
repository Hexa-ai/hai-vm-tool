"""Reusable modal progress dialog driven by signals from worker threads."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog, QLabel, QProgressBar, QPushButton, QVBoxLayout


class ProgressDialog(QDialog):
    def __init__(self, title: str, parent=None):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setModal(True)
        self.setMinimumWidth(420)

        self._label = QLabel("Préparation…")
        self._bar = QProgressBar()
        self._bar.setRange(0, 100)
        self._cancel_btn = QPushButton("Annuler")

        layout = QVBoxLayout(self)
        layout.addWidget(self._label)
        layout.addWidget(self._bar)
        layout.addWidget(self._cancel_btn, alignment=Qt.AlignRight)

    def set_progress(self, copied: int, total: int, speed_bps: float) -> None:
        pct = int(copied * 100 / total) if total else 0
        copied_gb = copied / (1024 ** 3)
        total_gb = total / (1024 ** 3)
        speed_mb = speed_bps / (1024 ** 2)
        remaining = (total - copied) / speed_bps if speed_bps > 0 else 0
        mins, secs = divmod(int(remaining), 60)
        self._bar.setValue(pct)
        self._label.setText(
            f"{copied_gb:.1f} / {total_gb:.1f} Go — {speed_mb:.1f} Mo/s — ETA {mins:02d}:{secs:02d}"
        )

    def cancel_button(self) -> QPushButton:
        return self._cancel_btn
