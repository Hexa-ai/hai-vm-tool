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
