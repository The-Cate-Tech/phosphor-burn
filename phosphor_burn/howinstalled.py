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


def read_packagekit(code: int, out: str, err: str = "") -> tuple[bool, str | None]:
    """What `pkcon -p get-updates` said about us: (answered, newer version or None).
    PackageKit is the service behind GNOME Software and KDE Discover. It holds the repository's
    key, so an ordinary account gets a real answer from it (the suite's rule: SOFTWARE-MANAGERS.md
    in The-Cate-Tech/phosphor-packages). Its exit code can't be believed by itself: it is 0 when
    the service can't be reached, and 5 both for "no updates" and for a repository it couldn't
    read. So its words are read too. Not answered: dnf gets the question."""
    for word in out.split():
        if word.startswith(PACKAGE + "-"):
            version = word[len(PACKAGE) + 1:].split(":")[-1].split("-")[0]
            if version[:1].isdigit():
                return True, version
    said = f"{out}\n{err}".lower()
    failed = ("fatal error", "failed to contact", "failed to get", "error:", "not complete", "cannot", "could not")
    finished = any(ln.startswith("Status:") and ln[7:].strip() == "Finished" for ln in out.splitlines())
    return code in (0, 5) and finished and not any(f in said for f in failed), None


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
    return read_packagekit(p.returncode, p.stdout or "", p.stderr or "")


def dnf_skipped(said: str) -> bool:
    """Do dnf's messages say that it couldn't read a repository? Run by an ordinary account it
    leaves out a signed repository whose key isn't in that account's cache, or one it can't
    reach, and still ends with 0. That must never read as "the newest". dnf 4 names the
    repository, dnf 5 marks each thing that went wrong with ">>>"."""
    low = said.lower()
    signs = ("ignoring repositories", "failed to download metadata", "errors during downloading metadata",
             "importing gpg key", "importing openpgp key", "failed to retrieve gpg key", "signature verification",
             "signing key not found", "failed to synchronize", "cannot download repo", "usable url not found", "curl error")
    return any(s in low for s in signs) or any(ln.lstrip().startswith(">>> ") for ln in low.splitlines())


SKIPPED = "Couldn't check. Your software app shows any update."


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
    p = subprocess.run(["dnf", "--assumeno", "check-update", *args, PACKAGE], capture_output=True,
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
    if dnf_skipped(f"{out}\n{err}"):
        raise UpdateError(SKIPPED)
    if rc == 0:
        return None
    if rc == 100:
        for line in out.splitlines():
            parts = line.split()
            if len(parts) >= 2 and parts[0].split(".")[0] == PACKAGE:
                return parts[1].split(":")[-1].rsplit("-", 1)[0]
        return None  # updates for other packages only
    last = (err or out).strip().splitlines()
    raise UpdateError(last[-1] if last else f"dnf stopped (exit {rc})")


def open_software() -> bool:
    return _open_updates_page()
