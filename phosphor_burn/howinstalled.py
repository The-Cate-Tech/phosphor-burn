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


def read_packagekit(code: int, out: str) -> tuple[bool, str | None]:
    """What `pkcon -p get-updates` said about us: (answered, newer version or None).
    PackageKit is the service behind GNOME Software and KDE Discover. It holds the repository's
    key, so an ordinary account gets a real answer from it (the suite's rule: SOFTWARE-MANAGERS.md
    in The-Cate-Tech/phosphor-packages). It exits with 5 when nothing is waiting, and otherwise
    lists "Kind  name-version-release.arch (repository)". Not answered: dnf gets the question."""
    if code == 5:
        return True, None
    if code != 0:
        return False, None
    for word in out.split():
        if word.startswith(PACKAGE + "-") and word[len(PACKAGE) + 1:len(PACKAGE) + 2].isdigit():
            return True, word[len(PACKAGE) + 1:].split(":")[-1].split("-")[0]
    return True, None


def _ask_packagekit(timeout: int, run=None) -> tuple[bool, str | None]:
    import os
    import shutil
    import subprocess
    if run is None and not shutil.which("pkcon"):
        return False, None
    try:
        p = (run or subprocess.run)(["pkcon", "-p", "get-updates"], capture_output=True, text=True, timeout=timeout,
                                    stdin=subprocess.DEVNULL, env={**os.environ, "LC_ALL": "C"})
    except (OSError, subprocess.TimeoutExpired):
        return False, None
    return read_packagekit(p.returncode, p.stdout or "")


def dnf_skipped(err: str) -> bool:
    """dnf run by an ordinary account skips a signed repository whose key isn't in that account's
    cache, and still exits with 0. That must never read as "the newest"."""
    return "GPG" in err or "Ignoring repositories" in err


SKIPPED = "Couldn't check from this account. Your software app shows any update."


def _open_updates_page() -> bool:
    """The software manager's updates page: Discover on KDE, GNOME Software elsewhere, whichever
    of the two is installed."""
    import os
    import shutil
    import subprocess
    gnome, kde = ["gnome-software", "--mode=updates"], ["plasma-discover", "--mode", "update"]
    order = [kde, gnome] if "KDE" in os.environ.get("XDG_CURRENT_DESKTOP", "").upper() else [gnome, kde]
    for cmd in order:
        exe = shutil.which(cmd[0])
        if exe:
            subprocess.Popen([exe, *cmd[1:]], stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL,
                             stderr=subprocess.DEVNULL, start_new_session=True)
            return True
    return False


def _dnf(args: list[str], timeout: int) -> tuple[int, str, str]:
    p = subprocess.run(["dnf", "-q", "--assumeno", "check-update", *args, PACKAGE], capture_output=True,
                       text=True, timeout=timeout, stdin=subprocess.DEVNULL, env={**os.environ, "LC_ALL": "C"})
    return p.returncode, p.stdout, p.stderr


def newer_rpm(timeout: int = 120) -> str | None:
    """The newer version that is waiting, or None. PackageKit is asked first, dnf only where
    PackageKit isn't running. Needs no password, accepts no signing key, installs nothing."""
    answered, version = _ask_packagekit(timeout)
    if answered:
        return version
    if not shutil.which("dnf"):
        raise UpdateError("dnf isn't on this system")
    try:
        rc, out, err = _dnf(["--refresh", "--disablerepo=*", "--enablerepo=phosphor"], timeout)
        if rc not in (0, 100):
            rc, out, err = _dnf(["--refresh"], timeout)
    except subprocess.TimeoutExpired:
        raise UpdateError("dnf took too long to answer (is the network up?)") from None
    if dnf_skipped(err or ""):
        raise UpdateError(SKIPPED)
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
    return _open_updates_page()
