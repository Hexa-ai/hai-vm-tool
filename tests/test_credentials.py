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
