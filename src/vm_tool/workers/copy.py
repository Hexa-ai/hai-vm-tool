"""QThread workers that copy large files in chunks, emitting progress signals."""
from __future__ import annotations

import logging
import os
import subprocess
import time
from pathlib import Path

from PySide6.QtCore import QThread, Signal

log = logging.getLogger(__name__)

CHUNK_SIZE = 64 * 1024 * 1024  # 64 MiB


class StreamCopyWorker(QThread):
    """Read bytes from a subprocess stdout pipe, write to dst, report progress."""

    # qlonglong (int64) — Signal(int) maps to C int32 in PySide6 and overflows past 2 GiB.
    progress = Signal("qlonglong", "qlonglong", float)  # bytes_copied, total_bytes, speed_bps
    finished_ok = Signal()
    failed = Signal(str)

    def __init__(self, src_proc: subprocess.Popen, dst: str, total_bytes: int, parent=None):
        super().__init__(parent)
        self._proc = src_proc
        self._dst = dst
        self._total = total_bytes
        self._cancel = False

    def cancel(self) -> None:
        self._cancel = True
        try:
            self._proc.terminate()
        except Exception:
            pass

    def run(self) -> None:
        try:
            Path(self._dst).parent.mkdir(parents=True, exist_ok=True)
            copied = 0
            start = time.monotonic()
            with open(self._dst, "wb") as fout:
                while True:
                    if self._cancel:
                        try:
                            os.remove(self._dst)
                        except OSError:
                            pass
                        self.failed.emit("Annulé par l'utilisateur")
                        return
                    buf = self._proc.stdout.read(CHUNK_SIZE)
                    if not buf:
                        break
                    fout.write(buf)
                    copied += len(buf)
                    elapsed = max(time.monotonic() - start, 1e-6)
                    self.progress.emit(copied, self._total, copied / elapsed)
            rc = self._proc.wait()
            if rc != 0:
                err_bytes = self._proc.stderr.read() if self._proc.stderr else b""
                err = err_bytes.decode(errors="replace").strip() or f"helper rc={rc}"
                try:
                    os.remove(self._dst)
                except OSError:
                    pass
                self.failed.emit(err)
                return
            log.info("Stream copy OK: %s (%d bytes)", self._dst, copied)
            self.finished_ok.emit()
        except OSError as e:
            log.exception("Stream copy failed")
            self.failed.emit(str(e))


class CopyWorker(QThread):
    """Copy src → dst with chunked IO and progress signals."""

    progress = Signal("qlonglong", "qlonglong", float)  # bytes_copied, total_bytes, speed_bps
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
