from vm_tool.libvirt_ctrl.images import IMAGES_DIR, list_local_images


def test_images_dir_constant():
    assert IMAGES_DIR == "/var/lib/libvirt/images"


def test_list_local_images_uses_custom_dir(tmp_path):
    (tmp_path / "a.qcow2").write_bytes(b"x" * 10)
    (tmp_path / "notes.txt").write_text("hello")
    entries = list_local_images(directory=str(tmp_path))
    assert [e.name for e in entries] == ["a.qcow2"]


def test_list_local_images_handles_permission_denied(monkeypatch):
    def boom(path):
        raise PermissionError("denied")

    monkeypatch.setattr("vm_tool.libvirt_ctrl.images.os.scandir", boom)
    # Should not raise; returns empty and logs.
    assert list_local_images(directory="/anywhere") == []
