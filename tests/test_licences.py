# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dennis Godowsky
"""Every installed dependency must carry a licence we can ship with GPL-3.0-or-later.

When a dependency is added, this test fails until its licence is read, judged, and recorded in
THIRD-PARTY.md and docs/LICENSING.md (see CONTRIBUTING.md).
"""

import importlib.metadata as md
import re
import tomllib
from pathlib import Path

import pytest
from packaging.requirements import Requirement

ROOT = Path(__file__).resolve().parent.parent

# SPDX ids that can be combined into a GPL-3.0-or-later program. LGPL-2.1-only is here because
# LGPL-2.1 section 3 lets a user apply "version 2 of the GNU GPL or any later version" instead,
# and that is how pycdlib is used. GPL-2.0-only is NOT here: it can't join a GPL-3 program.
ALLOWED = {
    "MIT", "BSD-2-Clause", "BSD-3-Clause", "ISC", "Apache-2.0", "MPL-2.0", "PSF-2.0", "Python-2.0",
    "LGPL-2.1-only", "LGPL-2.1-or-later", "LGPL-3.0-only", "LGPL-3.0-or-later",
    "GPL-3.0-only", "GPL-3.0-or-later",
}


def _name(req: str) -> str:
    return re.split(r"[<>=!~; \[(]", req, maxsplit=1)[0].replace("_", "-").lower()


def closure() -> dict[str, str]:
    deps = tomllib.loads((ROOT / "pyproject.toml").read_text())["project"]["dependencies"]
    seen: dict[str, str] = {}
    todo = [_name(d) for d in deps]
    while todo:
        n = todo.pop()
        if n in seen:
            continue
        try:
            meta = md.metadata(n)
        except md.PackageNotFoundError:
            pytest.skip(f"{n} is not installed here, so its licence cannot be checked")
        seen[n] = meta.get("License-Expression") or meta.get("License") or ""
        for r in md.requires(n) or []:
            req = Requirement(r)
            if req.marker is None or req.marker.evaluate({"extra": ""}):
                todo.append(_name(req.name))
    return seen


def test_every_dependency_has_an_allowed_licence():
    for name, expr in closure().items():
        assert expr, f"{name} declares no licence in its metadata: read its licence file by hand"
        tokens = [t.strip("() ") for t in re.split(r"\s+(?:OR|AND)\s+", expr)]
        if " AND " in expr:
            ok = all(t in ALLOWED for t in tokens)
        else:
            ok = any(t in ALLOWED for t in tokens)
        assert ok, f"{name}: {expr!r} is not in the allowlist"


def test_dependencies_are_written_up():
    third = (ROOT / "THIRD-PARTY.md").read_text().lower()
    for name in closure():
        if name.startswith("pyside6-") or name == "shiboken6":
            continue
        assert name in third, f"{name} is missing from THIRD-PARTY.md"


def test_source_files_carry_the_spdx_header():
    for path in list((ROOT / "phosphor_burn").rglob("*.py")) + list((ROOT / "tests").glob("*.py")):
        head = path.read_text().splitlines()[:2]
        assert head[0] == "# SPDX-License-Identifier: GPL-3.0-or-later", path
        assert head[1].startswith("# Copyright (C) 2026 Dennis Godowsky"), path
