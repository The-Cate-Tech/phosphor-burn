#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dennis Godowsky
# What a built bundle needs from the system, and two things SELinux and new glibc object to.
#   scripts/check-libs.sh BUNDLE
# Prints each library name (soname) that is not inside the bundle. packaging/rpm/phosphor-burn.spec gets them from here.
set -euo pipefail
[ $# -eq 1 ] || { echo "usage: scripts/check-libs.sh BUNDLE" >&2; exit 1; }
python3 - "$1" <<'PY'
import re, subprocess, sys
from pathlib import Path
root = Path(sys.argv[1])
elfs = [p for p in root.rglob("*") if p.is_file() and not p.is_symlink() and p.open("rb").read(4) == b"\x7fELF"]
have = {p.name for p in root.rglob("*.so*")}
need, bad = {}, []
for p in elfs:
    out = subprocess.run(["readelf", "-dlW", str(p)], capture_output=True, text=True).stdout
    for lib in re.findall(r"\(NEEDED\).*\[(.*?)\]", out):
        if lib not in have and not lib.startswith("$ORIGIN"):
            need.setdefault(lib, []).append(p.relative_to(root).as_posix())
    if "TEXTREL" in out:
        bad.append(f"text relocations (SELinux execmod): {p.relative_to(root)}")
    if re.search(r"GNU_STACK.*RWE", out):
        bad.append(f"executable stack (SELinux execstack, glibc 2.41+): {p.relative_to(root)}")
for lib in sorted(need):
    print(f"{lib:32} {len(need[lib]):3} users, e.g. {need[lib][0]}")
print("\n".join(bad) if bad else "no text relocations, no executable stacks")
PY
