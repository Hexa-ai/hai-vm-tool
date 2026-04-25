"""virt-install / virt-manager launchers. Full logic in Task 20."""
from __future__ import annotations


def define_vm_via_virt_install(
    *, name: str, disk_path: str, ram_mb: int, cpu_cores: int
) -> None:
    raise NotImplementedError("Implemented in Task 20")


def open_virt_manager_wizard(*, disk_path: str, ram_mb: int, cpu_cores: int) -> None:
    raise NotImplementedError("Implemented in Task 20")
