"""virt-install (primary) and virt-manager wizard (fallback) launchers."""
from __future__ import annotations

import logging
import subprocess

log = logging.getLogger(__name__)


def define_vm_via_virt_install(
    *, name: str, disk_path: str, ram_mb: int, cpu_cores: int, os_variant: str = "win11"
) -> None:
    """Define the domain non-interactively via virt-install --import.

    Raises RuntimeError if virt-install fails or is missing.
    """
    cmd = [
        "virt-install",
        "--name", name,
        "--memory", str(ram_mb),
        "--vcpus", str(cpu_cores),
        "--disk", f"path={disk_path},bus=virtio",
        "--os-variant", os_variant,
        "--import",
        "--network", "network=default",
        "--graphics", "spice",
        "--noautoconsole",
        "--noreboot",
    ]
    log.info("virt-install: %s", " ".join(cmd))
    result = subprocess.run(cmd, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(
            f"virt-install rc={result.returncode}: "
            f"{result.stderr.strip() or result.stdout.strip()}"
        )


def open_virt_manager_wizard(*, disk_path: str, ram_mb: int, cpu_cores: int) -> None:
    """Open the virt-manager creation wizard. The user finalises manually."""
    subprocess.Popen(["virt-manager", "--show-domain-creator"])
    log.info(
        "virt-manager wizard opened. User must enter: disk=%s, ram=%s Mo, cpu=%s",
        disk_path,
        ram_mb,
        cpu_cores,
    )
