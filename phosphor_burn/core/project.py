# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dennis Godowsky
"""A disc project: the things you chose, and what they add up to.

The project has a `kind` (D8): "data" is the only kind so far. A later "bdmv" kind
(playable Blu-ray video) plugs in here without touching the window or the burn step.
"""

from __future__ import annotations

import os
import re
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

    def __iadd__(self, other: Scan) -> Scan:
        self.files += other.files
        self.dirs += other.dirs
        self.bytes += other.bytes
        self.skipped += other.skipped
        self.secrets += other.secrets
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
    if "\n" in name or "\\" in name:
        return "name contains a backslash or newline"
    if len(name.encode("utf-8")) > 255:
        return "name longer than 255 bytes"
    return None


def walk_path(src: Path, name: str, skipped: list[str] | None = None,
              top: bool = False) -> Iterator[Item]:
    """Yield dirs and files under src as they will appear on the disc, sorted.

    Links inside a folder are left out (they can loop, or point anywhere). A link the person
    chose themselves (top=True) is followed, under the link's own name.
    """
    skipped = skipped if skipped is not None else []
    if top and src.is_symlink():
        src = src.resolve()
    if src.is_symlink():
        skipped.append(f"symlink: {src}")
        return
    if src.is_file():
        try:
            yield Item("file", src, name, src.stat().st_size)
        except OSError as exc:
            skipped.append(f"{src}: {exc.strerror}")
        return
    if not src.is_dir():
        skipped.append(f"not a regular file or folder: {src}")
        return
    yield Item("dir", src, name)
    try:
        children = sorted(os.scandir(src), key=lambda e: e.name)
    except OSError as exc:
        skipped.append(f"{src}: {exc.strerror}")
        return
    for ent in children:
        why = _bad_name(ent.name)
        if why:
            skipped.append(f"{why}: {ent.path}")
            continue
        yield from walk_path(Path(ent.path), f"{name}/{ent.name}", skipped)


def scan_path(src: Path | str, name: str | None = None) -> Scan:
    src = Path(src)
    sc = Scan()
    for it in walk_path(src, name or src.name, sc.skipped, top=True):
        if looks_secret(it.rel.rpartition("/")[2], it.kind == "dir"):
            sc.secrets.append(it.rel)
        if it.kind == "dir":
            sc.dirs += 1
        else:
            sc.files += 1
            sc.bytes += it.size
    return sc


def estimate_image_bytes(sc: Scan) -> int:
    """What the UDF + ISO 9660 image will take: data plus per-file and per-folder overhead.
    Errs high on purpose; the real size is checked against the disc after building."""
    blocks = (sc.bytes + BLOCK - 1) // BLOCK
    overhead = sc.files * 4096 + sc.dirs * 4096 + 2 * 1024 * 1024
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
        if not p.exists():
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
