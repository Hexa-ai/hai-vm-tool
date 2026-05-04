"""Read-only listing of /var/lib/libvirt/images/ (reuses nas.listing logic)."""
from __future__ import annotations

import logging
import os

from vm_tool.nas.listing import FileEntry

IMAGES_DIR = "/var/lib/libvirt/images"

log = logging.getLogger(__name__)


def list_local_images(directory: str = IMAGES_DIR) -> list[FileEntry]:
    if not os.path.isdir(directory):
        return []
    entries: list[FileEntry] = []
    try:
        with os.scandir(directory) as it:
            for e in it:
                try:
                    if not e.is_file() or not e.name.endswith(".qcow2"):
                        continue
                    stat = e.stat()
                except OSError as err:
                    log.warning("Skipping %s: %s", e.path, err)
                    continue
                entries.append(
                    FileEntry(name=e.name, path=e.path, size=stat.st_size, mtime=stat.st_mtime)
                )
    except OSError as err:
        log.warning("Cannot list %s: %s", directory, err)
        return []
    entries.sort(key=lambda x: x.name)
    return entries
