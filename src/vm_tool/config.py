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
