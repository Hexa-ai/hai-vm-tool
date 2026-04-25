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
    """Mount the SMB share via `gio mount`, sending credentials on stdin.

    The URI carries the username, so gio asks only for domain and password
    (two stdin lines, in that order).
    """
    uri = f"smb://{username}@{server}/{share}"
    stdin_payload = f"{domain}\n{password}\n"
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
