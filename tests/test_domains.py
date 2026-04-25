import pytest
from vm_tool.libvirt_ctrl.domains import (
    DomainInfo,
    disk_paths_from_xml,
    primary_disk_path,
)


SAMPLE_XML = """
<domain type='kvm'>
  <name>win11-ISMA</name>
  <devices>
    <disk type='file' device='disk'>
      <source file='/var/lib/libvirt/images/win11-ISMA.qcow2'/>
    </disk>
    <disk type='file' device='cdrom'>
      <source file='/iso/virtio.iso'/>
    </disk>
    <disk type='file' device='disk'>
      <source file='/var/lib/libvirt/images/win11-ISMA-data.qcow2'/>
    </disk>
  </devices>
</domain>
"""

XML_NO_SOURCE = """
<domain type='kvm'>
  <name>empty</name>
  <devices>
    <disk type='file' device='disk'/>
  </devices>
</domain>
"""


class TestDiskPathsFromXml:
    def test_returns_only_disk_sources(self):
        paths = disk_paths_from_xml(SAMPLE_XML)
        assert paths == [
            "/var/lib/libvirt/images/win11-ISMA.qcow2",
            "/var/lib/libvirt/images/win11-ISMA-data.qcow2",
        ]

    def test_ignores_cdrom_and_missing_source(self):
        assert disk_paths_from_xml(XML_NO_SOURCE) == []


class TestPrimaryDiskPath:
    def test_returns_first_disk(self):
        assert primary_disk_path(SAMPLE_XML) == "/var/lib/libvirt/images/win11-ISMA.qcow2"

    def test_returns_none_when_no_disk(self):
        assert primary_disk_path(XML_NO_SOURCE) is None


class TestDomainInfo:
    def test_from_fake_domain(self):
        class FakeDom:
            def name(self):
                return "win11-ISMA"

            def isActive(self):
                return 0  # inactive

            def XMLDesc(self, flags=0):
                return SAMPLE_XML

        info = DomainInfo.from_libvirt(FakeDom())
        assert info.name == "win11-ISMA"
        assert info.is_running is False
        assert info.primary_disk == "/var/lib/libvirt/images/win11-ISMA.qcow2"
        assert info.all_disks == (
            "/var/lib/libvirt/images/win11-ISMA.qcow2",
            "/var/lib/libvirt/images/win11-ISMA-data.qcow2",
        )
