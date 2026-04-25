import os
from unittest.mock import MagicMock

from vm_tool.nas.mount import mount_point_path, is_mounted, mount_smb


def test_mount_point_path_format():
    path = mount_point_path(server="192.168.60.2", share="hai-vm", username="jtalbourdet")
    assert path.endswith("gvfs/smb-share:server=192.168.60.2,share=hai-vm,user=jtalbourdet")
    assert str(os.getuid()) in path


def test_is_mounted_when_path_exists(tmp_path, monkeypatch):
    target = tmp_path / "run" / "user" / str(os.getuid()) / "gvfs" / "smb-share:server=s,share=h,user=u"
    target.mkdir(parents=True)
    monkeypatch.setattr(
        "vm_tool.nas.mount.mount_point_path",
        lambda server, share, username: str(target),
    )
    assert is_mounted("s", "h", "u") is True


def test_is_mounted_when_missing(tmp_path, monkeypatch):
    monkeypatch.setattr(
        "vm_tool.nas.mount.mount_point_path",
        lambda server, share, username: str(tmp_path / "nope"),
    )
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
