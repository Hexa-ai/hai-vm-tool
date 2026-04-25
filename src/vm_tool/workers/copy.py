"""QThread that copies a large file in chunks, emitting progress signals."""
from __future__ import annotations

import logging
import os
import time
from pathlib import Path

from PySide6.QtCore import QThread, Signal

log = logging.getLogger(__name__)

CHUNK_SIZE = 64 * 1024 * 1024  # 64 MiB


class CopyWorker(QThread):
    """Copy src → dst with chunked IO and progress signals."""

    progress = Signal(int, int, float)  # bytes_copied, total_bytes, speed_bytes_per_sec
    finished_ok = Signal()
    failed = Signal(str)

    def __init__(self, src: str, dst: str, parent=None):
        super().__init__(parent)
        self._src = src
        self._dst = dst
        self._cancel = False

    def cancel(self) -> None:
        self._cancel = True

    def run(self) -> None:  # noqa: D401
        src, dst = self._src, self._dst
        try:
            total = os.path.getsize(src)
            Path(dst).parent.mkdir(parents=True, exist_ok=True)
            copied = 0
            start = time.monotonic()
            with open(src, "rb") as fin, open(dst, "wb") as fout:
                while True:
                    if self._cancel:
                        log.info("Copy cancelled by user: %s -> %s", src, dst)
                        try:
                            os.remove(dst)
                        except OSError:
                            pass
                        self.failed.emit("Annulé par l'utilisateur")
                        return
                    buf = fin.read(CHUNK_SIZE)
                    if not buf:
                        break
                    fout.write(buf)
                    copied += len(buf)
                    elapsed = max(time.monotonic() - start, 1e-6)
                    self.progress.emit(copied, total, copied / elapsed)
            log.info("Copy OK: %s -> %s (%d bytes)", src, dst, total)
            self.finished_ok.emit()
        except OSError as e:
            log.exception("Copy failed")
            self.failed.emit(str(e))
