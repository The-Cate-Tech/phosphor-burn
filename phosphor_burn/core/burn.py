# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dennis Godowsky
"""Write a finished disc image to a drive with xorriso.

A burn cannot be undone (D4), so burn_image() refuses to run unless the caller passes
confirmed=True, and only a person clicking a confirm dialog (or typing the CLI's explicit
flag) should ever make that True. Nothing a model or script proposes may set it.
"""

from __future__ import annotations

import os
import re
import subprocess
from collections import deque
from pathlib import Path

from .media import Media
from .util import MIB, ProgressFn, no_progress, install_hint

DEVICE_RE = re.compile(r"^(/dev/[A-Za-z0-9_./-]+|stdio:/[^\x00\n]+)$")
SPEED_RE = re.compile(r"^(?:0|[1-9][0-9]?[bB])$")
SPEEDS = ("auto", "2b", "4b", "6b", "8b")
UPDATE_RE = re.compile(r"UPDATE\s*:\s*(\d+) of\s+(\d+) MB written")


class ConfirmationRequired(Exception):
    pass


class BurnError(Exception):
    pass


def check_fits(image: Path | str, media: Media) -> None:
    size = os.path.getsize(image)
    if not media.has_disc:
        raise BurnError("there is no disc in the drive")
    if not media.is_blank:
        raise BurnError("the disc is not blank. Phosphor Burn only writes blank discs.")
    if size > media.capacity_bytes:
        raise BurnError(
            f"the image is {size / 1024 ** 3:.2f} GiB but the disc holds "
            f"{media.capacity_bytes / 1024 ** 3:.2f} GiB. Remove some files.")


def burn_command(image: Path | str, device: str, eject: bool = True,
                 speed: str | None = None) -> list[str]:
    """speed is "4b" (4x Blu-ray), or None / "auto" to let the drive decide. The drive may
    treat it only as a hint."""
    if not DEVICE_RE.match(device):
        raise BurnError(f"{device!r} is not a drive path")
    cmd = ["xorriso", "-as", "cdrecord", "-v", f"dev={device}"]
    if speed and speed != "auto":
        if not SPEED_RE.match(speed):
            raise BurnError(f"{speed!r} is not a speed (use for example 4b)")
        cmd.append(f"speed={speed.lower()}")
    if eject:
        cmd.append("-eject")
    cmd.append(str(image))
    return cmd


def _lines(stream):
    """Split xorriso's output on both \\n and \\r, since progress is redrawn in place."""
    buf = b""
    while chunk := stream.read(256):
        buf += chunk
        while True:
            m = re.search(rb"[\r\n]", buf)
            if not m:
                break
            line, buf = buf[:m.start()], buf[m.end():]
            if line.strip():
                yield line.decode("utf-8", "replace").strip()
    if buf.strip():
        yield buf.decode("utf-8", "replace").strip()


def burn_image(image: Path | str, device: str, *, confirmed: bool, eject: bool = True,
               speed: str | None = None, progress: ProgressFn = no_progress) -> None:
    if confirmed is not True:
        raise ConfirmationRequired("a burn must be confirmed by a person")
    cmd = burn_command(image, device, eject, speed)
    try:
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                                env=dict(os.environ, LC_ALL="C"))
    except FileNotFoundError as exc:
        raise BurnError("xorriso is not installed (" + install_hint("xorriso") + ")") from exc
    tail: deque[str] = deque(maxlen=12)
    for line in _lines(proc.stdout):
        tail.append(line)
        m = UPDATE_RE.search(line)
        if m:
            progress("burn", int(m.group(1)) * MIB, int(m.group(2)) * MIB)
    rc = proc.wait()
    failed = any("FAILURE" in ln for ln in tail)
    if rc != 0 or failed:
        raise BurnError("xorriso reported a failure: " + " | ".join(tail))
    total = os.path.getsize(image)
    progress("burn", total, total)
