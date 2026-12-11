# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dennis Godowsky
"""Small shared helpers."""

from __future__ import annotations

from typing import Callable

GIB = 1024 ** 3
MIB = 1024 ** 2

# progress(stage, done, total): stage is a short word such as "hash", "image", "burn", "verify"
ProgressFn = Callable[[str, int, int], None]


def no_progress(stage: str, done: int, total: int) -> None:
    return None


def fmt_bytes(n: int | float) -> str:
    """1536 -> '1.5 KiB'. Binary units, to match how discs are sized in xorriso."""
    n = float(n)
    for unit in ("B", "KiB", "MiB", "GiB", "TiB"):
        if abs(n) < 1024 or unit == "TiB":
            return f"{int(n)} B" if unit == "B" else f"{n:.1f} {unit}"
        n /= 1024
    return f"{n:.1f} TiB"
