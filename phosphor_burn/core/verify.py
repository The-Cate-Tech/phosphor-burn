# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dennis Godowsky
"""Check a disc (or a mounted copy, or an image file) against its SHA256SUMS list (D6)."""

from __future__ import annotations

import contextlib
import errno
import hashlib
import io
import os
import re
import shutil
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

import pycdlib

from .project import MANIFEST_NAME
from . import host
from .util import MIB, ProgressFn, in_flatpak, install_hint, no_progress

LINE_RE = re.compile(r"^([0-9a-f]{64})  (?:\./)?(.+)$")


class VerifyError(Exception):
    pass


@dataclass
class VerifyResult:
    ok: bool
    checked: int = 0
    bad: list[str] = field(default_factory=list)
    fstype: str = ""
    label: str = ""
    files: list[str] = field(default_factory=list)
    disc_id: str = ""  # SHA-256 of the disc's checksum list: the same disc always has the same one

    def summary(self) -> str:
        if self.ok and not self.checked:
            return "there are no files on it to check, only empty folders"
        if self.ok:
            return f"all {self.checked} files match their checksums"
        return f"{len(self.bad)} of {self.checked} files FAILED: " + "; ".join(self.bad[:5])


def describe_read_error(exc: OSError) -> str:
    """An I/O error is not a checksum failure: the drive could not read the disc at all there."""
    if exc.errno == errno.EIO:
        return ("unreadable: the drive could not read part of this file. That is a disc or drive "
                "problem, and the file on the disc is not trustworthy")
    return f"cannot be read ({exc.strerror})"


def parse_manifest(data: bytes) -> dict[str, str]:
    out: dict[str, str] = {}
    # Only \n ends a line: splitlines() would also cut a name at U+2028 and friends.
    for raw in data.decode("utf-8", "replace").split("\n"):
        raw = raw.removesuffix("\r")
        if not raw:
            continue
        m = LINE_RE.match(raw)
        if not m:
            raise VerifyError(f"unreadable line in {MANIFEST_NAME}: {raw[:60]!r}")
        rel = m.group(2)
        parts = rel.split("/")
        if rel.startswith("/") or ".." in parts:
            raise VerifyError(f"unsafe path in {MANIFEST_NAME}: {rel!r}")
        out[rel] = m.group(1)
    return out


def verify_tree(root: Path | str, progress: ProgressFn = no_progress) -> VerifyResult:
    """Hash every file listed in root/SHA256SUMS. `root` is a mounted disc or any folder."""
    root = Path(root)
    mf = root / MANIFEST_NAME
    if not mf.is_file():
        raise VerifyError(f"{MANIFEST_NAME} not found in {root}")
    try:
        listing = mf.read_bytes()
    except OSError as exc:
        raise VerifyError(f"{MANIFEST_NAME}: {describe_read_error(exc)}") from exc
    expected = parse_manifest(listing)
    total = 0
    for rel in expected:
        try:
            total += (root / rel).stat().st_size
        except OSError:
            pass
    done = 0
    bad: list[str] = []
    for rel, want in sorted(expected.items()):
        h = hashlib.sha256()
        try:
            with open(root / rel, "rb") as fh:
                while chunk := fh.read(4 * MIB):
                    h.update(chunk)
                    done += len(chunk)
                    progress("verify", done, total)
        except OSError as exc:
            bad.append(f"{rel}: {describe_read_error(exc)}")
            continue
        if h.hexdigest() != want:
            bad.append(f"{rel}: checksum differs, the data read back is not what was written")
    progress("verify", total, total)
    return VerifyResult(ok=not bad, checked=len(expected), bad=bad,
                        disc_id=hashlib.sha256(listing).hexdigest(), files=sorted(expected))


class _HashSink:
    def __init__(self, progress, state) -> None:
        self.h = hashlib.sha256()
        self.progress, self.state = progress, state

    def write(self, data: bytes) -> int:
        self.h.update(data)
        self.state["done"] += len(data)
        self.progress("verify", self.state["done"], self.state["total"])
        return len(data)

    def flush(self) -> None:
        return None


def verify_image(path: Path | str, progress: ProgressFn = no_progress) -> VerifyResult:
    """Read the UDF side of an image file (or a drive path) directly, with no mount."""
    iso = pycdlib.PyCdlib()
    try:
        iso.open(str(path))
    except Exception as exc:
        raise VerifyError(f"cannot open {path}: {exc}") from exc
    try:
        if not iso.has_udf():
            raise VerifyError("this image has no UDF side")
        buf = io.BytesIO()
        try:
            iso.get_file_from_iso_fp(buf, udf_path="/" + MANIFEST_NAME)
        except pycdlib.pycdlibexception.PyCdlibException as exc:
            raise VerifyError(f"{MANIFEST_NAME} not found: this was not made by Phosphor Burn, "
                              "so there is no list to check it against") from exc
        expected = parse_manifest(buf.getvalue())
        total = 0
        for rel in expected:
            with contextlib.suppress(pycdlib.pycdlibexception.PyCdlibException):
                total += iso.get_record(udf_path="/" + rel).get_data_length()  # else: reported below
        state = {"done": 0, "total": total}
        bad: list[str] = []
        for rel, want in sorted(expected.items()):
            sink = _HashSink(progress, state)
            try:
                iso.get_file_from_iso_fp(sink, udf_path="/" + rel)  # type: ignore[arg-type]
            except OSError as exc:
                bad.append(f"{rel}: {describe_read_error(exc)}")
                continue
            except Exception as exc:
                bad.append(f"{rel}: {exc}")
                continue
            if sink.h.hexdigest() != want:
                bad.append(f"{rel}: checksum differs")
        progress("verify", total, total)
        return VerifyResult(ok=not bad, checked=len(expected), bad=bad, fstype="udf",
                            disc_id=hashlib.sha256(buf.getvalue()).hexdigest(), files=sorted(expected),
                            label=iso.pvd.volume_identifier.decode("ascii", "replace").strip())
    finally:
        iso.close()


_ESC_RE = re.compile(r"\\x([0-9a-fA-F]{2})")


def _unescape(s: str) -> str:
    """findmnt -r writes a space in a path as \\x20 (and so on for other odd bytes)."""
    raw = _ESC_RE.sub(lambda m: chr(int(m.group(1), 16)), s)
    # Each escape is one byte of UTF-8, so a non-English folder name has to be put back together.
    try:
        return raw.encode("latin-1").decode("utf-8") if _ESC_RE.search(s) else s
    except UnicodeError:
        return raw


def _run(argv: list[str], timeout: int) -> subprocess.CompletedProcess:
    try:
        return subprocess.run(argv, capture_output=True, text=True, timeout=timeout, check=False)
    except FileNotFoundError as exc:
        pkg = "udisks2" if argv[0] == "udisksctl" else argv[0]
        raise VerifyError(f"{argv[0]} is not installed ({install_hint(pkg)})") from exc
    except subprocess.TimeoutExpired as exc:
        raise VerifyError(f"{argv[0]} did not answer in time") from exc


def find_mount(device: str) -> tuple[Path, str] | None:
    """Where the desktop mounted this drive, and with which filesystem."""
    cp = _run(["findmnt", "-n", "-r", "-o", "TARGET,FSTYPE", "-S", os.path.realpath(device)], 30)
    line = cp.stdout.strip().split("\n")[0]
    if not line:
        return None
    target, _, fstype = line.rpartition(" ")
    return Path(_unescape(target)), fstype.strip()


def mount_for_verify(device: str) -> tuple[Path, str]:
    """Use the desktop's own mount if there is one, else ask udisks (no root needed)."""
    got = None if in_flatpak() else find_mount(device)
    if got:
        return got
    if in_flatpak() or not shutil.which("udisksctl"):
        try:
            where = host.udisks_mount(device)
            if in_flatpak():  # findmnt would answer with the sandbox's own view of it
                return Path(where), ""
        except host.HostError as exc:
            raise VerifyError(f"could not mount the disc: {exc}") from exc
    else:
        cp = _run(["udisksctl", "mount", "-b", os.path.realpath(device)], 120)
        if cp.returncode != 0:
            raise VerifyError("could not mount the disc: " + explain_mount(cp.stderr or cp.stdout))
    got = find_mount(device)
    if not got:
        raise VerifyError("the disc mounted but its mount point was not found")
    return got


def explain_mount(text: str) -> str:
    text = text.strip()
    low = text.lower()
    if "not a mountable" in low or "no such interface" in low or "wrong fs type" in low:
        return "there is no readable disc in the drive (a blank disc has nothing to open)"
    if "error looking up object" in low:
        return "there is no such drive"
    return text or "unknown reason"


def verify_device(device: str, progress: ProgressFn = no_progress) -> VerifyResult:
    if in_flatpak():  # read the UDF side straight from the drive: no mount, fewer permissions
        return verify_image(device, progress)
    try:
        mnt, fstype = mount_for_verify(device)
    except VerifyError as exc:
        # The desktop may refuse to mount (over SSH, or a locked-down system). The disc can still
        # be read straight from the drive.
        try:
            return verify_image(device, progress)
        except VerifyError:
            raise exc from None
    res = verify_tree(mnt, progress)
    res.fstype = fstype
    res.label = mnt.name  # udisks names the folder after the disc's label
    return res
