# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dennis Godowsky
"""Ask xorriso what drive and disc we have, and how much room the disc offers."""

from __future__ import annotations

import contextlib
import os
import re
import subprocess
from dataclasses import dataclass
from collections.abc import Callable
from pathlib import Path

from . import host
from .util import fmt_bytes, install_hint

BLOCK = 2048  # bytes per optical block

# Named sizes for when no disc is detected yet (the window offers these as presets).
# Writable blocks as xorriso reports them for blank media.
PRESETS: dict[str, int] = {
    "BD-R 25 GB": 12219392,
    "BD-R DL 50 GB": 24438784,
    "BD-R XL 100 GB": 48878592,
}


class MediaError(Exception):
    pass


@dataclass(frozen=True)
class Media:
    device: str
    drive: str = ""
    media_type: str = ""
    status: str = "no_disc"  # blank | appendable | closed | other | no_disc
    writable_blocks: int = 0
    product: str = ""
    tray: str = ""  # "open", "empty" or "loading", when that is all that is known

    @property
    def capacity_bytes(self) -> int:
        return self.writable_blocks * BLOCK

    @property
    def has_disc(self) -> bool:
        return self.status != "no_disc"

    @property
    def is_blank(self) -> bool:
        return self.status == "blank"

    @property
    def is_bluray(self) -> bool:
        return self.media_type.startswith("BD")

    @property
    def rewritable(self) -> bool:
        t = self.media_type.upper()
        return any(k in t for k in ("-RE", "RW", "RAM", "OVERWRITE", "STDIO"))

    @property
    def read_only(self) -> bool:
        """A pressed disc (a film, a game, an installer): nothing can be written to it at all."""
        return "ROM" in self.media_type.upper()

    @property
    def write_once(self) -> bool:
        """True for BD-R, M-DISC, DVD-R and CD-R: whatever is burned stays for good."""
        return self.has_disc and bool(self.media_type) and not self.rewritable and not self.read_only

    def describe(self) -> str:
        if not self.has_disc:
            return f"{self.drive or self.device}: " + {"open": "tray open", "loading": "reading the disc…"}.get(
                self.tray, "no disc")
        kind = self.media_type or "unknown media"
        if self.write_once:
            kind += " (write-once)"
        state = {"blank": "blank", "appendable": "has data, open", "closed": "has data, closed"}.get(
            self.status, self.status)
        if self.read_only:
            state = "a pressed disc, can only be read"
        room = f", {fmt_bytes(self.capacity_bytes)} free" if self.capacity_bytes else ""
        return f"{self.drive or self.device}: {kind}, {state}{room}"


Runner = Callable[[list[str], int], "tuple[int, str]"]


def run_xorriso(argv: list[str], timeout: int = 90) -> tuple[int, str]:
    env = dict(os.environ, LC_ALL="C")
    try:
        cp = subprocess.run(["xorriso", *argv], capture_output=True, text=True, errors="replace",
                            env=env, timeout=timeout)
    except FileNotFoundError as exc:
        raise MediaError("xorriso is not installed (" + install_hint("xorriso") + ")") from exc
    except subprocess.TimeoutExpired as exc:
        raise MediaError("the drive did not answer in time") from exc
    return cp.returncode, (cp.stdout or "") + (cp.stderr or "")


def _status(text: str) -> str:
    t = text.lower()
    if "blank" in t:
        return "blank"
    if "closed" in t:
        return "closed"
    if "appendable" in t:
        return "appendable"
    return "other"


def parse_toc(text: str, device: str) -> Media:
    """Read the lines xorriso prints for `-outdev DEV -toc`."""
    drive = ""
    m = re.search(r"Drive type\s*:\s*vendor '([^']*)' product '([^']*)'", text)
    if m:
        drive = f"{m.group(1).strip()} {m.group(2).strip()}".strip()
    cur = re.search(r"Media current\s*:\s*(.+)", text)
    if not cur or "not recognizable" in cur.group(1).lower():
        return Media(device=device, drive=drive)
    st = re.search(r"Media status\s*:\s*(.+)", text)
    blocks = re.search(r"Media blocks\s*:\s*(\d+) readable , (\d+) writable , (\d+) overall", text)
    prod = re.search(r"Media product\s*:\s*(.+)", text)
    writable = int(blocks.group(2)) if blocks else 0
    if not blocks:
        # stdio files and some media only give the summary line, e.g. "46.6g free"
        s = re.search(r"Media summary:.*?([\d.]+)([kmgt]) free", text)
        if s:
            mult = {"k": 1024, "m": 1024 ** 2, "g": 1024 ** 3, "t": 1024 ** 4}[s.group(2)]
            writable = int(float(s.group(1)) * mult) // BLOCK
    return Media(
        device=device,
        drive=drive,
        media_type=cur.group(1).strip(),
        status=_status(st.group(1)) if st else "other",
        writable_blocks=writable,
        product=prod.group(1).strip() if prod else "",
    )


def explain_failure(output: str) -> str:
    low = output.lower()
    if "permission denied" in low:
        return ("no permission to open the drive. Check `ls -l /dev/sr0`; your user needs "
                "read and write access (group cdrom, or the desktop's own access rules).")
    if "busy" in low or "cannot grab" in low or "can't grab" in low:
        return ("the drive is busy. Close any file manager window showing the disc, "
                "unmount it, and try again.")
    if "cannot access" in low or "no such file" in low or "not a known optical drive" in low:
        return ("no disc burner answered there. Check the drive is plugged in and powered, "
                "and that the Drive box at the top names it (usually /dev/sr0).")
    tail = [ln for ln in output.strip().splitlines() if ln.strip()][-3:]
    return "xorriso could not read the drive: " + " | ".join(tail)


def detect(device: str = "/dev/sr0", runner: Runner = run_xorriso) -> Media:
    rc, out = runner(["-outdev", device, "-toc"], 90)
    media = parse_toc(out, device)
    if rc != 0 and not media.drive and not media.has_disc:
        raise MediaError(explain_failure(out))
    return media


def look(device: str = "/dev/sr0") -> Media:
    """What is in the drive, without ever moving its tray. For looking unasked (the window does every
    few seconds): detect() would close a tray somebody just opened."""
    state = host.tray(device)
    if state in ("open", "empty", "loading"):
        return Media(device, dict(drives()).get(os.path.realpath(device), ""), status="no_disc", tray=state)
    return detect(device)


def eject_disc(device: str = "/dev/sr0", runner=subprocess.run) -> None:
    """Unmount the disc if the desktop mounted it, then open the tray. Runs as the normal user."""
    env = dict(os.environ, LC_ALL="C")
    try:
        runner(["udisksctl", "unmount", "-b", os.path.realpath(device)], capture_output=True, text=True,
               env=env, timeout=30)
    except FileNotFoundError:
        with contextlib.suppress(host.HostError):
            host.udisks_unmount(device)
    except subprocess.TimeoutExpired:
        pass  # eject below still tries
    try:
        cp = runner(["eject", device], capture_output=True, text=True, env=env, timeout=30)
    except FileNotFoundError:
        try:
            host.open_tray(device)
            return
        except host.HostError as exc:
            raise MediaError(f"the drive would not open: {exc}. Close any window showing the disc and "
                             "try again, or press the drive's button.") from exc
    except subprocess.TimeoutExpired as exc:
        raise MediaError("the drive did not open in 30 seconds. Close any window showing the disc and "
                         "try again, or press the drive's button.") from exc
    if cp.returncode != 0:
        msg = ((cp.stderr or "") + (cp.stdout or "")).strip().splitlines()
        raise MediaError("the drive would not open: " + (msg[-1] if msg else "unknown reason")
                         + ". Close any window showing the disc and try again, or press the drive's button.")


def drives(dev: Path = Path("/dev"), sys_block: Path = Path("/sys/block")) -> list[tuple[str, str]]:
    """[("/dev/sr0", "ASUS BW-16D1X-U"), ...] from the kernel's own list, without touching a drive."""
    found = []
    for p in dev.glob("sr[0-9]*"):
        name = []
        for part in ("vendor", "model"):
            with contextlib.suppress(OSError):
                name.append((sys_block / p.name / "device" / part).read_text().strip())
        found.append((str(p), " ".join(n for n in name if n)))
    return sorted(found, key=lambda d: int(re.sub(r"\D", "", d[0]) or 0))


def list_devices(runner: Runner = run_xorriso) -> list[tuple[str, str]]:
    """[(device path, 'VENDOR MODEL'), ...] for the optical drives xorriso can see."""
    rc, out = runner(["-devices"], 60)
    found = []
    for m in re.finditer(r"-dev '([^']+)'\s+\S+\s*:\s*'([^']*)'\s+'([^']*)'", out):
        found.append((m.group(1), f"{m.group(2).strip()} {m.group(3).strip()}".strip()))
    return found
