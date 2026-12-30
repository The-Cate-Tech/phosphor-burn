# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dennis Godowsky
"""Which package this copy came from, and asking the Phosphor repository for a newer one.

Only the RPM can check for updates, only when asked, and it asks through dnf (the suite's rule).
Phosphor Burn itself contains no network code. Other packages get a plain answer on how they update.
"""

from __future__ import annotations

import os
import shutil
import subprocess

from .core.util import in_flatpak

PACKAGE = "phosphor-burn"


class UpdateError(Exception):
    pass


def kind() -> str:
    if in_flatpak():
        return "flatpak"
    if os.environ.get("APPIMAGE"):
        return "appimage"
    named = os.environ.get("PHOSPHOR_PACKAGE", "")
    return named if named in ("rpm", "deb", "arch", "tarball") else "source"


HOW = {
    "rpm": f"Updates come through GNOME Software, or: sudo dnf upgrade {PACKAGE}",
    "deb": "Download the newest .deb from the releases page and install it over this one.",
    "arch": "Build the newest PKGBUILD from the releases page.",
    "flatpak": "Download the newest .flatpak from the releases page and install it over this one.",
    "appimage": "Use AppImageUpdate, or download the newest AppImage from the releases page.",
    "tarball": "Download the newest tarball from the releases page and unpack it in place of this one.",
    "source": "In the source folder: git pull, then scripts/dev-install.sh",
}


def _dnf(args: list[str], timeout: int) -> tuple[int, str, str]:
    p = subprocess.run(["dnf", "-q", "--assumeno", "check-update", *args, PACKAGE], capture_output=True,
                       text=True, timeout=timeout, stdin=subprocess.DEVNULL)
    return p.returncode, p.stdout, p.stderr


def newer_rpm(timeout: int = 120) -> str | None:
    """The newer version waiting in the Phosphor repository, or None. Installs nothing."""
    if not shutil.which("dnf"):
        raise UpdateError("dnf isn't on this system")
    try:
        rc, out, err = _dnf(["--refresh", "--disablerepo=*", "--enablerepo=phosphor"], timeout)
        if rc not in (0, 100):
            rc, out, err = _dnf(["--refresh"], timeout)
    except subprocess.TimeoutExpired:
        raise UpdateError("dnf took too long to answer (is the network up?)") from None
    if rc == 0:
        return None
    if rc == 100:
        for line in out.splitlines():
            parts = line.split()
            if len(parts) >= 2 and parts[0].split(".")[0] == PACKAGE:
                return parts[1].split(":")[-1].rsplit("-", 1)[0]
        return "a newer version"
    last = (err or out).strip().splitlines()
    raise UpdateError(last[-1] if last else f"dnf stopped (exit {rc})")


def open_software() -> bool:
    exe = shutil.which("gnome-software")
    if not exe:
        return False
    subprocess.Popen([exe, "--mode=updates"], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                     stderr=subprocess.DEVNULL, start_new_session=True)
    return True
