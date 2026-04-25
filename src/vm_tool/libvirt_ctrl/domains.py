"""libvirt domain inspection — pure XML parsing + thin wrappers."""
from __future__ import annotations

import xml.etree.ElementTree as ET
from dataclasses import dataclass
from typing import Any


def disk_paths_from_xml(xml: str) -> list[str]:
    root = ET.fromstring(xml)
    paths: list[str] = []
    for disk in root.findall(".//disk"):
        if disk.get("device") != "disk":
            continue
        src = disk.find("source")
        if src is None:
            continue
        file_attr = src.get("file")
        if file_attr:
            paths.append(file_attr)
    return paths


def primary_disk_path(xml: str) -> str | None:
    paths = disk_paths_from_xml(xml)
    return paths[0] if paths else None


@dataclass(frozen=True)
class DomainInfo:
    name: str
    is_running: bool
    primary_disk: str | None
    all_disks: tuple[str, ...]

    @classmethod
    def from_libvirt(cls, dom: Any) -> "DomainInfo":
        xml = dom.XMLDesc(0)
        disks = disk_paths_from_xml(xml)
        return cls(
            name=dom.name(),
            is_running=bool(dom.isActive()),
            primary_disk=disks[0] if disks else None,
            all_disks=tuple(disks),
        )


def list_all_domains(conn: Any) -> list[DomainInfo]:
    return [DomainInfo.from_libvirt(d) for d in conn.listAllDomains()]


def lookup_domain(conn: Any, name: str) -> DomainInfo | None:
    import libvirt  # lazy import so tests can mock without the lib loaded

    try:
        dom = conn.lookupByName(name)
    except libvirt.libvirtError:
        return None
    return DomainInfo.from_libvirt(dom)
