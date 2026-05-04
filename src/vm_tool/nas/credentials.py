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
