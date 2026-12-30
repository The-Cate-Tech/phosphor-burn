# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dennis Godowsky
"""The AppImage's pins agree with each other, and the notice writer refuses to skip a notice."""

import json
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
BUILD = (ROOT / "scripts/build-appimage.sh").read_text()
REQS = (ROOT / "packaging/appimage-requirements.txt").read_text()


def _var(name: str) -> str:
    m = re.search(rf'^{name}="([^"]+)"', BUILD, re.M)
    assert m, name
    return m.group(1)


def test_qt_version_matches_the_pinned_pyside6():
    pinned = re.search(r"PySide6-Essentials==([\d.]+)", REQS).group(1)
    assert pinned == _var("QT_VERSION")
    assert re.search(rf"shiboken6=={re.escape(pinned)}", REQS)


def test_every_requirement_is_pinned_with_a_hash():
    reqs = [ln for ln in REQS.splitlines() if ln and not ln.startswith(("#", " "))]
    assert reqs
    for ln in reqs:
        assert "==" in ln, ln
    assert REQS.count("--hash=sha256:") == len(reqs)


def test_python_is_pinned_by_hash():
    assert re.fullmatch(r"[0-9a-f]{64}", _var("PBS_SHA_INSTALL"))
    assert re.fullmatch(r"[0-9a-f]{64}", _var("PBS_SHA_FULL"))
    assert _var("PY_FULL").startswith(_var("PY") + ".")


def _notices(tmp: Path) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(ROOT / "scripts/appimage_notices.py"),
                           str(tmp / "app"), str(tmp / "doc"), str(tmp / "pbs"), str(tmp / "qtbase")],
                          capture_output=True, text=True, env={"PBS_RELEASE": "1"}, check=False)


def _fake_tree(tmp: Path) -> None:
    sp = tmp / "app/usr/python/lib/python3.12/site-packages"
    (sp / "pycdlib-1.23.0.dist-info/licenses").mkdir(parents=True)
    (sp / "pycdlib-1.23.0.dist-info/licenses/COPYING").write_text("LGPL-2.1")
    (sp / "jeepney-0.9.0.dist-info/licenses").mkdir(parents=True)
    (sp / "jeepney-0.9.0.dist-info/licenses/LICENSE").write_text("MIT")
    (tmp / "app/usr/python/lib/python3.12/lib-dynload").mkdir(parents=True)
    (tmp / "pbs/licenses").mkdir(parents=True)
    (tmp / "pbs/licenses/LICENSE.cpython.txt").write_text("PSF")
    (tmp / "pbs/licenses/LICENSE.openssl-3.txt").write_text("Apache")
    (tmp / "pbs/PYTHON.json").write_text(json.dumps({
        "python_version": "3.12.16", "license_path": "licenses/LICENSE.cpython.txt",
        "licenses": ["Python-2.0"], "build_info": {"extensions": {
            "_ssl": [{"in_core": False, "shared_lib": None, "licenses": ["Apache-2.0"],
                      "license_paths": ["licenses/LICENSE.openssl-3.txt"]}],
            "_tkinter": [{"in_core": False, "shared_lib": "x/_tkinter.so", "licenses": ["TCL"],
                          "license_paths": ["licenses/LICENSE.tcl.txt"]}]}}}))
    q = tmp / "qtbase"
    (q / "LICENSES").mkdir(parents=True)
    for n in ("LGPL-3.0-only", "GPL-3.0-only", "MIT", "Unicode-3.0"):
        (q / "LICENSES" / f"{n}.txt").write_text(n)
    (q / "src/3rdparty/x").mkdir(parents=True)
    (q / "src/3rdparty/x/qt_attribution.json").write_text(json.dumps(
        {"Name": "X", "Version": "1", "LicenseId": "MIT", "Copyright": "Copyright Y\tZ"}))
    (q / "tests/3rdparty/t").mkdir(parents=True)
    (q / "tests/3rdparty/t/qt_attribution.json").write_text(json.dumps({"Name": "TESTONLY"}))


def test_notices_cover_what_ships_and_skip_what_was_removed(tmp_path):
    _fake_tree(tmp_path)
    cp = _notices(tmp_path)
    assert cp.returncode == 0, cp.stderr
    lic = tmp_path / "doc/licenses"
    assert (lic / "python/LICENSE.openssl-3.txt").exists()  # built into libpython: always shipped
    assert not (lic / "python/LICENSE.tcl.txt").exists()  # _tkinter.so was removed
    att = (lic / "qt/ATTRIBUTIONS.txt").read_text()
    assert "== X 1  (MIT)" in att and "TESTONLY" not in att
    assert (lic / "LGPL-3.0-only.txt").exists() and (lic / "pycdlib/COPYING-LGPL-2.1.txt").exists()


def test_notices_fail_when_a_licence_is_missing(tmp_path):
    _fake_tree(tmp_path)
    (tmp_path / "pbs/licenses/LICENSE.openssl-3.txt").unlink()
    cp = _notices(tmp_path)
    assert cp.returncode != 0 and "missing licence file" in cp.stderr


def test_the_version_is_the_same_everywhere():
    from phosphor_burn import APP_ID, __version__ as v
    meta = (ROOT / f"data/{APP_ID}.metainfo.xml").read_text()
    assert re.search(r'<release version="([^"]+)"', meta).group(1) == v
    assert re.search(r"^\* .* - (\S+)-1$", (ROOT / "packaging/rpm/phosphor-burn.spec").read_text(), re.M).group(1) == v
    assert f"\n## {v} (" in (ROOT / "CHANGELOG.md").read_text()
    readme = (ROOT / "README.md").read_text()
    assert set(re.findall(r"[Pp]hosphor-[Bb]urn[-_](\d+\.\d+\.\d+)", readme)) == {v}
    flat = (ROOT / f"packaging/flatpak/{APP_ID}.yml").read_text()
    for sha in re.findall(r"--hash=sha256:(\w+)", REQS):
        assert sha in flat, "the Flatpak's wheels differ from the AppImage's"
