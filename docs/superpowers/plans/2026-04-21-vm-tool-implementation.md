# vm-tool Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a PySide6 desktop utility that wraps the manual NAS⇄local VM workflow (backup, restore, maintenance) for hexa-ai employees on Ubuntu 24.04.

**Architecture:** Single-window Qt app with three tabs. Clean separation between a NAS layer (GVFS mount + keyring), a libvirt layer (domain/image queries + whitelisted root helper), QThread workers for long-running copies, and a thin UI layer. All privileged file operations go through a single polkit action that invokes a path-restricted bash helper. Business logic is pure-Python and TDD-tested; GUI/OS integration is structural.

**Tech Stack:** Python 3.12 · PySide6 · libvirt-python · keyring (libsecret) · pytest · polkit · GVFS · Ubuntu 24.04 LTS

**Reference spec:** `docs/superpowers/specs/2026-04-21-vm-tool-design.md`

---

## File Map

Files created by this plan, grouped by responsibility:

**Project root**
- `pyproject.toml` — package metadata, deps, entry point
- `requirements-dev.txt` — pytest
- `README.md` — quickstart
- `install.sh`, `uninstall.sh`, `update.sh` — deployment
- `polkit/com.hexa-ai.vm-tool.policy` — polkit action declaration
- `helper/vm-tool-helper` — root-executed bash helper with whitelisted paths
- `desktop/vm-tool.desktop` — GNOME launcher

**Source (`src/vm_tool/`)**
- `__init__.py`, `__main__.py`, `app.py` — entry point, QApplication bootstrap
- `config.py` — TOML config load/save, defaults
- `logging_setup.py` — RotatingFileHandler to `~/.local/state/vm-tool/vm-tool.log`
- `naming.py` — pure helpers: VM name validation, version auto-increment
- `nas/mount.py` — `gio mount` / `gio mount -u`, mount-point resolution
- `nas/credentials.py` — keyring wrapper
- `nas/listing.py` — directory scan returning `FileEntry` records
- `libvirt_ctrl/images.py` — scan `/var/lib/libvirt/images/`
- `libvirt_ctrl/domains.py` — libvirt domain listing + disk path extraction
- `libvirt_ctrl/orphans.py` — cross-reference images vs domains
- `libvirt_ctrl/helper.py` — Python-side pkexec wrapper calling `vm-tool-helper`
- `libvirt_ctrl/virt_manager.py` — `virt-install` launcher + virt-manager fallback
- `workers/copy.py` — QThread copy with chunked progress and cancel
- `workers/delete.py` — QThread batch delete via helper
- `ui/main_window.py` — QMainWindow with tabs, header, status bar
- `ui/restore_tab.py`, `ui/backup_tab.py`, `ui/maintenance_tab.py` — feature tabs
- `ui/settings_dialog.py` — config editor
- `ui/progress_dialog.py` — reusable progress popup
- `ui/widgets/disk_gauge.py` — local disk usage bar
- `ui/widgets/nas_indicator.py` — connection status LED

**Tests (`tests/`)**
- `conftest.py` — shared fixtures
- `test_config.py`, `test_naming.py`, `test_nas_listing.py`, `test_images.py`, `test_domains.py`, `test_orphans.py`, `test_helper_cmdline.py`

---

## Task 1 : Scaffolding du projet

**Files:**
- Create: `pyproject.toml`
- Create: `requirements-dev.txt`
- Create: `README.md`
- Create: `src/vm_tool/__init__.py`, `src/vm_tool/__main__.py`, `src/vm_tool/app.py`
- Create: `src/vm_tool/nas/__init__.py`, `src/vm_tool/libvirt_ctrl/__init__.py`, `src/vm_tool/workers/__init__.py`, `src/vm_tool/ui/__init__.py`, `src/vm_tool/ui/widgets/__init__.py`
- Create: `tests/__init__.py`, `tests/conftest.py`
- Modify: `.gitignore` (existe déjà)

- [ ] **Step 1 : Créer `pyproject.toml`**

```toml
[build-system]
requires = ["setuptools>=68", "wheel"]
build-backend = "setuptools.build_meta"

[project]
name = "vm-tool"
version = "0.1.0"
description = "Utilitaire graphique de gestion des VM (sauvegarde/restauration NAS) pour hexa-ai"
requires-python = ">=3.10"
authors = [{ name = "hexa-ai" }]
dependencies = [
    "PySide6>=6.5",
    "keyring>=24",
    "tomli_w>=1.0",
]

[project.scripts]
vm-tool = "vm_tool.__main__:main"

[tool.setuptools.packages.find]
where = ["src"]

[tool.pytest.ini_options]
testpaths = ["tests"]
addopts = "-ra -q"
```

- [ ] **Step 2 : Créer `requirements-dev.txt`**

```
pytest>=8
pytest-mock>=3
```

- [ ] **Step 3 : Créer `README.md`**

```markdown
# vm-tool

Utilitaire graphique pour gérer les VM (sauvegarde, restauration, maintenance) entre un poste Ubuntu et un NAS Synology, utilisé par hexa-ai.

## Installation

```bash
./install.sh
```

## Documentation

- Spécification : `docs/superpowers/specs/2026-04-21-vm-tool-design.md`
- Plan d'implémentation : `docs/superpowers/plans/2026-04-21-vm-tool-implementation.md`
- Procédure manuelle d'origine : `📘 Procédure _ Gestion des VM (Sauvegarde et Restauration NAS).pdf`
```

- [ ] **Step 4 : Créer l'arborescence `src/`**

Créer tous les fichiers `__init__.py` vides listés ci-dessus, plus :

`src/vm_tool/__main__.py` :
```python
from vm_tool.app import main

if __name__ == "__main__":
    main()
```

`src/vm_tool/app.py` :
```python
"""Entry point. Bootstraps QApplication and shows the main window."""
from __future__ import annotations

import sys


def main() -> int:
    from PySide6.QtWidgets import QApplication
    from vm_tool.logging_setup import setup_logging
    from vm_tool.ui.main_window import MainWindow

    setup_logging()
    app = QApplication(sys.argv)
    app.setApplicationName("vm-tool")
    window = MainWindow()
    window.show()
    return app.exec()
```

- [ ] **Step 5 : Créer `tests/conftest.py`**

```python
"""Shared fixtures for the test suite."""
from __future__ import annotations

import pytest


@pytest.fixture
def tmp_home(tmp_path, monkeypatch):
    """Isolated $HOME for tests that touch ~/.config, ~/.cache, etc."""
    monkeypatch.setenv("HOME", str(tmp_path))
    monkeypatch.setenv("XDG_CONFIG_HOME", str(tmp_path / ".config"))
    monkeypatch.setenv("XDG_CACHE_HOME", str(tmp_path / ".cache"))
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path / ".local" / "state"))
    return tmp_path
```

- [ ] **Step 6 : Vérifier que le squelette s'installe**

```bash
python3 -m venv --system-site-packages .venv
.venv/bin/pip install -e . -r requirements-dev.txt
.venv/bin/pytest
```

Expected : `pip install` réussit. `pytest` affiche `no tests ran`.

- [ ] **Step 7 : Commit**

```bash
git add pyproject.toml requirements-dev.txt README.md src/ tests/
git commit -m "feat(scaffold): project skeleton, package layout, test harness"
```

---

## Task 2 : Logging setup

**Files:**
- Create: `src/vm_tool/logging_setup.py`

- [ ] **Step 1 : Écrire `logging_setup.py`**

```python
"""Configure the logger with a rotating file handler under $XDG_STATE_HOME."""
from __future__ import annotations

import logging
import os
from logging.handlers import RotatingFileHandler
from pathlib import Path


def _log_dir() -> Path:
    base = os.environ.get("XDG_STATE_HOME") or str(Path.home() / ".local" / "state")
    path = Path(base) / "vm-tool"
    path.mkdir(parents=True, exist_ok=True)
    return path


def setup_logging() -> None:
    level = logging.DEBUG if os.environ.get("VM_TOOL_DEBUG") == "1" else logging.INFO
    handler = RotatingFileHandler(
        _log_dir() / "vm-tool.log",
        maxBytes=5 * 1024 * 1024,
        backupCount=5,
        encoding="utf-8",
    )
    handler.setFormatter(
        logging.Formatter("%(asctime)s %(levelname)s %(name)s: %(message)s")
    )
    root = logging.getLogger()
    root.setLevel(level)
    root.handlers.clear()
    root.addHandler(handler)
```

- [ ] **Step 2 : Vérifier à la main**

```bash
.venv/bin/python -c "from vm_tool.logging_setup import setup_logging; import logging; setup_logging(); logging.getLogger('test').info('hello')"
ls ~/.local/state/vm-tool/
```

Expected : fichier `vm-tool.log` contenant la ligne "hello".

- [ ] **Step 3 : Commit**

```bash
git add src/vm_tool/logging_setup.py
git commit -m "feat(logging): rotating file handler under XDG_STATE_HOME"
```

---

## Task 3 : Helpers purs — validation de nom, auto-versioning

**Files:**
- Create: `src/vm_tool/naming.py`
- Create: `tests/test_naming.py`

- [ ] **Step 1 : Écrire les tests**

`tests/test_naming.py` :
```python
import pytest
from vm_tool.naming import is_valid_vm_name, next_version_filename, sanitize_vm_name


class TestIsValidVmName:
    @pytest.mark.parametrize("name", ["win11", "win11-ISMA", "vm_42", "a"])
    def test_valid(self, name):
        assert is_valid_vm_name(name) is True

    @pytest.mark.parametrize(
        "name",
        ["", " ", "a b", "nom.avec.point", "a" * 65, "../etc/passwd", "nom/slash"],
    )
    def test_invalid(self, name):
        assert is_valid_vm_name(name) is False


class TestSanitizeVmName:
    def test_strips_qcow2_extension(self):
        assert sanitize_vm_name("win11-base.qcow2") == "win11-base"

    def test_trims_whitespace(self):
        assert sanitize_vm_name("  vm-1  ") == "vm-1"


class TestNextVersionFilename:
    def test_first_version_when_no_match(self):
        assert next_version_filename("win11-ISMA", []) == "win11-ISMA-V1.qcow2"

    def test_picks_max_plus_one(self):
        existing = ["win11-ISMA-V1.qcow2", "win11-ISMA-V3.qcow2", "other.qcow2"]
        assert next_version_filename("win11-ISMA", existing) == "win11-ISMA-V4.qcow2"

    def test_ignores_unrelated_files(self):
        existing = ["win11-TIA-V7.qcow2", "win11.qcow2"]
        assert next_version_filename("win11-ISMA", existing) == "win11-ISMA-V1.qcow2"

    def test_case_sensitive_prefix(self):
        existing = ["win11-isma-V2.qcow2"]
        assert next_version_filename("win11-ISMA", existing) == "win11-ISMA-V1.qcow2"
```

- [ ] **Step 2 : Lancer les tests pour voir l'échec**

```bash
.venv/bin/pytest tests/test_naming.py -v
```

Expected : `ImportError` sur `vm_tool.naming`.

- [ ] **Step 3 : Implémenter `naming.py`**

```python
"""Pure helpers for VM names and auto-versioning filenames on the NAS."""
from __future__ import annotations

import re

_NAME_RE = re.compile(r"^[a-zA-Z0-9_-]{1,64}$")


def is_valid_vm_name(name: str) -> bool:
    return bool(_NAME_RE.fullmatch(name))


def sanitize_vm_name(raw: str) -> str:
    name = raw.strip()
    if name.endswith(".qcow2"):
        name = name[: -len(".qcow2")]
    return name


def next_version_filename(base_name: str, existing: list[str]) -> str:
    pattern = re.compile(rf"^{re.escape(base_name)}-V(\d+)\.qcow2$")
    versions = [int(m.group(1)) for f in existing if (m := pattern.fullmatch(f))]
    next_v = max(versions, default=0) + 1
    return f"{base_name}-V{next_v}.qcow2"
```

- [ ] **Step 4 : Relancer les tests**

```bash
.venv/bin/pytest tests/test_naming.py -v
```

Expected : 8 tests passent.

- [ ] **Step 5 : Commit**

```bash
git add src/vm_tool/naming.py tests/test_naming.py
git commit -m "feat(naming): VM name validation and auto-versioning helpers"
```

---

## Task 4 : Module de configuration

**Files:**
- Create: `src/vm_tool/config.py`
- Create: `tests/test_config.py`

- [ ] **Step 1 : Écrire les tests**

`tests/test_config.py` :
```python
from pathlib import Path

import pytest
from vm_tool.config import Config, load_config, save_config, DEFAULT_CONFIG


class TestLoadConfig:
    def test_returns_defaults_when_file_missing(self, tmp_home):
        cfg = load_config()
        assert cfg == DEFAULT_CONFIG

    def test_creates_config_dir_implicitly(self, tmp_home):
        load_config()
        # directory is created on save, not on load; nothing to assert here
        assert (tmp_home / ".config").exists() is False

    def test_reads_existing_file(self, tmp_home):
        cfg_path = tmp_home / ".config" / "vm-tool" / "config.toml"
        cfg_path.parent.mkdir(parents=True)
        cfg_path.write_text(
            '[nas]\nserver = "nas.local"\nmasters_share = "hai-vm"\n'
            'personal_folder = "me"\nusername = "u"\n\n'
            '[vm_defaults]\nram_mb = 4096\ncpu_cores = 2\n\n'
            '[advanced]\nstaging_dir = "/tmp/staging"\ndisk_warning_threshold_pct = 10\n',
            encoding="utf-8",
        )
        cfg = load_config()
        assert cfg.nas.server == "nas.local"
        assert cfg.vm_defaults.ram_mb == 4096
        assert cfg.advanced.disk_warning_threshold_pct == 10


class TestSaveConfig:
    def test_creates_directory_and_writes(self, tmp_home):
        cfg = DEFAULT_CONFIG
        save_config(cfg)
        path = tmp_home / ".config" / "vm-tool" / "config.toml"
        assert path.exists()
        assert "[nas]" in path.read_text(encoding="utf-8")

    def test_roundtrip(self, tmp_home):
        cfg = Config.model_defaults()
        cfg.nas.username = "toto"
        cfg.vm_defaults.ram_mb = 16384
        save_config(cfg)
        loaded = load_config()
        assert loaded.nas.username == "toto"
        assert loaded.vm_defaults.ram_mb == 16384
```

- [ ] **Step 2 : Lancer les tests pour voir l'échec**

```bash
.venv/bin/pytest tests/test_config.py -v
```

Expected : `ImportError`.

- [ ] **Step 3 : Implémenter `config.py`**

```python
"""TOML-backed user configuration at $XDG_CONFIG_HOME/vm-tool/config.toml."""
from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass, field, asdict
from pathlib import Path

import tomli_w


def _config_path() -> Path:
    base = os.environ.get("XDG_CONFIG_HOME") or str(Path.home() / ".config")
    return Path(base) / "vm-tool" / "config.toml"


@dataclass
class NasSection:
    server: str = "192.168.60.2"
    masters_share: str = "hai-vm"
    personal_folder: str = ""
    username: str = ""


@dataclass
class VmDefaultsSection:
    ram_mb: int = 8192
    cpu_cores: int = 4


@dataclass
class AdvancedSection:
    staging_dir: str = "~/.cache/vm-tool/staging"
    disk_warning_threshold_pct: int = 20


@dataclass
class Config:
    nas: NasSection = field(default_factory=NasSection)
    vm_defaults: VmDefaultsSection = field(default_factory=VmDefaultsSection)
    advanced: AdvancedSection = field(default_factory=AdvancedSection)

    @classmethod
    def model_defaults(cls) -> "Config":
        return cls()


DEFAULT_CONFIG = Config.model_defaults()


def load_config() -> Config:
    path = _config_path()
    if not path.exists():
        return Config.model_defaults()
    with path.open("rb") as f:
        data = tomllib.load(f)
    return Config(
        nas=NasSection(**data.get("nas", {})),
        vm_defaults=VmDefaultsSection(**data.get("vm_defaults", {})),
        advanced=AdvancedSection(**data.get("advanced", {})),
    )


def save_config(cfg: Config) -> None:
    path = _config_path()
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("wb") as f:
        tomli_w.dump(asdict(cfg), f)
```

- [ ] **Step 4 : Relancer les tests**

```bash
.venv/bin/pytest tests/test_config.py -v
```

Expected : 5 tests passent.

- [ ] **Step 5 : Commit**

```bash
git add src/vm_tool/config.py tests/test_config.py
git commit -m "feat(config): TOML config load/save with sectioned dataclasses"
```

---

## Task 5 : NAS — wrapper keyring pour credentials

**Files:**
- Create: `src/vm_tool/nas/credentials.py`
- Create: `tests/test_credentials.py`

- [ ] **Step 1 : Écrire les tests**

`tests/test_credentials.py` :
```python
import keyring
import pytest
from keyring.backend import KeyringBackend

from vm_tool.nas.credentials import clear_password, get_password, set_password


class _MemoryBackend(KeyringBackend):
    priority = 1

    def __init__(self) -> None:
        self._store: dict[tuple[str, str], str] = {}

    def set_password(self, service, username, password):
        self._store[(service, username)] = password

    def get_password(self, service, username):
        return self._store.get((service, username))

    def delete_password(self, service, username):
        self._store.pop((service, username), None)


@pytest.fixture(autouse=True)
def memory_keyring(monkeypatch):
    backend = _MemoryBackend()
    monkeypatch.setattr(keyring, "get_keyring", lambda: backend)
    monkeypatch.setattr(keyring, "set_password", backend.set_password)
    monkeypatch.setattr(keyring, "get_password", backend.get_password)
    monkeypatch.setattr(keyring, "delete_password", backend.delete_password)
    yield backend


def test_set_and_get_roundtrip():
    set_password("jtalbourdet", "s3cret")
    assert get_password("jtalbourdet") == "s3cret"


def test_get_returns_none_when_missing():
    assert get_password("unknown") is None


def test_clear_removes_entry():
    set_password("jtalbourdet", "s3cret")
    clear_password("jtalbourdet")
    assert get_password("jtalbourdet") is None
```

- [ ] **Step 2 : Lancer pour voir l'échec**

```bash
.venv/bin/pytest tests/test_credentials.py -v
```

Expected : `ImportError`.

- [ ] **Step 3 : Implémenter `credentials.py`**

```python
"""Store and retrieve the NAS SMB password from the system keyring."""
from __future__ import annotations

import keyring

_SERVICE = "vm-tool-nas"


def set_password(username: str, password: str) -> None:
    keyring.set_password(_SERVICE, username, password)


def get_password(username: str) -> str | None:
    return keyring.get_password(_SERVICE, username)


def clear_password(username: str) -> None:
    keyring.delete_password(_SERVICE, username)
```

- [ ] **Step 4 : Relancer les tests**

```bash
.venv/bin/pytest tests/test_credentials.py -v
```

Expected : 3 tests passent.

- [ ] **Step 5 : Commit**

```bash
git add src/vm_tool/nas/credentials.py tests/test_credentials.py
git commit -m "feat(nas): keyring wrapper for SMB credentials"
```

---

## Task 6 : NAS — mount / unmount / résolution du point de montage

**Files:**
- Create: `src/vm_tool/nas/mount.py`
- Create: `tests/test_mount.py`

**Note** : `gio mount smb://user@server/share` demande le mot de passe interactivement via un helper (stdin si pas d'agent). On passe le mot de passe sur stdin quand nécessaire. Le point de montage résultant est `/run/user/<uid>/gvfs/smb-share:server=<server>,share=<share>,user=<user>/`.

- [ ] **Step 1 : Écrire les tests**

`tests/test_mount.py` :
```python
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
    mount_smb(server="nas", share="hai-vm", username="u", password="p")

    assert calls[0][0][0:2] == ["gio", "mount"]
    assert "smb://u@nas/hai-vm" in calls[0][0]
    # password passed on stdin, not in argv
    assert "p" not in " ".join(calls[0][0])
    assert calls[0][1].get("input", "").startswith("u\n") or "p" in calls[0][1].get("input", "")
```

- [ ] **Step 2 : Lancer pour voir l'échec**

```bash
.venv/bin/pytest tests/test_mount.py -v
```

Expected : `ImportError`.

- [ ] **Step 3 : Implémenter `mount.py`**

```python
"""GVFS mount helpers for the SMB NAS share."""
from __future__ import annotations

import logging
import os
import subprocess
from pathlib import Path

log = logging.getLogger(__name__)


def mount_point_path(server: str, share: str, username: str) -> str:
    uid = os.getuid()
    return (
        f"/run/user/{uid}/gvfs/"
        f"smb-share:server={server},share={share},user={username}"
    )


def is_mounted(server: str, share: str, username: str) -> bool:
    return Path(mount_point_path(server, share, username)).is_dir()


def mount_smb(server: str, share: str, username: str, password: str, *, domain: str = "WORKGROUP") -> None:
    """Mount the SMB share via `gio mount`, sending credentials on stdin."""
    uri = f"smb://{username}@{server}/{share}"
    # gio mount reads lines from stdin in order: user, domain, password.
    stdin_payload = f"{username}\n{domain}\n{password}\n"
    log.info("Mounting %s for %s", uri, username)
    result = subprocess.run(
        ["gio", "mount", uri],
        input=stdin_payload,
        capture_output=True,
        text=True,
    )
    if result.returncode != 0:
        raise RuntimeError(f"gio mount failed: {result.stderr.strip() or result.stdout.strip()}")


def unmount_smb(server: str, share: str, username: str) -> None:
    uri = f"smb://{username}@{server}/{share}"
    subprocess.run(["gio", "mount", "-u", uri], capture_output=True, text=True)
```

- [ ] **Step 4 : Relancer les tests**

```bash
.venv/bin/pytest tests/test_mount.py -v
```

Expected : 4 tests passent.

- [ ] **Step 5 : Commit**

```bash
git add src/vm_tool/nas/mount.py tests/test_mount.py
git commit -m "feat(nas): gio-based SMB mount, unmount, and mount-point helpers"
```

---

## Task 7 : NAS — listing d'un dossier

**Files:**
- Create: `src/vm_tool/nas/listing.py`
- Create: `tests/test_nas_listing.py`

- [ ] **Step 1 : Écrire les tests**

`tests/test_nas_listing.py` :
```python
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
```

- [ ] **Step 2 : Lancer pour voir l'échec**

```bash
.venv/bin/pytest tests/test_nas_listing.py -v
```

Expected : `ImportError`.

- [ ] **Step 3 : Implémenter `listing.py`**

```python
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
```

- [ ] **Step 4 : Relancer les tests**

```bash
.venv/bin/pytest tests/test_nas_listing.py -v
```

Expected : 5 tests passent.

- [ ] **Step 5 : Commit**

```bash
git add src/vm_tool/nas/listing.py tests/test_nas_listing.py
git commit -m "feat(nas): list qcow2 files in a directory"
```

---

## Task 8 : libvirt — listing des images locales

**Files:**
- Create: `src/vm_tool/libvirt_ctrl/images.py`
- Create: `tests/test_images.py`

- [ ] **Step 1 : Écrire les tests**

`tests/test_images.py` :
```python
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
```

- [ ] **Step 2 : Lancer pour voir l'échec**

```bash
.venv/bin/pytest tests/test_images.py -v
```

Expected : `ImportError`.

- [ ] **Step 3 : Implémenter `images.py`**

```python
"""Read-only listing of /var/lib/libvirt/images/ (reuses nas.listing logic)."""
from __future__ import annotations

import logging
import os

from vm_tool.nas.listing import FileEntry

IMAGES_DIR = "/var/lib/libvirt/images"

log = logging.getLogger(__name__)


def list_local_images(directory: str = IMAGES_DIR) -> list[FileEntry]:
    if not os.path.isdir(directory):
        return []
    entries: list[FileEntry] = []
    try:
        with os.scandir(directory) as it:
            for e in it:
                try:
                    if not e.is_file() or not e.name.endswith(".qcow2"):
                        continue
                    stat = e.stat()
                except OSError as err:
                    log.warning("Skipping %s: %s", e.path, err)
                    continue
                entries.append(
                    FileEntry(name=e.name, path=e.path, size=stat.st_size, mtime=stat.st_mtime)
                )
    except OSError as err:
        log.warning("Cannot list %s: %s", directory, err)
        return []
    entries.sort(key=lambda x: x.name)
    return entries
```

- [ ] **Step 4 : Relancer les tests**

```bash
.venv/bin/pytest tests/test_images.py -v
```

Expected : 3 tests passent.

- [ ] **Step 5 : Commit**

```bash
git add src/vm_tool/libvirt_ctrl/images.py tests/test_images.py
git commit -m "feat(libvirt): list qcow2 files under /var/lib/libvirt/images"
```

---

## Task 9 : libvirt — domaines et extraction des chemins de disque

**Files:**
- Create: `src/vm_tool/libvirt_ctrl/domains.py`
- Create: `tests/test_domains.py`

**Note** : On isole `libvirt` derrière une couche de fonctions pures testables avec du XML statique. Pour l'instanciation réelle de la connexion (`libvirt.open("qemu:///system")`), elle est gérée par `MainWindow` et passée en paramètre.

- [ ] **Step 1 : Écrire les tests**

`tests/test_domains.py` :
```python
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
        assert info.all_disks == [
            "/var/lib/libvirt/images/win11-ISMA.qcow2",
            "/var/lib/libvirt/images/win11-ISMA-data.qcow2",
        ]
```

- [ ] **Step 2 : Lancer pour voir l'échec**

```bash
.venv/bin/pytest tests/test_domains.py -v
```

Expected : `ImportError`.

- [ ] **Step 3 : Implémenter `domains.py`**

```python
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
```

Note : `Any` sur `conn` est intentionnel — on teste avec des fakes, on n'impose pas l'import de `libvirt` dans le test.

- [ ] **Step 4 : Relancer les tests**

```bash
.venv/bin/pytest tests/test_domains.py -v
```

Expected : 5 tests passent.

- [ ] **Step 5 : Commit**

```bash
git add src/vm_tool/libvirt_ctrl/domains.py tests/test_domains.py
git commit -m "feat(libvirt): domain info and disk-path extraction from XML"
```

---

## Task 10 : Détection des orphelins

**Files:**
- Create: `src/vm_tool/libvirt_ctrl/orphans.py`
- Create: `tests/test_orphans.py`

- [ ] **Step 1 : Écrire les tests**

`tests/test_orphans.py` :
```python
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
```

- [ ] **Step 2 : Lancer pour voir l'échec**

```bash
.venv/bin/pytest tests/test_orphans.py -v
```

Expected : `ImportError`.

- [ ] **Step 3 : Implémenter `orphans.py`**

```python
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
```

- [ ] **Step 4 : Relancer les tests**

```bash
.venv/bin/pytest tests/test_orphans.py -v
```

Expected : 4 tests passent.

- [ ] **Step 5 : Commit**

```bash
git add src/vm_tool/libvirt_ctrl/orphans.py tests/test_orphans.py
git commit -m "feat(libvirt): orphan detection via image/domain cross-reference"
```

---

## Task 11 : Helper bash root + policy polkit

**Files:**
- Create: `helper/vm-tool-helper`
- Create: `polkit/com.hexa-ai.vm-tool.policy`

- [ ] **Step 1 : Écrire le helper**

`helper/vm-tool-helper` :
```bash
#!/usr/bin/env bash
# Root helper for vm-tool. Whitelisted actions on /var/lib/libvirt/images/ only.
# Invoked exclusively via pkexec — never run directly.
set -euo pipefail

IMAGES_DIR="/var/lib/libvirt/images"
SAFE_NAME='^[a-zA-Z0-9_-]{1,64}\.qcow2$'

usage() {
  echo "usage: $0 <move-to-images|copy-from-images|delete-in-images> ARGS" >&2
  exit 2
}

[[ $# -lt 1 ]] && usage
action="$1"; shift

case "$action" in
  move-to-images)
    # args: <absolute_source_path> <destination_filename_in_images>
    [[ $# -ne 2 ]] && { echo "move-to-images needs 2 args" >&2; exit 2; }
    src="$1"; dst_name="$2"
    [[ "$dst_name" =~ $SAFE_NAME ]] || { echo "nom de destination invalide" >&2; exit 2; }
    [[ -f "$src" ]] || { echo "source introuvable: $src" >&2; exit 2; }
    [[ "$src" = /* ]] || { echo "source doit être un chemin absolu" >&2; exit 2; }
    mv -- "$src" "$IMAGES_DIR/$dst_name"
    chown root:root "$IMAGES_DIR/$dst_name"
    chmod 600 "$IMAGES_DIR/$dst_name"
    ;;

  copy-from-images)
    # args: <source_filename_in_images> <destination_absolute_path_under_home>
    [[ $# -ne 2 ]] && { echo "copy-from-images needs 2 args" >&2; exit 2; }
    name="$1"; dst="$2"
    [[ "$name" =~ $SAFE_NAME ]] || { echo "nom source invalide" >&2; exit 2; }
    [[ "$dst" = /home/* ]] || { echo "destination doit être sous /home" >&2; exit 2; }
    [[ -f "$IMAGES_DIR/$name" ]] || { echo "source introuvable: $name" >&2; exit 2; }
    cp -- "$IMAGES_DIR/$name" "$dst"
    owner="$(stat -c '%u:%g' "$(dirname "$dst")")"
    chown "$owner" "$dst"
    ;;

  delete-in-images)
    # args: <filename1> <filename2> ...
    [[ $# -lt 1 ]] && { echo "delete-in-images needs at least 1 arg" >&2; exit 2; }
    for name in "$@"; do
      [[ "$name" =~ $SAFE_NAME ]] || { echo "nom invalide: $name" >&2; exit 2; }
      rm -f -- "$IMAGES_DIR/$name"
    done
    ;;

  *)
    echo "action inconnue: $action" >&2
    exit 2
    ;;
esac
```

- [ ] **Step 2 : Écrire la policy polkit**

`polkit/com.hexa-ai.vm-tool.policy` :
```xml
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE policyconfig PUBLIC
 "-//freedesktop//DTD PolicyKit Policy Configuration 1.0//EN"
 "http://www.freedesktop.org/standards/PolicyKit/1/policyconfig.dtd">
<policyconfig>
  <vendor>hexa-ai</vendor>
  <vendor_url>https://hexa-ai.fr</vendor_url>

  <action id="com.hexa-ai.vm-tool.helper">
    <description>Gestion des images de VM (copie, déplacement, suppression dans /var/lib/libvirt/images)</description>
    <message>vm-tool a besoin d'accéder à /var/lib/libvirt/images</message>
    <icon_name>drive-multidisk</icon_name>
    <defaults>
      <allow_any>auth_admin_keep</allow_any>
      <allow_inactive>auth_admin_keep</allow_inactive>
      <allow_active>auth_admin_keep</allow_active>
    </defaults>
    <annotate key="org.freedesktop.policykit.exec.path">/usr/local/libexec/vm-tool-helper</annotate>
    <annotate key="org.freedesktop.policykit.exec.argv1">--</annotate>
  </action>
</policyconfig>
```

- [ ] **Step 3 : Rendre le helper exécutable**

```bash
chmod +x helper/vm-tool-helper
```

- [ ] **Step 4 : Vérifier la syntaxe du helper**

```bash
bash -n helper/vm-tool-helper
```

Expected : aucune sortie (script valide).

- [ ] **Step 5 : Commit**

```bash
git add helper/ polkit/
git commit -m "feat(security): root helper with whitelisted paths and polkit policy"
```

---

## Task 12 : Wrapper Python pour pkexec

**Files:**
- Create: `src/vm_tool/libvirt_ctrl/helper.py`
- Create: `tests/test_helper_cmdline.py`

- [ ] **Step 1 : Écrire les tests**

`tests/test_helper_cmdline.py` :
```python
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
```

- [ ] **Step 2 : Lancer pour voir l'échec**

```bash
.venv/bin/pytest tests/test_helper_cmdline.py -v
```

Expected : `ImportError`.

- [ ] **Step 3 : Implémenter `helper.py`**

```python
"""Python-side wrapper around the whitelisted root helper, invoked via pkexec."""
from __future__ import annotations

import logging
import subprocess

HELPER_PATH = "/usr/local/libexec/vm-tool-helper"

log = logging.getLogger(__name__)


class HelperError(RuntimeError):
    def __init__(self, message: str, *, cancelled: bool = False, returncode: int = 0):
        super().__init__(message)
        self.cancelled = cancelled
        self.returncode = returncode


def build_command(action: str, *args: str) -> list[str]:
    return ["pkexec", HELPER_PATH, action, *args]


def call_helper(action: str, *args: str) -> None:
    cmd = build_command(action, *args)
    log.info("Running helper: %s", " ".join(cmd))
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode == 0:
        return
    cancelled = result.returncode in (126, 127)
    msg = result.stderr.strip() or result.stdout.strip() or f"rc={result.returncode}"
    log.error("Helper failed (%s): %s", result.returncode, msg)
    raise HelperError(msg, cancelled=cancelled, returncode=result.returncode)
```

- [ ] **Step 4 : Relancer les tests**

```bash
.venv/bin/pytest tests/test_helper_cmdline.py -v
```

Expected : 6 tests passent.

- [ ] **Step 5 : Commit**

```bash
git add src/vm_tool/libvirt_ctrl/helper.py tests/test_helper_cmdline.py
git commit -m "feat(security): pkexec wrapper with cancellation detection"
```

---

## Task 13 : Worker QThread — copie avec progression

**Files:**
- Create: `src/vm_tool/workers/copy.py`

**Note** : Pas de test unitaire GUI/Qt. La logique pure de copie chunked est suffisamment triviale ; la fiabilité se valide manuellement sur fichier réel à la fin.

- [ ] **Step 1 : Implémenter `workers/copy.py`**

```python
"""QThread that copies a large file in chunks, emitting progress signals."""
from __future__ import annotations

import logging
import os
import time
from pathlib import Path

from PySide6.QtCore import QThread, Signal

log = logging.getLogger(__name__)

CHUNK_SIZE = 64 * 1024 * 1024  # 64 MiB


class CopyWorker(QThread):
    """Copy src → dst with chunked IO and progress signals."""

    progress = Signal(int, int, float)  # bytes_copied, total_bytes, speed_bytes_per_sec
    finished_ok = Signal()
    failed = Signal(str)

    def __init__(self, src: str, dst: str, parent=None):
        super().__init__(parent)
        self._src = src
        self._dst = dst
        self._cancel = False

    def cancel(self) -> None:
        self._cancel = True

    def run(self) -> None:  # noqa: D401
        src, dst = self._src, self._dst
        try:
            total = os.path.getsize(src)
            Path(dst).parent.mkdir(parents=True, exist_ok=True)
            copied = 0
            start = time.monotonic()
            with open(src, "rb") as fin, open(dst, "wb") as fout:
                while True:
                    if self._cancel:
                        log.info("Copy cancelled by user: %s -> %s", src, dst)
                        try:
                            os.remove(dst)
                        except OSError:
                            pass
                        self.failed.emit("Annulé par l'utilisateur")
                        return
                    buf = fin.read(CHUNK_SIZE)
                    if not buf:
                        break
                    fout.write(buf)
                    copied += len(buf)
                    elapsed = max(time.monotonic() - start, 1e-6)
                    self.progress.emit(copied, total, copied / elapsed)
            log.info("Copy OK: %s -> %s (%d bytes)", src, dst, total)
            self.finished_ok.emit()
        except OSError as e:
            log.exception("Copy failed")
            self.failed.emit(str(e))
```

- [ ] **Step 2 : Vérifier l'import**

```bash
.venv/bin/python -c "from vm_tool.workers.copy import CopyWorker; print(CopyWorker)"
```

Expected : affiche `<class 'vm_tool.workers.copy.CopyWorker'>`.

- [ ] **Step 3 : Commit**

```bash
git add src/vm_tool/workers/copy.py
git commit -m "feat(workers): chunked copy QThread with progress signals and cancel"
```

---

## Task 14 : Worker QThread — suppression batch

**Files:**
- Create: `src/vm_tool/workers/delete.py`

- [ ] **Step 1 : Implémenter `workers/delete.py`**

```python
"""QThread that deletes a batch of /var/lib/libvirt/images/*.qcow2 files via the root helper."""
from __future__ import annotations

import logging

from PySide6.QtCore import QThread, Signal

from vm_tool.libvirt_ctrl.helper import HelperError, call_helper

log = logging.getLogger(__name__)


class DeleteWorker(QThread):
    finished_ok = Signal(int)  # count deleted
    failed = Signal(str, bool)  # message, cancelled

    def __init__(self, filenames: list[str], parent=None):
        super().__init__(parent)
        self._filenames = filenames

    def run(self) -> None:
        try:
            call_helper("delete-in-images", *self._filenames)
            log.info("Deleted %d files", len(self._filenames))
            self.finished_ok.emit(len(self._filenames))
        except HelperError as e:
            self.failed.emit(str(e), e.cancelled)
```

- [ ] **Step 2 : Vérifier l'import**

```bash
.venv/bin/python -c "from vm_tool.workers.delete import DeleteWorker; print(DeleteWorker)"
```

- [ ] **Step 3 : Commit**

```bash
git add src/vm_tool/workers/delete.py
git commit -m "feat(workers): batch delete QThread via pkexec helper"
```

---

## Task 15 : Widgets réutilisables — jauge de disque et indicateur NAS

**Files:**
- Create: `src/vm_tool/ui/widgets/disk_gauge.py`
- Create: `src/vm_tool/ui/widgets/nas_indicator.py`

- [ ] **Step 1 : Écrire `disk_gauge.py`**

```python
"""Horizontal progress bar showing / free space, with warning threshold."""
from __future__ import annotations

import shutil

from PySide6.QtCore import QTimer
from PySide6.QtWidgets import QLabel, QProgressBar, QVBoxLayout, QWidget


class DiskGauge(QWidget):
    def __init__(self, path: str = "/", warning_pct: int = 20, parent=None):
        super().__init__(parent)
        self._path = path
        self._warning_pct = warning_pct

        self._label = QLabel()
        self._bar = QProgressBar()
        self._bar.setRange(0, 100)

        layout = QVBoxLayout(self)
        layout.setContentsMargins(0, 0, 0, 0)
        layout.addWidget(self._label)
        layout.addWidget(self._bar)

        self._timer = QTimer(self)
        self._timer.setInterval(5000)
        self._timer.timeout.connect(self.refresh)
        self._timer.start()
        self.refresh()

    def refresh(self) -> None:
        usage = shutil.disk_usage(self._path)
        pct_used = int(usage.used * 100 / usage.total)
        pct_free = 100 - pct_used
        gb_free = usage.free // (1024 ** 3)
        gb_total = usage.total // (1024 ** 3)
        warning = pct_free < self._warning_pct
        prefix = "⚠ " if warning else ""
        self._label.setText(f"{prefix}{self._path} : {gb_free} Go libres / {gb_total} Go")
        self._bar.setValue(pct_used)
```

- [ ] **Step 2 : Écrire `nas_indicator.py`**

```python
"""LED-style status indicator for NAS connection."""
from __future__ import annotations

from PySide6.QtWidgets import QLabel


class NasIndicator(QLabel):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.set_disconnected()

    def set_connected(self) -> None:
        self.setText("● NAS connecté")
        self.setStyleSheet("color: #2a8; font-weight: bold;")

    def set_disconnected(self) -> None:
        self.setText("● NAS déconnecté")
        self.setStyleSheet("color: #c44; font-weight: bold;")
```

- [ ] **Step 3 : Vérifier les imports**

```bash
.venv/bin/python -c "from vm_tool.ui.widgets.disk_gauge import DiskGauge; from vm_tool.ui.widgets.nas_indicator import NasIndicator"
```

Expected : aucune erreur.

- [ ] **Step 4 : Commit**

```bash
git add src/vm_tool/ui/widgets/disk_gauge.py src/vm_tool/ui/widgets/nas_indicator.py
git commit -m "feat(ui): disk-usage gauge and NAS connection indicator widgets"
```

---

## Task 16 : Fenêtre principale, onglets, barre de statut

**Files:**
- Create: `src/vm_tool/ui/main_window.py`
- Create: `src/vm_tool/ui/progress_dialog.py`

- [ ] **Step 1 : Écrire `progress_dialog.py`**

```python
"""Reusable modal progress dialog driven by signals from worker threads."""
from __future__ import annotations

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QDialog, QLabel, QProgressBar, QPushButton, QVBoxLayout


class ProgressDialog(QDialog):
    def __init__(self, title: str, parent=None):
        super().__init__(parent)
        self.setWindowTitle(title)
        self.setModal(True)
        self.setMinimumWidth(420)

        self._label = QLabel("Préparation…")
        self._bar = QProgressBar()
        self._bar.setRange(0, 100)
        self._cancel_btn = QPushButton("Annuler")

        layout = QVBoxLayout(self)
        layout.addWidget(self._label)
        layout.addWidget(self._bar)
        layout.addWidget(self._cancel_btn, alignment=Qt.AlignRight)

    def set_progress(self, copied: int, total: int, speed_bps: float) -> None:
        pct = int(copied * 100 / total) if total else 0
        copied_gb = copied / (1024 ** 3)
        total_gb = total / (1024 ** 3)
        speed_mb = speed_bps / (1024 ** 2)
        remaining = (total - copied) / speed_bps if speed_bps > 0 else 0
        mins, secs = divmod(int(remaining), 60)
        self._bar.setValue(pct)
        self._label.setText(
            f"{copied_gb:.1f} / {total_gb:.1f} Go — {speed_mb:.1f} Mo/s — ETA {mins:02d}:{secs:02d}"
        )

    def cancel_button(self) -> QPushButton:
        return self._cancel_btn
```

- [ ] **Step 2 : Écrire `main_window.py`**

```python
"""Main application window: header, three tabs, status bar."""
from __future__ import annotations

import logging
import os
import subprocess
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QPushButton,
    QStatusBar,
    QTabWidget,
    QWidget,
)

from vm_tool.config import Config, load_config
from vm_tool.nas import mount as nas_mount
from vm_tool.ui.widgets.disk_gauge import DiskGauge
from vm_tool.ui.widgets.nas_indicator import NasIndicator
from vm_tool.ui.restore_tab import RestoreTab
from vm_tool.ui.backup_tab import BackupTab
from vm_tool.ui.maintenance_tab import MaintenanceTab
from vm_tool.ui.settings_dialog import SettingsDialog

log = logging.getLogger(__name__)


class MainWindow(QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("vm-tool")
        self.resize(900, 650)

        self.config: Config = load_config()
        self._libvirt_conn = self._open_libvirt()

        header = QWidget()
        header_layout = QHBoxLayout(header)
        header_layout.setContentsMargins(0, 0, 0, 0)
        header_layout.addWidget(QLabel("<h2>vm-tool</h2>"))
        header_layout.addStretch()
        self.nas_indicator = NasIndicator()
        header_layout.addWidget(self.nas_indicator)
        settings_btn = QPushButton("⚙ Paramètres")
        settings_btn.clicked.connect(self._open_settings)
        header_layout.addWidget(settings_btn)

        self.tabs = QTabWidget()
        self.restore_tab = RestoreTab(self)
        self.backup_tab = BackupTab(self)
        self.maintenance_tab = MaintenanceTab(self)
        self.tabs.addTab(self.restore_tab, "Restauration")
        self.tabs.addTab(self.backup_tab, "Sauvegarde")
        self.tabs.addTab(self.maintenance_tab, "Maintenance")

        central = QWidget()
        from PySide6.QtWidgets import QVBoxLayout
        central_layout = QVBoxLayout(central)
        central_layout.addWidget(header)
        central_layout.addWidget(self.tabs)
        self.setCentralWidget(central)

        sb = QStatusBar()
        self.disk_gauge = DiskGauge(
            path="/", warning_pct=self.config.advanced.disk_warning_threshold_pct
        )
        sb.addWidget(self.disk_gauge, 1)
        logs_btn = QPushButton("Voir les logs")
        logs_btn.clicked.connect(self._open_logs)
        sb.addPermanentWidget(logs_btn)
        self.setStatusBar(sb)

        self._refresh_nas_status()

    # ----- helpers -----

    def _open_libvirt(self):
        import libvirt

        try:
            return libvirt.open("qemu:///system")
        except libvirt.libvirtError:
            log.exception("libvirt.open failed")
            return None

    def _open_settings(self) -> None:
        dlg = SettingsDialog(self.config, self)
        if dlg.exec():
            self.config = dlg.result_config
            self._refresh_nas_status()

    def _open_logs(self) -> None:
        state = os.environ.get("XDG_STATE_HOME") or str(Path.home() / ".local" / "state")
        path = Path(state) / "vm-tool" / "vm-tool.log"
        subprocess.Popen(["xdg-open", str(path)])

    def _refresh_nas_status(self) -> None:
        c = self.config.nas
        if c.username and nas_mount.is_mounted(c.server, c.masters_share, c.username):
            self.nas_indicator.set_connected()
        else:
            self.nas_indicator.set_disconnected()

    # ----- public API for tabs -----

    def libvirt_conn(self):
        return self._libvirt_conn
```

- [ ] **Step 3 : Créer stubs des 3 onglets (contenu minimal pour que l'import fonctionne)**

`src/vm_tool/ui/restore_tab.py` :
```python
from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget


class RestoreTab(QWidget):
    def __init__(self, main_window, parent=None):
        super().__init__(parent)
        self._main = main_window
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("Onglet Restauration (à implémenter)"))
```

`src/vm_tool/ui/backup_tab.py` :
```python
from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget


class BackupTab(QWidget):
    def __init__(self, main_window, parent=None):
        super().__init__(parent)
        self._main = main_window
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("Onglet Sauvegarde (à implémenter)"))
```

`src/vm_tool/ui/maintenance_tab.py` :
```python
from PySide6.QtWidgets import QLabel, QVBoxLayout, QWidget


class MaintenanceTab(QWidget):
    def __init__(self, main_window, parent=None):
        super().__init__(parent)
        self._main = main_window
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("Onglet Maintenance (à implémenter)"))
```

`src/vm_tool/ui/settings_dialog.py` stub :
```python
from PySide6.QtWidgets import QDialog, QLabel, QVBoxLayout

from vm_tool.config import Config


class SettingsDialog(QDialog):
    def __init__(self, config: Config, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Paramètres")
        self.result_config = config
        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("Dialog paramètres (à implémenter)"))
```

- [ ] **Step 4 : Lancer l'application**

```bash
.venv/bin/vm-tool
```

Expected : fenêtre s'affiche avec 3 onglets (contenu "à implémenter"), header avec titre, indicateur NAS rouge, bouton paramètres. Fermer avec la croix.

- [ ] **Step 5 : Commit**

```bash
git add src/vm_tool/ui/main_window.py src/vm_tool/ui/progress_dialog.py \
        src/vm_tool/ui/restore_tab.py src/vm_tool/ui/backup_tab.py \
        src/vm_tool/ui/maintenance_tab.py src/vm_tool/ui/settings_dialog.py
git commit -m "feat(ui): main window with tabs, header, status bar and widget stubs"
```

---

## Task 17 : Dialog Paramètres complet

**Files:**
- Modify: `src/vm_tool/ui/settings_dialog.py`

- [ ] **Step 1 : Implémenter le dialog complet**

```python
"""Settings dialog: NAS credentials, VM defaults, advanced options."""
from __future__ import annotations

from copy import deepcopy

from PySide6.QtWidgets import (
    QCheckBox,
    QDialog,
    QDialogButtonBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
)

from vm_tool.config import Config, save_config
from vm_tool.nas import credentials as nas_credentials
from vm_tool.nas import mount as nas_mount


class SettingsDialog(QDialog):
    def __init__(self, config: Config, parent=None):
        super().__init__(parent)
        self.setWindowTitle("Paramètres")
        self.setMinimumWidth(460)
        self.result_config: Config = deepcopy(config)

        # NAS group
        nas_box = QGroupBox("NAS")
        self.server = QLineEdit(config.nas.server)
        self.masters = QLineEdit(config.nas.masters_share)
        self.personal = QLineEdit(config.nas.personal_folder)
        self.username = QLineEdit(config.nas.username)
        self.password = QLineEdit()
        self.password.setEchoMode(QLineEdit.Password)
        existing = nas_credentials.get_password(config.nas.username) if config.nas.username else None
        if existing:
            self.password.setPlaceholderText("●●●●●●●● (stocké)")
        self.store_pw = QCheckBox("Stocker dans le keyring")
        self.store_pw.setChecked(True)
        self.test_btn = QPushButton("Tester la connexion")
        self.test_btn.clicked.connect(self._test_connection)

        nas_form = QFormLayout()
        nas_form.addRow("Serveur :", self.server)
        nas_form.addRow("Partage Masters :", self.masters)
        nas_form.addRow("Dossier perso :", self.personal)
        nas_form.addRow("Utilisateur :", self.username)
        pw_row = QHBoxLayout()
        pw_row.addWidget(self.password)
        pw_row.addWidget(self.store_pw)
        nas_form.addRow("Mot de passe :", pw_row)
        nas_form.addRow(self.test_btn)
        nas_box.setLayout(nas_form)

        # VM defaults
        defaults_box = QGroupBox("VM par défaut")
        self.ram = QSpinBox()
        self.ram.setRange(1024, 65536)
        self.ram.setSingleStep(512)
        self.ram.setSuffix(" Mo")
        self.ram.setValue(config.vm_defaults.ram_mb)
        self.cpu = QSpinBox()
        self.cpu.setRange(1, 32)
        self.cpu.setValue(config.vm_defaults.cpu_cores)
        dform = QFormLayout()
        dform.addRow("RAM :", self.ram)
        dform.addRow("CPU :", self.cpu)
        defaults_box.setLayout(dform)

        # Advanced
        adv_box = QGroupBox("Avancé")
        self.staging = QLineEdit(config.advanced.staging_dir)
        self.threshold = QSpinBox()
        self.threshold.setRange(1, 90)
        self.threshold.setSuffix(" %")
        self.threshold.setValue(config.advanced.disk_warning_threshold_pct)
        aform = QFormLayout()
        aform.addRow("Dossier staging :", self.staging)
        aform.addRow("Seuil alerte disque :", self.threshold)
        adv_box.setLayout(aform)

        buttons = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        buttons.accepted.connect(self._accept)
        buttons.rejected.connect(self.reject)

        layout = QVBoxLayout(self)
        layout.addWidget(nas_box)
        layout.addWidget(defaults_box)
        layout.addWidget(adv_box)
        layout.addWidget(buttons)

    def _test_connection(self) -> None:
        pw = self.password.text() or (
            nas_credentials.get_password(self.username.text()) or ""
        )
        try:
            nas_mount.mount_smb(
                server=self.server.text(),
                share=self.masters.text(),
                username=self.username.text(),
                password=pw,
            )
        except Exception as e:
            QMessageBox.critical(self, "Échec", f"Impossible de monter : {e}")
            return
        QMessageBox.information(self, "Succès", "NAS accessible.")

    def _accept(self) -> None:
        cfg = self.result_config
        cfg.nas.server = self.server.text().strip()
        cfg.nas.masters_share = self.masters.text().strip()
        cfg.nas.personal_folder = self.personal.text().strip()
        cfg.nas.username = self.username.text().strip()
        cfg.vm_defaults.ram_mb = self.ram.value()
        cfg.vm_defaults.cpu_cores = self.cpu.value()
        cfg.advanced.staging_dir = self.staging.text().strip()
        cfg.advanced.disk_warning_threshold_pct = self.threshold.value()

        if self.store_pw.isChecked() and cfg.nas.username and self.password.text():
            nas_credentials.set_password(cfg.nas.username, self.password.text())

        save_config(cfg)
        self.accept()
```

- [ ] **Step 2 : Lancer l'app et ouvrir Paramètres**

```bash
.venv/bin/vm-tool
```

Expected : clic sur `⚙ Paramètres` ouvre le dialog avec tous les champs. Annuler ferme sans sauver. OK écrit le fichier de config.

- [ ] **Step 3 : Vérifier la persistence**

```bash
cat ~/.config/vm-tool/config.toml
```

Expected : le fichier existe avec les valeurs saisies.

- [ ] **Step 4 : Commit**

```bash
git add src/vm_tool/ui/settings_dialog.py
git commit -m "feat(ui): complete settings dialog with NAS test, VM defaults, advanced"
```

---

## Task 18 : Onglet Restauration (NAS → local)

**Files:**
- Modify: `src/vm_tool/ui/restore_tab.py`
- Create: `src/vm_tool/libvirt_ctrl/virt_manager.py` (laissé incomplet ici, complété en Task 20)

- [ ] **Step 1 : Stub de `virt_manager.py`**

`src/vm_tool/libvirt_ctrl/virt_manager.py` :
```python
"""virt-install / virt-manager launchers. Full logic in Task 20."""
from __future__ import annotations


def define_vm_via_virt_install(
    *, name: str, disk_path: str, ram_mb: int, cpu_cores: int
) -> None:
    raise NotImplementedError("Implemented in Task 20")


def open_virt_manager_wizard(*, disk_path: str, ram_mb: int, cpu_cores: int) -> None:
    raise NotImplementedError("Implemented in Task 20")
```

- [ ] **Step 2 : Implémenter l'onglet Restauration**

```python
"""Restore tab: NAS → local /var/lib/libvirt/images."""
from __future__ import annotations

import logging
import os
import shutil
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QButtonGroup,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QRadioButton,
    QSpinBox,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from vm_tool.libvirt_ctrl.domains import lookup_domain
from vm_tool.libvirt_ctrl.helper import HelperError, call_helper
from vm_tool.libvirt_ctrl.images import IMAGES_DIR
from vm_tool.libvirt_ctrl import virt_manager as vm_integration
from vm_tool.nas import listing as nas_listing
from vm_tool.nas import mount as nas_mount
from vm_tool.naming import is_valid_vm_name, sanitize_vm_name
from vm_tool.ui.progress_dialog import ProgressDialog
from vm_tool.workers.copy import CopyWorker

log = logging.getLogger(__name__)


class RestoreTab(QWidget):
    def __init__(self, main_window, parent=None):
        super().__init__(parent)
        self._main = main_window
        self._build_ui()
        self.refresh_listing()

    def _build_ui(self) -> None:
        # Source
        src_box = QGroupBox("Source NAS")
        self.radio_masters = QRadioButton("Masters (commun)")
        self.radio_perso = QRadioButton("Mes VM personnelles")
        self.radio_masters.setChecked(True)
        src_group = QButtonGroup(self)
        src_group.addButton(self.radio_masters)
        src_group.addButton(self.radio_perso)
        self.radio_masters.toggled.connect(self.refresh_listing)

        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["Nom", "Taille", "Modifié"])
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.table.itemSelectionChanged.connect(self._on_selection_changed)

        refresh_btn = QPushButton("Rafraîchir")
        refresh_btn.clicked.connect(self.refresh_listing)

        src_layout = QVBoxLayout(src_box)
        row = QHBoxLayout()
        row.addWidget(self.radio_masters)
        row.addWidget(self.radio_perso)
        row.addStretch()
        row.addWidget(refresh_btn)
        src_layout.addLayout(row)
        src_layout.addWidget(self.table)

        # Destination
        dst_box = QGroupBox("Destination")
        self.name_edit = QLineEdit()
        self.name_edit.textChanged.connect(self._on_name_changed)
        self.space_label = QLabel()
        dform = QFormLayout(dst_box)
        dform.addRow("Nom de la VM :", self.name_edit)
        dform.addRow(self.space_label)

        # Config VM (hybride)
        self.cfg_box = QGroupBox("Configuration VM")
        self.cfg_info = QLabel()
        self.ram_spin = QSpinBox()
        self.ram_spin.setRange(1024, 65536)
        self.ram_spin.setSingleStep(512)
        self.ram_spin.setSuffix(" Mo")
        self.cpu_spin = QSpinBox()
        self.cpu_spin.setRange(1, 32)
        cfg_form = QFormLayout(self.cfg_box)
        cfg_form.addRow(self.cfg_info)
        cfg_form.addRow("RAM :", self.ram_spin)
        cfg_form.addRow("CPU :", self.cpu_spin)

        # Actions
        self.restore_btn = QPushButton("Restaurer ▶")
        self.restore_btn.setEnabled(False)
        self.restore_btn.clicked.connect(self._on_restore)
        actions = QHBoxLayout()
        actions.addStretch()
        actions.addWidget(self.restore_btn)

        root = QVBoxLayout(self)
        root.addWidget(src_box, 1)
        root.addWidget(dst_box)
        root.addWidget(self.cfg_box)
        root.addLayout(actions)

    # ----- listing -----

    def _current_mount_dir(self) -> str | None:
        cfg = self._main.config.nas
        if not cfg.username:
            return None
        if self.radio_masters.isChecked():
            share = cfg.masters_share
        else:
            share = cfg.personal_folder
        if not share:
            return None
        if not nas_mount.is_mounted(cfg.server, share, cfg.username):
            return None
        return nas_mount.mount_point_path(cfg.server, share, cfg.username)

    def refresh_listing(self) -> None:
        self.table.setRowCount(0)
        mount = self._current_mount_dir()
        if not mount:
            self.table.setRowCount(1)
            self.table.setItem(0, 0, QTableWidgetItem("NAS non monté — ouvrir Paramètres"))
            self.table.item(0, 0).setFlags(Qt.ItemIsEnabled)
            return
        for entry in nas_listing.list_qcow2_files(mount):
            row = self.table.rowCount()
            self.table.insertRow(row)
            self.table.setItem(row, 0, QTableWidgetItem(entry.name))
            gb = entry.size / (1024 ** 3)
            self.table.setItem(row, 1, QTableWidgetItem(f"{gb:.1f} Go"))
            from datetime import datetime
            ts = datetime.fromtimestamp(entry.mtime).strftime("%Y-%m-%d")
            self.table.setItem(row, 2, QTableWidgetItem(ts))
            # stash path on the first cell
            self.table.item(row, 0).setData(Qt.UserRole, entry.path)
            self.table.item(row, 0).setData(Qt.UserRole + 1, entry.size)

    # ----- selection handling -----

    def _on_selection_changed(self) -> None:
        row = self.table.currentRow()
        if row < 0:
            return
        name_item = self.table.item(row, 0)
        if name_item is None:
            return
        self.name_edit.setText(sanitize_vm_name(name_item.text()))

    def _on_name_changed(self) -> None:
        name = self.name_edit.text().strip()
        valid = is_valid_vm_name(name)
        # Space check
        size = self._selected_size()
        if size:
            usage = shutil.disk_usage(os.path.dirname(IMAGES_DIR))
            need_gb = size / (1024 ** 3)
            free_gb = usage.free / (1024 ** 3)
            ok = usage.free >= size
            icon = "✓" if ok else "⚠"
            self.space_label.setText(
                f"{icon} Requis : {need_gb:.1f} Go — Dispo : {free_gb:.1f} Go"
            )
        else:
            self.space_label.setText("")

        # Hybrid config
        conn = self._main.libvirt_conn()
        existing = None
        if conn and valid:
            existing = lookup_domain(conn, name)
        if existing:
            self.cfg_info.setText(
                "ℹ La VM existe déjà dans libvirt. Le disque actuel sera remplacé."
            )
            self.ram_spin.setEnabled(False)
            self.cpu_spin.setEnabled(False)
        else:
            self.cfg_info.setText(
                "ℹ Aucune définition libvirt — la VM sera créée avec les paramètres ci-dessous."
            )
            self.ram_spin.setEnabled(True)
            self.cpu_spin.setEnabled(True)
            self.ram_spin.setValue(self._main.config.vm_defaults.ram_mb)
            self.cpu_spin.setValue(self._main.config.vm_defaults.cpu_cores)

        size_ok = bool(size) and (shutil.disk_usage(os.path.dirname(IMAGES_DIR)).free >= size)
        self.restore_btn.setEnabled(valid and bool(size) and size_ok)

    def _selected_size(self) -> int:
        row = self.table.currentRow()
        if row < 0:
            return 0
        item = self.table.item(row, 0)
        if item is None:
            return 0
        return int(item.data(Qt.UserRole + 1) or 0)

    def _selected_path(self) -> str:
        row = self.table.currentRow()
        item = self.table.item(row, 0)
        return str(item.data(Qt.UserRole))

    # ----- restore action -----

    def _on_restore(self) -> None:
        name = self.name_edit.text().strip()
        src = self._selected_path()
        staging_dir = Path(os.path.expanduser(self._main.config.advanced.staging_dir))
        staging_dir.mkdir(parents=True, exist_ok=True)
        staged = staging_dir / f"{name}.qcow2"

        # Overwrite check
        final_path = f"{IMAGES_DIR}/{name}.qcow2"
        if os.path.exists(final_path):
            btn = QMessageBox.question(
                self,
                "Fichier existant",
                f"{final_path} existe déjà. Écraser ?",
                QMessageBox.Yes | QMessageBox.No,
            )
            if btn != QMessageBox.Yes:
                return

        self._dlg = ProgressDialog("Restauration", self)
        self._worker = CopyWorker(src, str(staged), self)
        self._worker.progress.connect(self._dlg.set_progress)
        self._worker.finished_ok.connect(lambda: self._on_copy_done(str(staged), name))
        self._worker.failed.connect(self._on_copy_failed)
        self._dlg.cancel_button().clicked.connect(self._worker.cancel)
        self._worker.start()
        self._dlg.exec()

    def _on_copy_done(self, staged: str, name: str) -> None:
        self._dlg.close()
        try:
            call_helper("move-to-images", staged, f"{name}.qcow2")
        except HelperError as e:
            QMessageBox.warning(
                self,
                "Annulé" if e.cancelled else "Échec",
                str(e),
            )
            return

        conn = self._main.libvirt_conn()
        existing = lookup_domain(conn, name) if conn else None
        if existing:
            QMessageBox.information(
                self,
                "Terminé",
                f"VM {name} prête. Ouvrir Virt-Manager pour démarrer.",
            )
        else:
            try:
                vm_integration.define_vm_via_virt_install(
                    name=name,
                    disk_path=f"{IMAGES_DIR}/{name}.qcow2",
                    ram_mb=self.ram_spin.value(),
                    cpu_cores=self.cpu_spin.value(),
                )
                QMessageBox.information(
                    self,
                    "Terminé",
                    f"VM {name} définie. Ouvrir Virt-Manager pour démarrer.",
                )
            except Exception as e:
                log.exception("virt-install failed; falling back to wizard")
                QMessageBox.warning(
                    self,
                    "Assistant manuel",
                    f"virt-install a échoué ({e}). Ouverture de l'assistant Virt-Manager.",
                )
                vm_integration.open_virt_manager_wizard(
                    disk_path=f"{IMAGES_DIR}/{name}.qcow2",
                    ram_mb=self.ram_spin.value(),
                    cpu_cores=self.cpu_spin.value(),
                )
        self.refresh_listing()

    def _on_copy_failed(self, message: str) -> None:
        self._dlg.close()
        QMessageBox.warning(self, "Copie échouée", message)
```

- [ ] **Step 3 : Lancer l'app et naviguer dans l'onglet**

```bash
.venv/bin/vm-tool
```

Expected : l'onglet Restauration s'affiche. Si NAS non monté : message explicite. Si monté : table peuplée (test avec un répertoire local factice : monter à la main au préalable, ou simplement vérifier le rendu).

- [ ] **Step 4 : Commit**

```bash
git add src/vm_tool/ui/restore_tab.py src/vm_tool/libvirt_ctrl/virt_manager.py
git commit -m "feat(ui): restore tab with hybrid libvirt mode and copy/move pipeline"
```

---

## Task 19 : Onglet Sauvegarde (local → NAS)

**Files:**
- Modify: `src/vm_tool/ui/backup_tab.py`

- [ ] **Step 1 : Implémenter l'onglet Sauvegarde**

```python
"""Backup tab: local → NAS (via staging copy)."""
from __future__ import annotations

import logging
import os
import shutil
from pathlib import Path

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QAbstractItemView,
    QButtonGroup,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QLineEdit,
    QMessageBox,
    QPushButton,
    QRadioButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from vm_tool.libvirt_ctrl.domains import list_all_domains
from vm_tool.libvirt_ctrl.helper import HelperError, call_helper
from vm_tool.nas import listing as nas_listing
from vm_tool.nas import mount as nas_mount
from vm_tool.naming import next_version_filename
from vm_tool.ui.progress_dialog import ProgressDialog
from vm_tool.workers.copy import CopyWorker

log = logging.getLogger(__name__)


class BackupTab(QWidget):
    def __init__(self, main_window, parent=None):
        super().__init__(parent)
        self._main = main_window
        self._build_ui()
        self.refresh_listing()

    def _build_ui(self) -> None:
        vms_box = QGroupBox("VM à sauvegarder")
        self.table = QTableWidget(0, 3)
        self.table.setHorizontalHeaderLabels(["Nom", "État", "Taille"])
        self.table.setSelectionBehavior(QAbstractItemView.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SingleSelection)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.Stretch)
        self.table.itemSelectionChanged.connect(self._on_selection_changed)
        refresh = QPushButton("Rafraîchir")
        refresh.clicked.connect(self.refresh_listing)
        warn = QLabel("⚠ Les VM démarrées ne peuvent pas être sauvegardées.")

        v = QVBoxLayout(vms_box)
        v.addWidget(self.table)
        h = QHBoxLayout()
        h.addWidget(warn)
        h.addStretch()
        h.addWidget(refresh)
        v.addLayout(h)

        dst_box = QGroupBox("Destination NAS")
        self.radio_masters = QRadioButton("Masters (commun)")
        self.radio_perso = QRadioButton("Mes VM personnelles")
        self.radio_perso.setChecked(True)  # default safer
        grp = QButtonGroup(self)
        grp.addButton(self.radio_masters)
        grp.addButton(self.radio_perso)
        self.radio_masters.toggled.connect(self._refresh_name_suggestion)
        self.filename_edit = QLineEdit()
        self.filename_edit.textChanged.connect(self._on_filename_changed)
        self.overwrite_label = QLabel()

        dform = QFormLayout(dst_box)
        row = QHBoxLayout()
        row.addWidget(self.radio_masters)
        row.addWidget(self.radio_perso)
        row.addStretch()
        dform.addRow(row)
        dform.addRow("Nom du fichier :", self.filename_edit)
        dform.addRow(self.overwrite_label)

        self.backup_btn = QPushButton("Sauvegarder ▶")
        self.backup_btn.setEnabled(False)
        self.backup_btn.clicked.connect(self._on_backup)

        actions = QHBoxLayout()
        actions.addStretch()
        actions.addWidget(self.backup_btn)

        root = QVBoxLayout(self)
        root.addWidget(vms_box, 1)
        root.addWidget(dst_box)
        root.addLayout(actions)

    # ----- listing -----

    def refresh_listing(self) -> None:
        self.table.setRowCount(0)
        conn = self._main.libvirt_conn()
        if not conn:
            return
        for info in list_all_domains(conn):
            if not info.primary_disk:
                continue
            row = self.table.rowCount()
            self.table.insertRow(row)
            name_item = QTableWidgetItem(info.name)
            state_item = QTableWidgetItem("⏵ Démarrée" if info.is_running else "● Arrêtée")
            try:
                size = os.path.getsize(info.primary_disk)
                size_str = f"{size / (1024 ** 3):.1f} Go"
            except OSError:
                size = 0
                size_str = "?"
            size_item = QTableWidgetItem(size_str)
            if info.is_running:
                for it in (name_item, state_item, size_item):
                    it.setFlags(Qt.ItemIsEnabled)
                    it.setToolTip("Éteindre la VM avant de la sauvegarder")
            name_item.setData(Qt.UserRole, info.primary_disk)
            name_item.setData(Qt.UserRole + 1, size)
            name_item.setData(Qt.UserRole + 2, info.name)
            self.table.setItem(row, 0, name_item)
            self.table.setItem(row, 1, state_item)
            self.table.setItem(row, 2, size_item)

    # ----- selection -----

    def _on_selection_changed(self) -> None:
        self._refresh_name_suggestion()
        self._refresh_validity()

    def _selected_vm_name(self) -> str | None:
        row = self.table.currentRow()
        if row < 0:
            return None
        item = self.table.item(row, 0)
        if item is None or not (item.flags() & Qt.ItemIsSelectable):
            return None
        return item.data(Qt.UserRole + 2)

    def _selected_disk_path(self) -> str | None:
        row = self.table.currentRow()
        if row < 0:
            return None
        item = self.table.item(row, 0)
        return item.data(Qt.UserRole) if item else None

    def _selected_size(self) -> int:
        row = self.table.currentRow()
        if row < 0:
            return 0
        item = self.table.item(row, 0)
        return int(item.data(Qt.UserRole + 1) or 0) if item else 0

    def _current_nas_mount(self) -> str | None:
        cfg = self._main.config.nas
        if not cfg.username:
            return None
        share = cfg.masters_share if self.radio_masters.isChecked() else cfg.personal_folder
        if not share or not nas_mount.is_mounted(cfg.server, share, cfg.username):
            return None
        return nas_mount.mount_point_path(cfg.server, share, cfg.username)

    def _refresh_name_suggestion(self) -> None:
        vm_name = self._selected_vm_name()
        mount = self._current_nas_mount()
        if not vm_name:
            self.filename_edit.clear()
            return
        existing = [e.name for e in nas_listing.list_qcow2_files(mount)] if mount else []
        self.filename_edit.setText(next_version_filename(vm_name, existing))

    def _on_filename_changed(self) -> None:
        self._refresh_validity()
        mount = self._current_nas_mount()
        name = self.filename_edit.text().strip()
        if mount and name and os.path.exists(os.path.join(mount, name)):
            self.overwrite_label.setText(f"⚠ {name} existe déjà sur le NAS — sera écrasé.")
        else:
            self.overwrite_label.setText("")

    def _refresh_validity(self) -> None:
        vm_name = self._selected_vm_name()
        size = self._selected_size()
        name = self.filename_edit.text().strip()
        mount = self._current_nas_mount()
        staging = os.path.expanduser(self._main.config.advanced.staging_dir)
        os.makedirs(staging, exist_ok=True)
        staging_ok = shutil.disk_usage(staging).free >= size
        nas_ok = bool(mount) and shutil.disk_usage(mount).free >= size
        ok = bool(vm_name and name.endswith(".qcow2") and mount and staging_ok and nas_ok)
        self.backup_btn.setEnabled(ok)

    # ----- action -----

    def _on_backup(self) -> None:
        vm_name = self._selected_vm_name()
        src_disk = self._selected_disk_path()
        if not vm_name or not src_disk:
            return
        staging = Path(os.path.expanduser(self._main.config.advanced.staging_dir))
        staged = staging / os.path.basename(src_disk)
        # Step 1: helper copy from images to staging (owned by user)
        try:
            call_helper("copy-from-images", os.path.basename(src_disk), str(staged))
        except HelperError as e:
            QMessageBox.warning(self, "Annulé" if e.cancelled else "Échec", str(e))
            return

        # Step 2: QThread copy staged -> NAS
        mount = self._current_nas_mount()
        dst = os.path.join(mount, self.filename_edit.text().strip())
        # Overwrite confirmation
        if os.path.exists(dst):
            btn = QMessageBox.question(
                self,
                "Écraser ?",
                f"{os.path.basename(dst)} existe déjà sur le NAS (modifié le "
                f"{os.path.getmtime(dst):.0f}). Écraser ?",
                QMessageBox.Yes | QMessageBox.No,
            )
            if btn != QMessageBox.Yes:
                staged.unlink(missing_ok=True)
                return

        self._dlg = ProgressDialog("Sauvegarde vers NAS", self)
        self._worker = CopyWorker(str(staged), dst, self)
        self._worker.progress.connect(self._dlg.set_progress)
        self._worker.finished_ok.connect(lambda: self._on_done(staged))
        self._worker.failed.connect(lambda msg: self._on_fail(msg, staged))
        self._dlg.cancel_button().clicked.connect(self._worker.cancel)
        self._worker.start()
        self._dlg.exec()

    def _on_done(self, staged: Path) -> None:
        self._dlg.close()
        staged.unlink(missing_ok=True)
        QMessageBox.information(self, "Terminé", "Sauvegarde réussie.")

    def _on_fail(self, msg: str, staged: Path) -> None:
        self._dlg.close()
        staged.unlink(missing_ok=True)
        QMessageBox.warning(self, "Échec", msg)
```

- [ ] **Step 2 : Vérifier l'import et le rendu**

```bash
.venv/bin/vm-tool
```

Expected : onglet Sauvegarde affiche la liste des VM libvirt (si la connexion a réussi), VM démarrées grisées.

- [ ] **Step 3 : Commit**

```bash
git add src/vm_tool/ui/backup_tab.py
git commit -m "feat(ui): backup tab with VM list, staging, versioning and NAS overwrite check"
```

---

## Task 20 : virt-install + fallback virt-manager

**Files:**
- Modify: `src/vm_tool/libvirt_ctrl/virt_manager.py`

- [ ] **Step 1 : Implémenter les deux voies**

```python
"""virt-install (primary) and virt-manager wizard (fallback) launchers."""
from __future__ import annotations

import logging
import subprocess

log = logging.getLogger(__name__)


def define_vm_via_virt_install(
    *, name: str, disk_path: str, ram_mb: int, cpu_cores: int, os_variant: str = "win11"
) -> None:
    """Define the domain non-interactively via virt-install --import.

    Raises RuntimeError if virt-install fails or is missing.
    """
    cmd = [
        "virt-install",
        "--name", name,
        "--memory", str(ram_mb),
        "--vcpus", str(cpu_cores),
        "--disk", f"path={disk_path},bus=virtio",
        "--os-variant", os_variant,
        "--import",
        "--network", "network=default",
        "--graphics", "spice",
        "--noautoconsole",
        "--noreboot",
    ]
    log.info("virt-install: %s", " ".join(cmd))
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(
            f"virt-install rc={result.returncode}: "
            f"{result.stderr.strip() or result.stdout.strip()}"
        )


def open_virt_manager_wizard(*, disk_path: str, ram_mb: int, cpu_cores: int) -> None:
    """Open the virt-manager creation wizard. The user finalises manually."""
    subprocess.Popen(["virt-manager", "--show-domain-creator"])
    log.info(
        "virt-manager wizard opened. User must enter: disk=%s, ram=%s Mo, cpu=%s",
        disk_path,
        ram_mb,
        cpu_cores,
    )
```

- [ ] **Step 2 : Vérifier l'import**

```bash
.venv/bin/python -c "from vm_tool.libvirt_ctrl.virt_manager import define_vm_via_virt_install, open_virt_manager_wizard"
```

Expected : aucune erreur.

- [ ] **Step 3 : Commit**

```bash
git add src/vm_tool/libvirt_ctrl/virt_manager.py
git commit -m "feat(libvirt): virt-install primary path with virt-manager fallback"
```

---

## Task 21 : Onglet Maintenance (orphelins)

**Files:**
- Modify: `src/vm_tool/ui/maintenance_tab.py`

- [ ] **Step 1 : Implémenter l'onglet Maintenance**

```python
"""Maintenance tab: list local images, flag orphans, delete with NAS verification."""
from __future__ import annotations

import logging
import os

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (
    QCheckBox,
    QGroupBox,
    QHBoxLayout,
    QHeaderView,
    QLabel,
    QMessageBox,
    QPushButton,
    QTableWidget,
    QTableWidgetItem,
    QVBoxLayout,
    QWidget,
)

from vm_tool.libvirt_ctrl.domains import list_all_domains
from vm_tool.libvirt_ctrl.images import IMAGES_DIR, list_local_images
from vm_tool.libvirt_ctrl.orphans import ImageStatus, classify_images
from vm_tool.nas import listing as nas_listing
from vm_tool.nas import mount as nas_mount
from vm_tool.ui.widgets.disk_gauge import DiskGauge
from vm_tool.workers.delete import DeleteWorker

log = logging.getLogger(__name__)


class MaintenanceTab(QWidget):
    def __init__(self, main_window, parent=None):
        super().__init__(parent)
        self._main = main_window
        self._build_ui()
        self.refresh_listing()

    def _build_ui(self) -> None:
        self.gauge = DiskGauge(
            path="/", warning_pct=self._main.config.advanced.disk_warning_threshold_pct
        )

        box = QGroupBox("Fichiers dans /var/lib/libvirt/images/")
        self.table = QTableWidget(0, 5)
        self.table.setHorizontalHeaderLabels(["", "Nom", "Taille", "Modifié", "État"])
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.Stretch)

        self.select_orphans_btn = QPushButton("Tout sélectionner les orphelins")
        self.select_orphans_btn.clicked.connect(self._select_orphans)
        self.clear_btn = QPushButton("Désélectionner")
        self.clear_btn.clicked.connect(self._clear_selection)
        self.selection_label = QLabel("Sélection : 0 fichiers, 0 Go")

        v = QVBoxLayout(box)
        v.addWidget(self.table)
        row = QHBoxLayout()
        row.addWidget(self.select_orphans_btn)
        row.addWidget(self.clear_btn)
        row.addStretch()
        row.addWidget(self.selection_label)
        v.addLayout(row)

        safety_box = QGroupBox("Vérification NAS")
        self.verify_cb = QCheckBox(
            "Avant suppression, vérifier que le fichier existe sur le NAS (même nom, taille ±5 %)"
        )
        self.verify_cb.setChecked(True)
        sv = QVBoxLayout(safety_box)
        sv.addWidget(self.verify_cb)

        self.refresh_btn = QPushButton("Rafraîchir")
        self.refresh_btn.clicked.connect(self.refresh_listing)
        self.delete_btn = QPushButton("Supprimer la sélection ✗")
        self.delete_btn.clicked.connect(self._on_delete)

        actions = QHBoxLayout()
        actions.addStretch()
        actions.addWidget(self.refresh_btn)
        actions.addWidget(self.delete_btn)

        root = QVBoxLayout(self)
        root.addWidget(self.gauge)
        root.addWidget(box, 1)
        root.addWidget(safety_box)
        root.addLayout(actions)

    # ----- listing -----

    def refresh_listing(self) -> None:
        self.table.setRowCount(0)
        images = list_local_images()
        conn = self._main.libvirt_conn()
        domains = list_all_domains(conn) if conn else []
        classified = classify_images(images, domains)
        for c in classified:
            row = self.table.rowCount()
            self.table.insertRow(row)
            cb = QTableWidgetItem()
            cb.setFlags(cb.flags() | Qt.ItemIsUserCheckable)
            if c.status == ImageStatus.ORPHAN:
                cb.setCheckState(Qt.Checked)
            else:
                cb.setCheckState(Qt.Unchecked)
                cb.setFlags(Qt.ItemIsEnabled)
            self.table.setItem(row, 0, cb)

            name_item = QTableWidgetItem(c.entry.name)
            name_item.setData(Qt.UserRole, c.entry.size)
            name_item.setData(Qt.UserRole + 1, c.status.value)
            self.table.setItem(row, 1, name_item)
            self.table.setItem(
                row, 2, QTableWidgetItem(f"{c.entry.size / (1024 ** 3):.1f} Go")
            )
            from datetime import datetime
            self.table.setItem(
                row,
                3,
                QTableWidgetItem(datetime.fromtimestamp(c.entry.mtime).strftime("%Y-%m-%d")),
            )
            state_text = "⚠ ORPHELIN" if c.status == ImageStatus.ORPHAN else "✓ Utilisé"
            self.table.setItem(row, 4, QTableWidgetItem(state_text))
        self.table.itemChanged.connect(self._update_selection_label)
        self._update_selection_label()
        self.gauge.refresh()

    def _iter_selection(self):
        for row in range(self.table.rowCount()):
            cb = self.table.item(row, 0)
            name_item = self.table.item(row, 1)
            if cb and cb.checkState() == Qt.Checked:
                yield row, name_item.text(), int(name_item.data(Qt.UserRole) or 0)

    def _update_selection_label(self, *_args) -> None:
        items = list(self._iter_selection())
        total_gb = sum(s for _, _, s in items) / (1024 ** 3)
        self.selection_label.setText(
            f"Sélection : {len(items)} fichiers, {total_gb:.1f} Go à libérer"
        )

    def _select_orphans(self) -> None:
        for row in range(self.table.rowCount()):
            name_item = self.table.item(row, 1)
            if name_item and name_item.data(Qt.UserRole + 1) == ImageStatus.ORPHAN.value:
                self.table.item(row, 0).setCheckState(Qt.Checked)

    def _clear_selection(self) -> None:
        for row in range(self.table.rowCount()):
            cb = self.table.item(row, 0)
            if cb and cb.flags() & Qt.ItemIsUserCheckable:
                cb.setCheckState(Qt.Unchecked)

    # ----- delete action -----

    def _on_delete(self) -> None:
        selection = list(self._iter_selection())
        if not selection:
            return

        filtered = selection
        if self.verify_cb.isChecked():
            filtered = self._verify_against_nas(selection)
            removed = len(selection) - len(filtered)
            if removed:
                QMessageBox.information(
                    self,
                    "Vérification NAS",
                    f"{removed} fichier(s) non trouvés sur le NAS — retirés de la sélection.",
                )
            if not filtered:
                return

        total_gb = sum(s for _, _, s in filtered) / (1024 ** 3)
        names = "\n".join(f"• {n} ({sz / (1024 ** 3):.1f} Go)" for _, n, sz in filtered)
        btn = QMessageBox.question(
            self,
            "Confirmer suppression",
            f"Supprimer ces {len(filtered)} fichiers ({total_gb:.1f} Go) ?\n\n{names}\n\n"
            "Cette action est irréversible.",
            QMessageBox.Yes | QMessageBox.No,
        )
        if btn != QMessageBox.Yes:
            return

        self._worker = DeleteWorker([n for _, n, _ in filtered], self)
        self._worker.finished_ok.connect(self._on_delete_done)
        self._worker.failed.connect(self._on_delete_failed)
        self._worker.start()

    def _verify_against_nas(self, selection):
        cfg = self._main.config.nas
        if not cfg.username:
            return []
        name_to_sizes: dict[str, list[int]] = {}
        for share in (cfg.masters_share, cfg.personal_folder):
            if not share:
                continue
            if not nas_mount.is_mounted(cfg.server, share, cfg.username):
                continue
            mount = nas_mount.mount_point_path(cfg.server, share, cfg.username)
            for e in nas_listing.list_qcow2_files(mount):
                name_to_sizes.setdefault(e.name, []).append(e.size)

        verified = []
        for row, name, size in selection:
            sizes = name_to_sizes.get(name, [])
            ok = any(abs(s - size) <= max(size * 0.05, 1024) for s in sizes)
            if ok:
                verified.append((row, name, size))
        return verified

    def _on_delete_done(self, count: int) -> None:
        QMessageBox.information(self, "Supprimé", f"{count} fichier(s) supprimé(s).")
        self.refresh_listing()

    def _on_delete_failed(self, msg: str, cancelled: bool) -> None:
        QMessageBox.warning(self, "Annulé" if cancelled else "Échec", msg)
```

- [ ] **Step 2 : Vérifier le rendu**

```bash
.venv/bin/vm-tool
```

Expected : onglet Maintenance affiche la jauge disque, la liste des `.qcow2` dans `/var/lib/libvirt/images/` avec statut `Utilisé`/`Orphelin`.

- [ ] **Step 3 : Commit**

```bash
git add src/vm_tool/ui/maintenance_tab.py
git commit -m "feat(ui): maintenance tab with orphan detection, NAS verification and batch delete"
```

---

## Task 22 : Scripts de déploiement et .desktop

**Files:**
- Create: `install.sh`
- Create: `uninstall.sh`
- Create: `update.sh`
- Create: `desktop/vm-tool.desktop`

- [ ] **Step 1 : Écrire `install.sh`**

```bash
#!/usr/bin/env bash
set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "$0")" && pwd)"
VENV_DIR="$HOME/.local/share/vm-tool/venv"
DESKTOP_DIR="$HOME/.local/share/applications"

echo "==> Checking system dependencies"
missing=()
for pkg in python3-libvirt libvirt-clients gvfs-backends gir1.2-secret-1 virtinst; do
  dpkg -s "$pkg" >/dev/null 2>&1 || missing+=("$pkg")
done
if [[ ${#missing[@]} -gt 0 ]]; then
  echo "Installing missing APT packages: ${missing[*]}"
  sudo apt update
  sudo apt install -y "${missing[@]}"
fi

echo "==> Creating venv with system site-packages at $VENV_DIR"
mkdir -p "$(dirname "$VENV_DIR")"
python3 -m venv --system-site-packages "$VENV_DIR"
"$VENV_DIR/bin/pip" install --upgrade pip
"$VENV_DIR/bin/pip" install -e "$PROJECT_DIR"

echo "==> Installing root helper and polkit policy (sudo required)"
sudo install -Dm 755 "$PROJECT_DIR/helper/vm-tool-helper" /usr/local/libexec/vm-tool-helper
sudo install -Dm 644 "$PROJECT_DIR/polkit/com.hexa-ai.vm-tool.policy" \
  /usr/share/polkit-1/actions/com.hexa-ai.vm-tool.policy

echo "==> Installing desktop entry"
mkdir -p "$DESKTOP_DIR"
sed "s|__EXEC__|$VENV_DIR/bin/vm-tool|g" "$PROJECT_DIR/desktop/vm-tool.desktop" \
  > "$DESKTOP_DIR/vm-tool.desktop"

echo "==> Done. Launch from GNOME Activities or run: $VENV_DIR/bin/vm-tool"
```

- [ ] **Step 2 : Écrire `uninstall.sh`**

```bash
#!/usr/bin/env bash
set -euo pipefail

echo "==> Removing venv"
rm -rf "$HOME/.local/share/vm-tool"
rm -f "$HOME/.local/share/applications/vm-tool.desktop"

echo "==> Removing root helper and polkit policy (sudo required)"
sudo rm -f /usr/local/libexec/vm-tool-helper
sudo rm -f /usr/share/polkit-1/actions/com.hexa-ai.vm-tool.policy

echo "==> Done. Config and logs left intact:"
echo "    ~/.config/vm-tool/"
echo "    ~/.local/state/vm-tool/"
```

- [ ] **Step 3 : Écrire `update.sh`**

```bash
#!/usr/bin/env bash
set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "$0")" && pwd)"
VENV_DIR="$HOME/.local/share/vm-tool/venv"

cd "$PROJECT_DIR"
git pull --ff-only
"$VENV_DIR/bin/pip" install -e "$PROJECT_DIR"

# Reinstall helper/policy in case they changed
sudo install -Dm 755 "$PROJECT_DIR/helper/vm-tool-helper" /usr/local/libexec/vm-tool-helper
sudo install -Dm 644 "$PROJECT_DIR/polkit/com.hexa-ai.vm-tool.policy" \
  /usr/share/polkit-1/actions/com.hexa-ai.vm-tool.policy

echo "==> Update complete."
```

- [ ] **Step 4 : Écrire le `.desktop`**

`desktop/vm-tool.desktop` :
```ini
[Desktop Entry]
Type=Application
Name=vm-tool
GenericName=Gestion VM
Comment=Sauvegarde / restauration / maintenance des VM depuis le NAS
Exec=__EXEC__
Icon=drive-multidisk
Terminal=false
Categories=System;Utility;
Keywords=VM;Virtual Machine;Libvirt;NAS;Backup;
```

- [ ] **Step 5 : Rendre les scripts exécutables et tester install.sh**

```bash
chmod +x install.sh uninstall.sh update.sh
./install.sh
```

Expected : les dépendances APT s'installent si nécessaire, le venv se crée, la policy polkit et le helper s'installent sous `/usr/local/libexec` et `/usr/share/polkit-1/actions/`, le `.desktop` est copié.

- [ ] **Step 6 : Vérifier le lancement**

Ouvrir l'Activities GNOME, taper "vm-tool", lancer depuis le menu. Alternativement :

```bash
~/.local/share/vm-tool/venv/bin/vm-tool
```

Expected : l'app se lance.

- [ ] **Step 7 : Commit**

```bash
git add install.sh uninstall.sh update.sh desktop/vm-tool.desktop
git commit -m "feat(deploy): install/uninstall/update scripts and .desktop entry"
```

---

## Task 23 : Vérification manuelle de bout en bout

**Files:** aucun (checklist manuelle).

**Note** : Cette tâche n'est pas automatisable. L'ingénieur exécute les flux sur un poste réel avec un petit `.qcow2` de test (5 Go suffisent).

- [ ] **Step 1 : Préparer un disque de test**

```bash
qemu-img create -f qcow2 /tmp/test-vm.qcow2 5G
sudo mv /tmp/test-vm.qcow2 /var/lib/libvirt/images/
sudo chown root:root /var/lib/libvirt/images/test-vm.qcow2
```

- [ ] **Step 2 : Flux Sauvegarde**

1. Lancer `vm-tool`.
2. Ouvrir Paramètres, saisir les identifiants NAS, tester la connexion.
3. Onglet Sauvegarde : définir temporairement un domaine bidon pointant sur `test-vm.qcow2` (ou choisir une VM existante de petite taille). Sélectionner la VM, destination Mes VM personnelles. Cliquer `Sauvegarder`.
4. Attendre la fin → vérifier le fichier sur le NAS depuis Nautilus.
5. Noter : temps, progression, erreurs.

- [ ] **Step 3 : Flux Restauration**

1. Onglet Restauration : source `Mes VM personnelles` → sélectionner le fichier tout juste déposé.
2. Nommer `test-restore`.
3. Cliquer `Restaurer`.
4. Après la copie, vérifier que la VM `test-restore` est définie (`virsh list --all`).
5. Ouvrir Virt-Manager et démarrer pour vérifier que le disque est monté.

- [ ] **Step 4 : Flux Maintenance**

1. Onglet Maintenance : vérifier la jauge disque, vérifier que `test-restore.qcow2` apparaît comme `Utilisé`.
2. Supprimer la VM `test-restore` dans Virt-Manager (sans cocher "delete associated storage").
3. Rafraîchir → `test-restore.qcow2` devient `Orphelin`.
4. Cliquer `Supprimer la sélection`. Vérification NAS active → la suppression doit passer si le même fichier existe sur le NAS.
5. Confirmer → le fichier disparaît, la jauge remonte.

- [ ] **Step 5 : Cas d'erreur à balayer rapidement**

- Nom de VM invalide (avec un `.` ou un espace) : bouton Restaurer reste grisé.
- Annulation de pkexec : toast "Annulé par l'utilisateur", rien de modifié.
- Annulation d'une copie en cours : fichier partiel nettoyé dans le staging.

- [ ] **Step 6 : Commit du release tag**

```bash
git tag -a v0.1.0 -m "vm-tool v0.1.0 — initial release"
git log --oneline
```

---

## Self-review — spec coverage

| Exigence du spec | Couverte par |
|---|---|
| §3.1 Structure projet | Task 1 |
| §3.2 Fenêtre 3 onglets + header + status bar | Task 16 |
| §3.3 Séparation des responsabilités | Couche par couche, Tasks 2–14 |
| §4 Restauration (UI + hybride + erreurs) | Task 18 (+ Task 20 pour virt-install) |
| §5 Sauvegarde (staging + versioning + overwrite) | Task 19 |
| §6 Maintenance (détection orphelins + vérif NAS + delete) | Tasks 10, 21 |
| §7 Paramètres + config TOML | Tasks 4, 17 |
| §8 Sécurité polkit + helper | Tasks 11, 12 |
| §9 Logs rotation | Task 2 |
| §10 Déploiement (install/uninstall/update + .desktop) | Task 22 |
| §11 Tests | Tasks 3, 4, 5, 6, 7, 8, 9, 10, 12 |
| §12 Risques / vérification manuelle | Task 23 |

Aucun trou identifié.
