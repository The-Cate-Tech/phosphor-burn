# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dennis Godowsky
"""Where the user's files can live: standard folders and every drive, mounted or not (D14).

A file explorer shows a drive that is plugged in but not mounted, and mounts it when you click.
This does the same through udisks, which a normal user is allowed to use, so it never needs root.
"""

from __future__ import annotations

import json
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path
from collections.abc import Callable

from . import host
from .util import fmt_bytes, in_flatpak, install_hint

Runner = Callable[[list[str]], tuple[int, str]]

SKIP_FSTYPES = {"swap", "LVM2_member", "crypto_LUKS", "linux_raid_member", "zfs_member", "ceph_bluestore"}
SKIP_MOUNT_PREFIXES = ("/app", "/usr", "/etc", "/run/host", "/run/flatpak", "/boot", "/sys", "/proc", "/dev", "/run/user", "/var/lib", "/snap", "[SWAP]")
STANDARD = ("Documents", "Downloads", "Desktop", "Pictures", "Videos", "Music")


class PlacesError(Exception):
    pass


@dataclass(frozen=True)
class Place:
    name: str
    kind: str  # "folder", "drive"
    path: str | None = None  # where it is mounted, or the folder
    device: str | None = None  # /dev/... for a drive
    size: int = 0
    fstype: str = ""
    removable: bool = False

    @property
    def mounted(self) -> bool:
        return self.path is not None

    def subtitle(self) -> str:
        bits = [fmt_bytes(self.size)] if self.size else []
        if self.fstype:
            bits.append(self.fstype)
        if self.kind == "drive" and not self.mounted:
            bits.append("click to mount")
        return "  ·  ".join(bits)


def _run(argv: list[str]) -> tuple[int, str]:
    try:
        cp = subprocess.run(argv, capture_output=True, text=True, errors="replace", timeout=60)
    except FileNotFoundError as exc:
        return 127, str(exc)
    except subprocess.TimeoutExpired:
        return 124, f"{argv[0]} did not answer in time"
    return cp.returncode, cp.stdout + cp.stderr


def _mountpoints(node: dict) -> list[str]:
    mps = node.get("mountpoints")
    if mps is None:
        mps = [node.get("mountpoint")]
    return [m for m in mps if m]


def parse_lsblk(text: str) -> list[Place]:
    try:
        tree = json.loads(text)["blockdevices"]
    except (ValueError, KeyError, TypeError) as exc:
        raise PlacesError(f"could not read the drive list: {exc}") from exc
    out: list[Place] = []

    def walk(node: dict) -> None:
        for child in node.get("children") or []:
            walk(child)
        kind = node.get("type", "")
        fstype = node.get("fstype") or ""
        if kind in ("rom", "loop", "zram") or not fstype or fstype in SKIP_FSTYPES:
            return
        dev = node.get("path") or ("/dev/" + node.get("name", ""))
        mps = [m for m in _mountpoints(node) if not m.startswith(SKIP_MOUNT_PREFIXES)]
        if _mountpoints(node) and not mps:
            return  # a system mount such as /boot
        mp = "/" if "/" in mps else (mps[0] if mps else None)
        label = node.get("label") or ""
        if mp == "/":
            name = "Computer (system drive)"
        else:
            name = label or (Path(mp).name if mp else Path(dev).name)
        size = node.get("size") or 0
        out.append(Place(name=name, kind="drive", path=mp, device=dev,
                         size=int(size) if str(size).isdigit() else 0, fstype=fstype,
                         removable=bool(node.get("rm") or node.get("hotplug"))))

    for dev in tree:
        walk(dev)
    return sorted(out, key=lambda p: (p.path != "/", not p.mounted, p.name.lower()))


def standard_folders(home: Path | None = None) -> list[Place]:
    home = home or Path.home()
    out = [Place("Home", "folder", str(home))]
    out += [Place(n, "folder", str(home / n)) for n in STANDARD if (home / n).is_dir()]
    return out


def list_places(runner: Runner = _run, home: Path | None = None) -> list[Place]:
    places = standard_folders(home)
    rc, text = runner(["lsblk", "-J", "-b", "-o",
                       "NAME,PATH,LABEL,FSTYPE,SIZE,MOUNTPOINTS,TYPE,RM,HOTPLUG"])
    if in_flatpak():
        try:
            places += parse_lsblk(json.dumps({"blockdevices": host.udisks_drives()}))
        except host.HostError:
            pass  # the folders still work
    elif rc == 0:
        places += parse_lsblk(text)
    return places


MOUNTED_RE = re.compile(r"Mounted (/dev/\S+) at (.+?)\.?\s*$", re.M)
ALREADY_RE = re.compile(r"already mounted at [`'\"]?(.+?)[`'\"]?\.?\s*$", re.M)


def mount_device(device: str, known: list[Place], runner: Runner = _run) -> str:
    """Mount a drive that lsblk listed, as the normal user, and return its folder."""
    if not any(p.device == device for p in known):
        raise PlacesError(f"{device} is not a drive Phosphor Burn listed")
    rc, text = runner(["udisksctl", "mount", "-b", device, "--no-user-interaction"])
    m = MOUNTED_RE.search(text) or ALREADY_RE.search(text)
    if m and m.lastindex:
        return m.group(m.lastindex).strip().strip("`'\"")
    if rc == 127:
        try:
            return host.udisks_mount(device)
        except host.HostError as exc:
            if in_flatpak():
                raise PlacesError(f"could not mount it: {exc}") from exc
        raise PlacesError("udisksctl is not installed (" + install_hint("udisks2") + ")")
    last = text.strip().splitlines()[-1] if text.strip() else ""
    raise PlacesError("could not mount it" + (f": {last}" if last else ""))
