# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dennis Godowsky
"""Small shared helpers."""

from __future__ import annotations

import os
from collections.abc import Callable

GIB = 1024 ** 3
MIB = 1024 ** 2

# progress(stage, done, total): stage is a short word such as "hash", "image", "burn", "verify"
ProgressFn = Callable[[str, int, int], None]


class Cancelled(BaseException):
    """The person pressed Cancel. Not an Exception, so no `except Exception` on the way out can
    mistake it for a bad file and carry on."""


def in_flatpak() -> bool:
    return os.path.exists("/.flatpak-info")


def no_progress(stage: str, done: int, total: int) -> None:
    return None


def fmt_bytes(n: int | float) -> str:
    """1536 -> '1.5 KiB'. Binary units, to match how discs are sized in xorriso."""
    n = float(n)
    for unit in ("B", "KiB", "MiB", "GiB", "TiB"):
        if abs(n) < 1024 or unit == "TiB":
            return f"{int(n)} B" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} TiB"


# Package names per family: (Fedora/RHEL/Rocky, Debian/Ubuntu, Arch)
_PACKAGES = {
    "xorriso": ("xorriso", "xorriso", "libisoburn"),
    "eject": ("util-linux", "eject", "util-linux"),
    "udisks2": ("udisks2", "udisks2", "udisks2"),
}


def install_hint(program: str, os_release: str = "/etc/os-release") -> str:
    """The install command for this system, e.g. "sudo pacman -S libisoburn" on Arch."""
    fedora, debian, arch = _PACKAGES.get(program, (program,) * 3)
    ids = ""
    try:
        for line in open(os_release, encoding="utf-8"):
            if line.startswith(("ID=", "ID_LIKE=")):
                ids += " " + line.split("=", 1)[1].strip().strip('"').lower()
    except OSError:
        pass
    words = ids.split()
    if any(w in words for w in ("arch", "manjaro", "endeavouros")):
        return f"sudo pacman -S {arch}"
    if any(w in words for w in ("debian", "ubuntu")):
        return f"sudo apt install {debian}"
    if any(w in words for w in ("fedora", "rhel", "centos", "rocky", "almalinux")):
        return f"sudo dnf install {fedora}"
    return f"install {fedora} with your package manager"
