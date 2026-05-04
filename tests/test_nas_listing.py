from pathlib import Path

from vm_tool.nas.listing import FileEntry, list_qcow2_files


def test_returns_empty_for_empty_dir(tmp_path):
    assert list_qcow2_files(str(tmp_path)) == []


def test_filters_qcow2_only(tmp_path):
    (tmp_path / "a.qcow2").write_bytes(b"x" * 100)
    (tmp_path / "b.txt").write_text("hello")
    (tmp_path / "c.qcow2.tmp").write_bytes(b"y")
    entries = list_qcow2_files(str(tmp_path))
    assert [e.name for e in entries] == ["a.qcow2"]


def test_entry_has_name_size_mtime(tmp_path):
    p = tmp_path / "vm.qcow2"
    p.write_bytes(b"abc")
    entries = list_qcow2_files(str(tmp_path))
    assert len(entries) == 1
    e = entries[0]
    assert e.name == "vm.qcow2"
    assert e.size == 3
    assert e.mtime > 0
    assert e.path == str(p)


def test_returns_empty_when_directory_missing(tmp_path):
    assert list_qcow2_files(str(tmp_path / "nope")) == []


def test_sorted_by_name(tmp_path):
    for n in ["z.qcow2", "a.qcow2", "m.qcow2"]:
        (tmp_path / n).write_bytes(b"")
    names = [e.name for e in list_qcow2_files(str(tmp_path))]
    assert names == ["a.qcow2", "m.qcow2", "z.qcow2"]
