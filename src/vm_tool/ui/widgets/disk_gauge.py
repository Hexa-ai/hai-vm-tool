"""Horizontal progress bar showing / free space, with warning threshold."""
from __future__ import annotations

import shutil

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QLabel, QProgressBar, QVBoxLayout, QWidget


class DiskGauge(QWidget):
    def __init__(self, path: str = "/", warning_pct: int = 20, parent=None):
        super().__init__(parent)
        self._path = path
        self._warning_pct = warning_pct

        self._label = QLabel()
        self._bar = QProgressBar()
        self._bar.setRange(0, 100)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self._label)
        layout.addWidget(self._bar)

        self._timer = QTimer(self)
        self._timer.setInterval(5000)
        self._timer.timeout.connect(self.refresh)
        self._timer.start()
        self.refresh()

    def refresh(self) -> None:
        usage = shutil.disk_usage(self._path)
        pct_used = int(usage.used * 100 / usage.total)
        pct_free = 100 - pct_used
        gb_free = usage.free // (1024 ** 3)
        gb_total = usage.total // (1024 ** 3)
        warning = pct_free < self._warning_pct
        prefix = "⚠ " if warning else ""
        self._label.setText(f"{prefix}{self._path} : {gb_free} Go libres / {gb_total} Go")
        self._bar.setValue(pct_used)
