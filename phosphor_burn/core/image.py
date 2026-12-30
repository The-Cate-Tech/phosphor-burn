# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dennis Godowsky
"""Build the disc image: UDF 2.60 (for Windows and files over 4 GB) with an ISO 9660 and
Rock Ridge side (so a Linux mount that picks ISO still shows the real names), plus a
SHA256SUMS list of everything on the disc. See D5 and D6.

pycdlib streams file data on write, so a 40 GB payload does not sit in memory.
"""

from __future__ import annotations

import contextlib
import hashlib
import io
import os
import shutil
from dataclasses import dataclass
from pathlib import Path

import pycdlib

from .project import MANIFEST_NAME, DiscProject, estimate_image_bytes
from .util import MIB, ProgressFn, no_progress

HASH_CHUNK = 4 * MIB


class ImageError(Exception):
    pass


@dataclass
class ImageInfo:
    path: Path
    bytes: int
    files: int
    dirs: int
    disc_id: str = ""  # SHA-256 of the checksum list; see catalog.py


class _LazyFile:
    """Opens the real file only while it is being read, so thousands of files never
    exhaust the process's open-file limit.

    It also proves the image holds what the checksum list says (D22): it hashes the bytes as
    pycdlib copies them into the image, and fails if the file is shorter than when it was
    measured. build_image then compares each hash with the list before the image is used.
    """

    mode = "rb"  # pycdlib checks this to confirm the object is binary

    def __init__(self, path: Path, size: int) -> None:
        self.path, self.size, self._pos, self._fh = path, size, 0, None
        self._h = hashlib.sha256()
        self._hashed = 0  # bytes hashed in order from the start; -1 once reads go out of order

    def _open(self):
        if self._fh is None:
            self._fh = open(self.path, "rb")
            self._fh.seek(self._pos)
        return self._fh

    def seek(self, off: int, whence: int = 0) -> int:
        if whence == 0:
            self._pos = off
        elif whence == 1:
            self._pos += off
        else:
            self._pos = self.size + off
        if self._pos == 0:
            self._h, self._hashed = hashlib.sha256(), 0  # a fresh pass from the start
        if self._fh is not None:
            self._fh.seek(self._pos)
        return self._pos

    def tell(self) -> int:
        return self._pos

    def read(self, n: int = -1) -> bytes:
        want = self.size - self._pos if n is None or n < 0 else min(n, self.size - self._pos)
        if want <= 0:
            return b""
        data = self._open().read(want)
        if len(data) < want:
            raise ImageError(f"{self.path} got shorter while the disc image was being made. "
                             "Wait until nothing is writing to it, then try again.")
        if self._hashed == self._pos:
            self._h.update(data)
            self._hashed += len(data)
        else:
            self._hashed = -1
        self._pos += len(data)
        if self._pos >= self.size and self._fh is not None:
            self._fh.close()
            self._fh = None
        return data

    def close(self) -> None:
        if self._fh is not None:
            self._fh.close()
            self._fh = None

    def digest(self) -> str | None:
        """The SHA-256 of what went into the image, or None if it was not read once in order."""
        return self._h.hexdigest() if self._hashed == self.size else None


def hash_project(project: DiscProject, progress: ProgressFn = no_progress) -> dict[str, str]:
    """SHA-256 of every file, keyed by its path on the disc."""
    skipped: list[str] = []
    files = [it for it in project.items(skipped) if it.kind == "file"]
    total = sum(f.size for f in files)
    done = 0
    out: dict[str, str] = {}
    for f in files:
        h = hashlib.sha256()
        try:
            with open(f.src, "rb") as fh:
                while chunk := fh.read(HASH_CHUNK):
                    h.update(chunk)
                    done += len(chunk)
                    progress("hash", done, total)
        except OSError as exc:
            raise ImageError(f"cannot read {f.src}: {exc.strerror}") from exc
        out[f.rel] = h.hexdigest()
    progress("hash", total, total)
    return out


def manifest_text(hashes: dict[str, str]) -> bytes:
    """`sha256sum -c` format, run from the disc's top folder."""
    return "".join(f"{h}  ./{rel}\n" for rel, h in sorted(hashes.items())).encode("utf-8")


def check_space(dest_dir: Path, needed: int) -> None:
    free = shutil.disk_usage(dest_dir).free
    if free < needed + 64 * MIB:
        raise ImageError(
            f"not enough room for the disc image in {dest_dir}: need about "
            f"{needed / 1024 ** 3:.1f} GiB, {free / 1024 ** 3:.1f} GiB free. "
            "Choose another folder for the image.")


def build_image(project: DiscProject, out_path: Path | str, hashes: dict[str, str] | None = None,
                progress: ProgressFn = no_progress) -> ImageInfo:
    out_path = Path(out_path)
    # Built beside its final name, so a failure can never delete or damage a file already there.
    part = out_path.with_name(out_path.name + ".part")
    if not project.entries:
        raise ImageError("nothing to burn: the disc is empty")
    skipped: list[str] = []
    items = list(project.items(skipped))
    if hashes is None:
        hashes = hash_project(project, progress)
    manifest = manifest_text(hashes)

    iso = pycdlib.PyCdlib()
    iso.new(interchange_level=4, rock_ridge="1.09", udf="2.60", vol_ident=project.label.upper())

    dir_iso: dict[str, str] = {}
    n_dirs = n_files = 0
    lazy: list[tuple[str, _LazyFile]] = []
    ok = False
    try:
        for it in items:
            parent, _, base = it.rel.rpartition("/")
            parent_iso = dir_iso.get(parent, "") if parent else ""
            if it.kind == "dir":
                n_dirs += 1
                iso_dir = f"{parent_iso}/D{n_dirs:07d}"
                dir_iso[it.rel] = iso_dir
                iso.add_directory(iso_dir, rr_name=base, udf_path="/" + it.rel)
            else:
                n_files += 1
                if it.rel not in hashes:
                    raise ImageError(f"{it.src} appeared after the checksums were taken. "
                                     "Try again once nothing is changing that folder.")
                lf = _LazyFile(it.src, it.size)
                lazy.append((it.rel, lf))
                # _LazyFile is file-like rather than a real BinaryIO, which pycdlib accepts.
                iso.add_fp(lf, it.size, f"{parent_iso}/F{n_files:07d}.DAT;1",  # type: ignore[arg-type]
                           rr_name=base, udf_path="/" + it.rel)
        iso.add_fp(io.BytesIO(manifest), len(manifest), "/SHA256SU.TXT;1", rr_name=MANIFEST_NAME,
                   udf_path="/" + MANIFEST_NAME)

        def cb(done: int, total: int, _opaque) -> None:
            progress("image", done, total)

        iso.write(str(part), progress_cb=cb)
        # What went into the image must be exactly what the checksum list says (D22).
        if len(lazy) != len(hashes):
            raise ImageError("some files disappeared after the checksums were taken. Try again "
                             "once nothing is changing those folders.")
        for rel, lf in lazy:
            got = lf.digest()
            if got is not None and got != hashes[rel]:
                raise ImageError(f"{lf.path} changed while the disc image was being made. Wait "
                                 "until nothing is writing to it, then try again.")
        os.replace(part, out_path)
        ok = True
    except pycdlib.pycdlibexception.PyCdlibException as exc:
        raise ImageError(f"could not build the image: {exc}") from exc
    except OSError as exc:
        where = f" ({exc.filename})" if exc.filename else ""
        raise ImageError(f"could not build the image: {exc.strerror or exc}{where}") from exc
    finally:
        for _rel, lf in lazy:
            lf.close()
        with contextlib.suppress(Exception):
            iso.close()
        if not ok:
            with contextlib.suppress(OSError):
                part.unlink()  # never leave a half-built image that looks usable
    return ImageInfo(out_path, out_path.stat().st_size, n_files, n_dirs,
                     hashlib.sha256(manifest).hexdigest())


__all__ = [
    "ImageError",
    "ImageInfo",
    "build_image",
    "check_space",
    "estimate_image_bytes",
    "hash_project",
    "manifest_text",
]
