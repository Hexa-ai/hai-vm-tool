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
