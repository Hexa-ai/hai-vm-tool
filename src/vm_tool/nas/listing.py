"""List .qcow2 files in a directory (local or NAS mount point)."""
from __future__ import annotations

import os
from dataclasses import dataclass


@dataclass(frozen=True)
class FileEntry:
    name: str
    path: str
    size: int
    mtime: float


def list_qcow2_files(directory: str) -> list[FileEntry]:
    if not os.path.isdir(directory):
        return []
    entries: list[FileEntry] = []
    with os.scandir(directory) as it:
        for e in it:
            if not e.is_file() or not e.name.endswith(".qcow2"):
                continue
            stat = e.stat()
            entries.append(
                FileEntry(name=e.name, path=e.path, size=stat.st_size, mtime=stat.st_mtime)
            )
    entries.sort(key=lambda x: x.name)
    return entries
