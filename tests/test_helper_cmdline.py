from unittest.mock import MagicMock

import pytest
from vm_tool.libvirt_ctrl.helper import (
    HelperError,
    build_command,
    call_helper,
    HELPER_PATH,
)


class TestBuildCommand:
    def test_move_to_images(self):
        cmd = build_command("move-to-images", "/home/u/staging/x.qcow2", "x.qcow2")
        assert cmd == ["pkexec", HELPER_PATH, "move-to-images", "/home/u/staging/x.qcow2", "x.qcow2"]

    def test_copy_from_images(self):
        cmd = build_command("copy-from-images", "x.qcow2", "/home/u/staging/x.qcow2")
        assert cmd[2:] == ["copy-from-images", "x.qcow2", "/home/u/staging/x.qcow2"]

    def test_delete_in_images_batch(self):
        cmd = build_command("delete-in-images", "a.qcow2", "b.qcow2", "c.qcow2")
        assert cmd[2:] == ["delete-in-images", "a.qcow2", "b.qcow2", "c.qcow2"]


class TestCallHelper:
    def test_success(self, monkeypatch):
        fake = MagicMock(returncode=0, stdout="", stderr="")
        monkeypatch.setattr("vm_tool.libvirt_ctrl.helper.subprocess.run", lambda *a, **kw: fake)
        call_helper("delete-in-images", "a.qcow2")  # must not raise

    def test_failure_raises(self, monkeypatch):
        fake = MagicMock(returncode=2, stdout="", stderr="nom invalide")
        monkeypatch.setattr("vm_tool.libvirt_ctrl.helper.subprocess.run", lambda *a, **kw: fake)
        with pytest.raises(HelperError) as excinfo:
            call_helper("delete-in-images", "../etc/passwd")
        assert "nom invalide" in str(excinfo.value)

    def test_user_cancel_raises_specific(self, monkeypatch):
        # pkexec returns 126 when user dismisses the auth dialog
        fake = MagicMock(returncode=126, stdout="", stderr="")
        monkeypatch.setattr("vm_tool.libvirt_ctrl.helper.subprocess.run", lambda *a, **kw: fake)
        with pytest.raises(HelperError) as excinfo:
            call_helper("delete-in-images", "a.qcow2")
        assert excinfo.value.cancelled is True
