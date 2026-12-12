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

DRIVE_RE = re.compile(r"^/dev/sr[0-9]+$")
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


def check_target(device: str) -> None:
    """Refuse anything that is not an optical drive or, for test mode, an ordinary file.

    A drive must be /dev/srN, or a link to one such as /dev/cdrom. "stdio:PATH" writes the disc
    image into a file instead; PATH may not be under /dev, and may not be an existing device,
    folder or link, so `stdio:/dev/sda` can never overwrite a hard disk.
    """
    if device.startswith("stdio:"):
        path = device[len("stdio:"):]
        if not path.startswith("/") or "\x00" in path or "\n" in path:
            raise BurnError(f"{device!r}: a test target must be stdio: and a full file path")
        real = os.path.realpath(path)
        if real == "/dev" or real.startswith("/dev/") or path.startswith("/dev/"):
            raise BurnError(f"{device!r}: a test target cannot be a device")
        if os.path.lexists(path) and (os.path.islink(path) or not os.path.isfile(path)):
            raise BurnError(f"{device!r}: a test target must be a new or ordinary file")
        return
    if not device.startswith("/dev/") or not DRIVE_RE.match(os.path.realpath(device)):
        raise BurnError(f"{device!r} is not an optical drive (expected /dev/sr0 or similar)")


def burn_command(image: Path | str, device: str, eject: bool = True,
                 speed: str | None = None) -> list[str]:
    """speed is "4b" (4x Blu-ray), or None / "auto" to let the drive decide. The drive may
    treat it only as a hint."""
    check_target(device)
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
    try:
        for line in _lines(proc.stdout):
            tail.append(line)
            m = UPDATE_RE.search(line)
            if m:
                progress("burn", int(m.group(1)) * MIB, int(m.group(2)) * MIB)
    finally:
        # Never leave xorriso running unwatched: wait for it even if progress reporting failed.
        rc = proc.wait()
        if proc.stdout:
            proc.stdout.close()
    failed = any("FAILURE" in ln for ln in tail)
    if rc != 0 or failed:
        raise BurnError("xorriso reported a failure: " + " | ".join(tail))
    total = os.path.getsize(image)
    progress("burn", total, total)
