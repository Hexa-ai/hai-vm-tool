"""Cross-reference local images with libvirt domains to flag orphans."""
from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
from typing import Iterable

from vm_tool.nas.listing import FileEntry
from vm_tool.libvirt_ctrl.domains import DomainInfo


class ImageStatus(str, Enum):
    USED = "used"
    ORPHAN = "orphan"


@dataclass(frozen=True)
class ClassifiedImage:
    entry: FileEntry
    status: ImageStatus


def classify_images(
    images: Iterable[FileEntry], domains: Iterable[DomainInfo]
) -> list[ClassifiedImage]:
    referenced: set[str] = set()
    for d in domains:
        referenced.update(d.all_disks)
    out: list[ClassifiedImage] = []
    for e in images:
        status = ImageStatus.USED if e.path in referenced else ImageStatus.ORPHAN
        out.append(ClassifiedImage(entry=e, status=status))
    return out
