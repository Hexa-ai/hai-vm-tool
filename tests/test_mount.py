import os
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from vm_tool.nas.mount import mount_point_path, is_mounted, mount_smb


@pytest.fixture
def fake_gvfs(tmp_path, monkeypatch):
    root = tmp_path / "gvfs"
    root.mkdir()
    monkeypatch.setattr("vm_tool.nas.mount._gvfs_root", lambda: root)
    return root


def test_mount_point_path_format(fake_gvfs):
    # No mount present → returns canonical predicted path.
    path = mount_point_path(server="192.168.60.2", share="hai-vm", username="jtalbourdet")
    assert path.endswith("gvfs/smb-share:server=192.168.60.2,share=hai-vm,user=jtalbourdet")
    assert str(os.getuid()) in path


def test_is_mounted_when_path_exists(fake_gvfs):
    (fake_gvfs / "smb-share:server=s,share=h,user=u").mkdir()
    assert is_mounted("s", "h", "u") is True


def test_is_mounted_is_case_insensitive_on_username(fake_gvfs):
    (fake_gvfs / "smb-share:server=s,share=h,user=JTA").mkdir()
    assert is_mounted("s", "h", "jta") is True


def test_mount_point_path_returns_actual_dir_when_mounted(fake_gvfs):
    (fake_gvfs / "smb-share:server=s,share=h,user=JTA").mkdir()
    path = mount_point_path("s", "h", "jta")
    assert path.endswith("user=JTA")


def test_is_mounted_when_missing(fake_gvfs):
    assert is_mounted("s", "h", "u") is False


def test_mount_smb_invokes_gio(monkeypatch):
    calls = []

    def fake_run(cmd, **kwargs):
        calls.append((cmd, kwargs))
        result = MagicMock()
        result.returncode = 0
        result.stdout = ""
        result.stderr = ""
        return result

    monkeypatch.setattr("vm_tool.nas.mount.subprocess.run", fake_run)
    mount_smb(server="nas", share="hai-vm", username="u", password="p", domain="DOM")

    assert calls[0][0][0:2] == ["gio", "mount"]
    assert "smb://u@nas/hai-vm" in calls[0][0]
    # password passed on stdin, not in argv
    assert "p" not in " ".join(calls[0][0])
    # stdin must be exactly two lines: domain then password (URI already has user)
    assert calls[0][1].get("input") == "DOM\np\n"
