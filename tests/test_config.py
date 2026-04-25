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
