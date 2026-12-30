# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dennis Godowsky
"""Add the AppImage to the app grid, so the dock shows Phosphor Burn's own icon (D24).

An AppImage run straight from a download has no menu entry. GNOME and KDE on Wayland pick a
window's icon from the menu entry whose name matches the app's ID, so without one the
dock shows a generic icon. This writes that entry and the icons, for this user only, under
~/.local/share. Nothing is written until the person asks, and remove() undoes it.
"""

from __future__ import annotations

import os
import shutil
import subprocess
from pathlib import Path

from . import APP_ID

LEGACY_ID = "phosphor-burn"  # what 0.1.x called its entry and icons
DATA_DIR = Path(__file__).resolve().parent / "data"
MARK = "X-Phosphor-Burn-AppImage=true"
ICONS = {"scalable": "phosphor-burn.svg", "256x256": "phosphor-burn-256.png"}


def _share() -> Path:
    return Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local/share")


def entry_path(app_id: str = APP_ID) -> Path:
    return _share() / "applications" / f"{app_id}.desktop"


def appimage() -> Path | None:
    """The AppImage this copy runs from, or None when not run from one."""
    p = os.environ.get("APPIMAGE")
    return Path(p) if p and Path(p).is_file() else None


def exec_arg(path: Path) -> str:
    """A path as one Exec= argument, quoted the way the Desktop Entry spec says: in double quotes,
    with " ` $ and \\ escaped by a backslash, % doubled, then backslashes doubled again for the
    file's own string escaping."""
    s = str(path).replace("%", "%%")
    quoted = '"' + "".join("\\" + c if c in '"`$\\' else c for c in s) + '"'
    return quoted.replace("\\", "\\\\")


def _first_arg(value: str) -> str | None:
    """The program in an Exec= value, read by the Desktop Entry spec's quoting rules."""
    value = value.lstrip()
    if not value:
        return None
    if value[0] != '"':
        return value.split()[0].replace("%%", "%")
    out, i = [], 1
    while i < len(value):
        c = value[i]
        if c == "\\" and i + 1 < len(value):
            out.append(value[i + 1])
            i += 2
        elif c == '"':
            return "".join(out).replace("%%", "%")
        else:
            out.append(c)
            i += 1
    return None  # no closing quote


def _exec_of(entry: Path) -> str | None:
    try:
        for line in entry.read_text(encoding="utf-8").splitlines():
            if line.startswith("Exec="):
                return _first_arg(line[5:].replace("\\\\", "\\"))  # undo string escaping
    except (OSError, ValueError):
        pass
    return None


def needs_entry(image: Path | None = None) -> bool:
    """True when this AppImage would gain from an entry: none exists, or the one there points at
    a program that is gone (the AppImage was moved or replaced). An entry for another working
    copy, such as a source install, is left alone."""
    image = image or appimage()
    if image is None:
        return False
    entry = entry_path()
    if not entry.exists():
        return True
    target = _exec_of(entry)
    if target is None:
        return True
    return target != str(image) and not Path(target).exists()


def install(image: Path | None = None) -> Path:
    image = image or appimage()
    if image is None:
        raise OSError("this copy of Phosphor Burn is not running from an AppImage")
    share = _share()
    for size, name in ICONS.items():
        dest = share / "icons/hicolor" / size / "apps" / (APP_ID + Path(name).suffix)
        dest.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(DATA_DIR / name, dest)
    entry = entry_path()
    entry.parent.mkdir(parents=True, exist_ok=True)
    entry.write_text(
        "[Desktop Entry]\n"
        "Type=Application\n"
        "Name=Phosphor Burn\n"
        "Comment=Drag, drop and burn data to Blu-ray and M-DISC\n"
        f"Exec={exec_arg(image)} %F\n"
        f"TryExec={str(image).replace(chr(92), chr(92) * 2)}\n"
        f"Icon={APP_ID}\n"
        "Terminal=false\n"
        "Categories=AudioVideo;DiscBurning;\n"
        "MimeType=application/x-cd-image;application/vnd.efi.iso;application/x-iso9660-image;\n"
        f"StartupWMClass={APP_ID}\n"
        f"{MARK}\n", encoding="utf-8")
    _remove(LEGACY_ID)  # so there is one entry, not two
    _refresh(share)
    return entry


def remove() -> bool:
    """Remove an entry this module wrote. Returns False if there was none to remove."""
    gone = [_remove(i) for i in (APP_ID, LEGACY_ID)]
    if any(gone):
        _refresh(_share())
    return any(gone)


def _remove(app_id: str) -> bool:
    entry = entry_path(app_id)
    try:
        if MARK not in entry.read_text(encoding="utf-8"):
            return False  # someone else's entry (a source install): not ours to delete
    except (OSError, ValueError):
        return False
    entry.unlink()
    share = _share()
    for size, name in ICONS.items():
        (share / "icons/hicolor" / size / "apps" / (app_id + Path(name).suffix)).unlink(missing_ok=True)
    return True


def _refresh(share: Path) -> None:
    for argv in (["update-desktop-database", str(share / "applications")],
                 ["gtk-update-icon-cache", "-f", "-t", str(share / "icons/hicolor")]):
        try:
            subprocess.run(argv, capture_output=True, timeout=30, check=False)
        except (OSError, subprocess.TimeoutExpired):
            pass  # optional helpers; desktops notice the files without them
