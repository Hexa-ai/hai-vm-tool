from vm_tool.nas.listing import FileEntry
from vm_tool.libvirt_ctrl.domains import DomainInfo
from vm_tool.libvirt_ctrl.orphans import classify_images, ImageStatus


def _mk_entry(name: str) -> FileEntry:
    return FileEntry(
        name=name, path=f"/var/lib/libvirt/images/{name}", size=100, mtime=0.0
    )


def _mk_domain(name: str, *disks: str) -> DomainInfo:
    return DomainInfo(
        name=name,
        is_running=False,
        primary_disk=disks[0] if disks else None,
        all_disks=tuple(disks),
    )


def test_empty_case():
    assert classify_images([], []) == []


def test_all_used_when_referenced():
    images = [_mk_entry("a.qcow2"), _mk_entry("b.qcow2")]
    domains = [
        _mk_domain("vm-a", "/var/lib/libvirt/images/a.qcow2"),
        _mk_domain("vm-b", "/var/lib/libvirt/images/b.qcow2"),
    ]
    result = classify_images(images, domains)
    assert all(r.status == ImageStatus.USED for r in result)


def test_orphan_when_not_referenced():
    images = [_mk_entry("orphan.qcow2"), _mk_entry("used.qcow2")]
    domains = [_mk_domain("vm-used", "/var/lib/libvirt/images/used.qcow2")]
    result = classify_images(images, domains)
    by_name = {r.entry.name: r.status for r in result}
    assert by_name["orphan.qcow2"] == ImageStatus.ORPHAN
    assert by_name["used.qcow2"] == ImageStatus.USED


def test_data_disks_also_count_as_used():
    images = [_mk_entry("primary.qcow2"), _mk_entry("data.qcow2")]
    domains = [
        _mk_domain(
            "vm",
            "/var/lib/libvirt/images/primary.qcow2",
            "/var/lib/libvirt/images/data.qcow2",
        )
    ]
    result = classify_images(images, domains)
    assert all(r.status == ImageStatus.USED for r in result)
