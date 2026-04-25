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
