"""QThread that deletes a batch of /var/lib/libvirt/images/*.qcow2 files via the root helper."""
from __future__ import annotations

import logging

from PySide6.QtCore import QThread, Signal

from vm_tool.libvirt_ctrl.helper import HelperError, call_helper

log = logging.getLogger(__name__)


class DeleteWorker(QThread):
    finished_ok = Signal(int)  # count deleted
    failed = Signal(str, bool)  # message, cancelled

    def __init__(self, filenames: list[str], parent=None):
        super().__init__(parent)
        self._filenames = filenames

    def run(self) -> None:
        try:
            call_helper("delete-in-images", *self._filenames)
            log.info("Deleted %d files", len(self._filenames))
            self.finished_ok.emit(len(self._filenames))
        except HelperError as e:
            self.failed.emit(str(e), e.cancelled)
