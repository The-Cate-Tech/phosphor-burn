# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dennis Godowsky
"""A disc project: the things you chose, and what they add up to.

The project has a `kind` (D8): "data" is the only kind so far. A later "bdmv" kind
(playable Blu-ray video) plugs in here without touching the window or the burn step.
"""

from __future__ import annotations

import os
import re
import stat
from dataclasses import dataclass, field
from pathlib import Path
from collections.abc import Iterator

from .media import BLOCK

MANIFEST_NAME = "SHA256SUMS"

# Names that usually hold secrets. A disc is permanent and unencrypted, so these are pointed out
# before a burn (D22). It is a warning, not a block: the person decides.
_SECRET_FILES = {".env", ".netrc", ".git-credentials", ".pgpass", ".pypirc", ".npmrc",
                 "credentials", "credentials.json", "id_rsa", "id_dsa", "id_ecdsa", "id_ed25519",
                 "secrets.json", "secrets.yaml", "secrets.yml", "token.json"}
_SECRET_SUFFIXES = (".pem", ".key", ".p12", ".pfx", ".jks", ".keystore", ".kdbx", ".ppk",
                    ".ovpn", ".gpg")
_SECRET_DIRS = {".ssh", ".gnupg", ".aws", ".password-store", ".docker", "keys", "secrets"}
_NOT_SECRET = (".example", ".sample", ".template", ".dist")


def looks_secret(name: str, is_dir: bool) -> bool:
    n = name.lower()
    if is_dir:
        return n in _SECRET_DIRS
    if n.endswith(_NOT_SECRET) or n.endswith(".pub"):
        return False
    return n in _SECRET_FILES or n.startswith(".env.") or n.endswith(_SECRET_SUFFIXES)


LABEL_RE = re.compile(r"^[A-Za-z0-9_-]{1,30}$")


class ProjectError(Exception):
    pass


@dataclass
class Entry:
    src: Path
    name: str  # name at the top of the disc


@dataclass
class Scan:
    files: int = 0
    dirs: int = 0
    bytes: int = 0
    skipped: list[str] = field(default_factory=list)
    secrets: list[str] = field(default_factory=list)  # paths on the disc that look secret
    blocks: int = 0  # data blocks, each file rounded up to a whole block
    name_bytes: int = 0  # all names together; long names take real room in the directories

    def __iadd__(self, other: Scan) -> Scan:
        self.files += other.files
        self.dirs += other.dirs
        self.bytes += other.bytes
        self.skipped += other.skipped
        self.secrets += other.secrets
        self.blocks += other.blocks
        self.name_bytes += other.name_bytes
        return self


@dataclass
class Item:
    kind: str  # "dir" or "file"
    src: Path
    rel: str  # path on the disc, no leading slash
    size: int = 0


def _bad_name(name: str) -> str | None:
    if not name or name in (".", ".."):
        return "empty or dot name"
    if "/" in name or "\x00" in name:
        return "name contains a slash"
    if "\\" in name or any(ord(c) < 32 or ord(c) == 127 for c in name):
        return "name contains a backslash, newline or control character"
    try:
        raw = name.encode("utf-8")
    except UnicodeEncodeError:
        return "name is not valid UTF-8 (rename it to put it on the disc)"
    if len(raw) > 255:
        return "name longer than 255 bytes"
    # UDF stores a name in one length byte: 253 plain Western letters, or 126 of anything else.
    try:
        name.encode("latin-1")
        too_long = len(name) > 253
    except UnicodeEncodeError:
        too_long = len(name.encode("utf-16-be")) // 2 > 126
    return "name too long for a disc" if too_long else None


def shown(path: object) -> str:
    """A path as text that can always be printed, saved and hashed, whatever bytes its name has."""
    return str(path).encode("utf-8", "replace").decode("utf-8")


def walk_path(src: Path, name: str, skipped: list[str] | None = None,
              top: bool = False) -> Iterator[Item]:
    """Yield dirs and files under src as they will appear on the disc, sorted.

    Links inside a folder are left out (they can loop, or point anywhere). A link the person
    chose themselves (top=True) is followed, under the link's own name.
    """
    skipped = skipped if skipped is not None else []
    if top and src.is_symlink():
        try:
            src = src.resolve(strict=True)
        except (OSError, RuntimeError) as exc:
            skipped.append(f"broken link: {shown(src)} ({getattr(exc, 'strerror', None) or exc})")
            return
    # A stack, not recursion: a very deep folder tree must not hit Python's recursion limit.
    todo: list[tuple[str, str]] = [(str(src), name)]
    while todo:
        path, rel = todo.pop()
        try:
            st = os.lstat(path)
        except OSError as exc:
            skipped.append(f"{shown(path)}: {exc.strerror}")
            continue
        if stat.S_ISLNK(st.st_mode):
            skipped.append(f"symlink: {shown(path)}")
            continue
        if stat.S_ISREG(st.st_mode):
            if not os.access(path, os.R_OK):  # found now, not after an hour of checksums
                skipped.append(f"no permission to read: {shown(path)}")
                continue
            yield Item("file", Path(path), rel, st.st_size)
            continue
        if not stat.S_ISDIR(st.st_mode):
            skipped.append(f"not a regular file or folder: {shown(path)}")
            continue
        yield Item("dir", Path(path), rel)
        try:
            with os.scandir(path) as it:
                children = sorted((e.name for e in it), reverse=True)
        except OSError as exc:
            skipped.append(f"{shown(path)}: {exc.strerror}")
            continue
        for child in children:
            why = _bad_name(child)
            if why:
                skipped.append(f"{why}: {shown(os.path.join(path, child))}")
            else:
                todo.append((os.path.join(path, child), f"{rel}/{child}"))


def scan_path(src: Path | str, name: str | None = None) -> Scan:
    src = Path(src)
    sc = Scan()
    for it in walk_path(src, name or src.name, sc.skipped, top=True):
        sc.name_bytes += len(it.rel.rpartition("/")[2].encode("utf-8"))
        if looks_secret(it.rel.rpartition("/")[2], it.kind == "dir"):
            sc.secrets.append(it.rel)
        if it.kind == "dir":
            sc.dirs += 1
        else:
            sc.files += 1
            sc.bytes += it.size
            sc.blocks += (it.size + BLOCK - 1) // BLOCK
    return sc


def estimate_image_bytes(sc: Scan) -> int:
    """What the UDF + ISO 9660 image will take: data plus per-file and per-folder overhead.
    Errs high on purpose; the real size is checked against the disc after building."""
    blocks = max(sc.blocks, (sc.bytes + BLOCK - 1) // BLOCK)
    overhead = sc.files * 4096 + sc.dirs * 8192 + sc.name_bytes * 6 + 2 * 1024 * 1024
    return blocks * BLOCK + overhead + sc.bytes // 1000


class DiscProject:
    kind = "data"

    def __init__(self, label: str = "ARCHIVE_01") -> None:
        self.entries: list[Entry] = []
        self.set_label(label)

    def set_label(self, label: str) -> None:
        if not LABEL_RE.match(label):
            raise ProjectError("label must be 1-30 letters, digits, underscore or dash")
        self.label = label

    def add(self, path: Path | str, name: str | None = None) -> Entry:
        p = Path(path).expanduser().absolute()
        try:
            there = p.exists()
        except OSError as exc:  # a folder on the way that may not be entered
            raise ProjectError(f"cannot open {shown(p)}: {exc.strerror}") from exc
        if not there:
            raise ProjectError(f"{p} does not exist" + (" (a broken link)" if p.is_symlink() else ""))
        nm = name or p.name
        why = _bad_name(nm)
        if why:
            raise ProjectError(f"{nm!r}: {why}")
        if nm == MANIFEST_NAME:
            raise ProjectError(f"{MANIFEST_NAME} is reserved for the checksum list")
        if any(e.name == nm for e in self.entries):
            raise ProjectError(f"{nm!r} is already on the disc")
        e = Entry(p, nm)
        self.entries.append(e)
        return e

    def remove(self, name: str) -> None:
        self.entries = [e for e in self.entries if e.name != name]

    def clear(self) -> None:
        self.entries = []

    def items(self, skipped: list[str] | None = None) -> Iterator[Item]:
        for e in self.entries:
            yield from walk_path(e.src, e.name, skipped, top=True)

    def scan(self) -> Scan:
        sc = Scan()
        for e in self.entries:
            sc += scan_path(e.src, e.name)
        return sc
