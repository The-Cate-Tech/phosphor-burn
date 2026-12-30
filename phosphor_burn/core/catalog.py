# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dennis Godowsky
"""The disc list: what was burned, when, and which files are on which disc (D28).

One small JSON file per disc in ~/.local/share/phosphor-burn/discs, readable only by you. It never
leaves this computer. A disc is recognised by the SHA-256 of its own SHA256SUMS list, so checking
a disc again finds its entry whatever it is called, and a disc burned on another computer is added
the first time it is verified here.
"""

from __future__ import annotations

import contextlib
import json
import os
import re
import tempfile
from dataclasses import asdict, dataclass, field
from datetime import datetime
from pathlib import Path

ID_RE = re.compile(r"^[0-9a-f]{64}$")
KEEP_CHECKS = 50


@dataclass
class Disc:
    id: str
    label: str = ""
    burned: str = ""  # local time, or "" when this computer did not burn it
    media: str = ""
    speed: str = ""
    bytes: int = 0
    files: list[str] = field(default_factory=list)
    checks: list[dict] = field(default_factory=list)  # {"when", "ok", "bad": [...]}

    @property
    def last_check(self) -> str:
        if not self.checks:
            return "never checked"
        c = self.checks[-1]
        return f"{'passed' if c.get('ok') else 'FAILED'} {c.get('when', '')}"


def folder() -> Path:
    base = os.environ.get("XDG_DATA_HOME") or str(Path.home() / ".local/share")
    return Path(base) / "phosphor-burn" / "discs"


def now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M")


def save(disc: Disc) -> None:
    if not ID_RE.match(disc.id):
        raise ValueError("bad disc id")
    d = folder()
    d.mkdir(parents=True, exist_ok=True, mode=0o700)
    fd, tmp = tempfile.mkstemp(prefix=".new-", dir=d)  # created 0600
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            json.dump(asdict(disc), fh, ensure_ascii=False)
        os.replace(tmp, d / f"{disc.id}.json")
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(tmp)
        raise


def load(disc_id: str) -> Disc | None:
    if not ID_RE.match(disc_id):
        return None
    return _read(folder() / f"{disc_id}.json")


def _read(path: Path) -> Disc | None:
    try:
        raw = json.loads(path.read_text(encoding="utf-8"))
        disc = Disc(**{k: raw[k] for k in Disc.__dataclass_fields__ if k in raw})
    except (OSError, ValueError, TypeError, KeyError):
        return None  # a damaged entry must not take the whole list down
    good = (isinstance(disc.id, str) and disc.id == path.stem and isinstance(disc.label, str)
            and isinstance(disc.burned, str) and isinstance(disc.media, str) and isinstance(disc.bytes, int)
            and isinstance(disc.files, list) and all(isinstance(f, str) for f in disc.files)
            and isinstance(disc.checks, list) and all(isinstance(c, dict) for c in disc.checks))
    return disc if good else None


def all_discs() -> list[Disc]:
    found = [d for d in (_read(p) for p in folder().glob("*.json")) if d]
    return sorted(found, key=lambda d: (d.burned or (d.checks[0].get("when", "") if d.checks else "")), reverse=True)


def search(query: str, limit: int = 500) -> list[tuple[Disc, list[str]]]:
    """Discs whose label or files hold every word typed, with the files that matched."""
    words = query.casefold().split()
    out = []
    for d in all_discs():
        if not words:
            out.append((d, []))
            continue
        hits = [f for f in d.files if all(w in f.casefold() for w in words)]
        if hits or all(w in d.label.casefold() for w in words):
            out.append((d, hits[:limit]))
    return out


def forget(disc_id: str) -> None:
    if ID_RE.match(disc_id):
        (folder() / f"{disc_id}.json").unlink(missing_ok=True)


def record_burn(disc_id: str, label: str, media: str, speed: str, size: int, files: list[str]) -> None:
    old = load(disc_id)
    save(Disc(disc_id, label, now(), media, speed, size, sorted(files), old.checks if old else []))


def record_check(disc_id: str, ok: bool, bad: list[str], label: str = "", files: list[str] | None = None) -> None:
    if not disc_id:
        return
    disc = load(disc_id) or Disc(disc_id, label, files=sorted(files or []))
    disc.checks = [*disc.checks, {"when": now(), "ok": ok, "bad": bad[:20]}][-KEEP_CHECKS:]
    save(disc)
