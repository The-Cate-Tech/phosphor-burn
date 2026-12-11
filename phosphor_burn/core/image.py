# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dennis Godowsky
"""Build the disc image: UDF 2.60 (for Windows and files over 4 GB) with an ISO 9660 and
Rock Ridge side (so a Linux mount that picks ISO still shows the real names), plus a
SHA256SUMS list of everything on the disc. See D5 and D6.

pycdlib streams file data on write, so a 40 GB payload does not sit in memory.
"""

from __future__ import annotations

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


class _LazyFile:
    """Opens the real file only while it is being read, so thousands of files never
    exhaust the process's open-file limit."""

    mode = "rb"  # pycdlib checks this to confirm the object is binary

    def __init__(self, path: Path, size: int) -> None:
        self.path, self.size, self._pos, self._fh = path, size, 0, None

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
        if self._fh is not None:
            self._fh.seek(self._pos)
        return self._pos

    def tell(self) -> int:
        return self._pos

    def read(self, n: int = -1) -> bytes:
        data = self._open().read(n)
        self._pos += len(data)
        if self._pos >= self.size and self._fh is not None:
            self._fh.close()
            self._fh = None
        return data

    def close(self) -> None:
        if self._fh is not None:
            self._fh.close()
            self._fh = None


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
    lazy: list[_LazyFile] = []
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
                lf = _LazyFile(it.src, it.size)
                lazy.append(lf)
                iso.add_fp(lf, it.size, f"{parent_iso}/F{n_files:07d}.DAT;1", rr_name=base,
                           udf_path="/" + it.rel)
        iso.add_fp(io.BytesIO(manifest), len(manifest), "/SHA256SU.TXT;1", rr_name=MANIFEST_NAME,
                   udf_path="/" + MANIFEST_NAME)

        def cb(done: int, total: int, _opaque) -> None:
            progress("image", done, total)

        iso.write(str(out_path), progress_cb=cb)
    except pycdlib.pycdlibexception.PyCdlibException as exc:
        raise ImageError(f"could not build the image: {exc}") from exc
    finally:
        for lf in lazy:
            lf.close()
        try:
            iso.close()
        except Exception:
            pass
    return ImageInfo(out_path, os.path.getsize(out_path), n_files, n_dirs)


__all__ = ["build_image", "hash_project", "manifest_text", "check_space", "estimate_image_bytes",
           "ImageError", "ImageInfo"]
