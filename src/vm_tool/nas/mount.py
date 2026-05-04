"""GVFS mount helpers for the SMB NAS share."""
from __future__ import annotations

import logging
import os
import re
import subprocess
from pathlib import Path

log = logging.getLogger(__name__)


def _gvfs_root() -> Path:
    return Path(f"/run/user/{os.getuid()}/gvfs")


def _find_existing_smb_dir(server: str, share: str, username: str) -> Path | None:
    """Return the actual GVFS dir for this share, matching case-insensitively.

    SMB normalises usernames (often to uppercase), so the directory created by
    GVFS may not match the username we stored in config verbatim.
    """
    root = _gvfs_root()
    if not root.is_dir():
        return None
    pattern = re.compile(
        r"^smb-share:.*server=" + re.escape(server)
        + r".*share=" + re.escape(share)
        + r".*user=" + re.escape(username) + r"\b",
        re.IGNORECASE,
    )
    for entry in root.iterdir():
        if pattern.search(entry.name):
            return entry
    return None


def mount_point_path(server: str, share: str, username: str) -> str:
    """Best-effort mount path. Returns the real GVFS dir if the share is
    currently mounted, otherwise the canonical predicted path."""
    found = _find_existing_smb_dir(server, share, username)
    if found is not None:
        return str(found)
    uid = os.getuid()
    return (
        f"/run/user/{uid}/gvfs/"
        f"smb-share:server={server},share={share},user={username}"
    )


def is_mounted(server: str, share: str, username: str) -> bool:
    return _find_existing_smb_dir(server, share, username) is not None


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
        msg = (result.stderr.strip() or result.stdout.strip()).lower()
        # gio considers "already mounted" an error; for our purposes it's success.
        if "already mounted" in msg or "déjà monté" in msg or "deja monte" in msg:
            log.info("Share already mounted: %s", uri)
            return
        raise RuntimeError(f"gio mount failed: {result.stderr.strip() or result.stdout.strip()}")


def unmount_smb(server: str, share: str, username: str) -> None:
    uri = f"smb://{username}@{server}/{share}"
    subprocess.run(["gio", "mount", "-u", uri], capture_output=True, text=True)
