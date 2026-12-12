# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dennis Godowsky
"""Check a disc (or a mounted copy, or an image file) against its SHA256SUMS list (D6)."""

from __future__ import annotations

import errno
import hashlib
import io
import re
import subprocess
from dataclasses import dataclass, field
from pathlib import Path

import pycdlib

from .project import MANIFEST_NAME
from .util import MIB, ProgressFn, install_hint, no_progress

LINE_RE = re.compile(r"^([0-9a-f]{64})  (?:\./)?(.+)$")


class VerifyError(Exception):
    pass


@dataclass
class VerifyResult:
    ok: bool
    checked: int = 0
    bad: list[str] = field(default_factory=list)
    fstype: str = ""

    def summary(self) -> str:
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
    for raw in data.decode("utf-8", "replace").splitlines():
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
    expected = parse_manifest(mf.read_bytes())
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
    return VerifyResult(ok=not bad, checked=len(expected), bad=bad)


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
        iso.get_file_from_iso_fp(buf, udf_path="/" + MANIFEST_NAME)
        expected = parse_manifest(buf.getvalue())
        total = sum(iso.get_record(udf_path="/" + rel).get_data_length() for rel in expected)
        state = {"done": 0, "total": total}
        bad: list[str] = []
        for rel, want in sorted(expected.items()):
            sink = _HashSink(progress, state)
            try:
                iso.get_file_from_iso_fp(sink, udf_path="/" + rel)  # type: ignore[arg-type]
            except Exception as exc:
                bad.append(f"{rel}: {exc}")
                continue
            if sink.h.hexdigest() != want:
                bad.append(f"{rel}: checksum differs")
        progress("verify", total, total)
        return VerifyResult(ok=not bad, checked=len(expected), bad=bad, fstype="udf")
    finally:
        iso.close()


_ESC_RE = re.compile(r"\\x([0-9a-fA-F]{2})")


def _unescape(s: str) -> str:
    """findmnt -r writes a space in a path as \\x20 (and so on for other odd bytes)."""
    return _ESC_RE.sub(lambda m: chr(int(m.group(1), 16)), s)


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
    cp = _run(["findmnt", "-n", "-r", "-o", "TARGET,FSTYPE", "-S", device], 30)
    line = cp.stdout.strip().splitlines()[0] if cp.stdout.strip() else ""
    if not line:
        return None
    target, _, fstype = line.rpartition(" ")
    return Path(_unescape(target)), fstype.strip()


def mount_for_verify(device: str) -> tuple[Path, str]:
    """Use the desktop's own mount if there is one, else ask udisks (no root needed)."""
    got = find_mount(device)
    if got:
        return got
    cp = _run(["udisksctl", "mount", "-b", device], 120)
    if cp.returncode != 0:
        raise VerifyError("could not mount the disc: " + (cp.stderr or cp.stdout).strip())
    got = find_mount(device)
    if not got:
        raise VerifyError("the disc mounted but its mount point was not found")
    return got


def verify_device(device: str, progress: ProgressFn = no_progress) -> VerifyResult:
    mnt, fstype = mount_for_verify(device)
    res = verify_tree(mnt, progress)
    res.fstype = fstype
    return res
