# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dennis Godowsky
"""`phosphor-burn --selftest`: does this copy work on this computer? Every package runs it while it is
built, and GitHub runs it with the network cut off. It never touches a drive."""

from __future__ import annotations

import os
import shutil
import tempfile
import traceback
from pathlib import Path


def run() -> int:
    os.environ["QT_QPA_PLATFORM"] = "offscreen"
    failed = skipped = 0
    passed = 0

    def check(name: str, fn) -> None:
        nonlocal failed, skipped, passed
        try:
            why = fn()
        except Exception:
            failed += 1
            print(f"FAIL  {name}\n{traceback.format_exc()}")
            return
        if why:
            skipped += 1
            print(f"skip  {name}: {why}")
        else:
            passed += 1
            print(f"ok    {name}")

    with tempfile.TemporaryDirectory(prefix="phosphor-burn-selftest-") as d:
        for var in ("XDG_DATA_HOME", "XDG_CONFIG_HOME", "XDG_CACHE_HOME", "XDG_RUNTIME_DIR"):
            os.environ[var] = str(Path(d, var))  # nothing of yours is read or written
            Path(d, var).mkdir(mode=0o700)
        for name, fn in checks(Path(d)):
            check(name, fn)
    print(f"{passed} passed, {failed} failed, {skipped} skipped")
    return 1 if failed else 0


def checks(tmp: Path):
    from .core import (BurnError, DiscProject, build_image, bus, burn_image, catalog, verify_image)
    from .core.burn import check_target
    src, img, out = tmp / "src", tmp / "disc.img", tmp / "burned.img"

    def make() -> None:
        (src / "sub folder").mkdir(parents=True)
        (src / "sub folder" / "ünï 日本.txt").write_text("hello\n", encoding="utf-8")
        (src / "data.bin").write_bytes(os.urandom(3_000_000))
        p = DiscProject("SELFTEST")
        p.add(src)
        info = build_image(p, img)
        assert info.files == 2, info

    def verify_ok() -> None:
        res = verify_image(img)
        assert res.ok and res.checked == 2, res

    def verify_catches() -> None:
        bad = tmp / "bad.img"
        raw = bytearray(img.read_bytes())
        at = raw.find((src / "data.bin").read_bytes()[:4096])
        assert at > 0
        raw[at + 100] ^= 1
        bad.write_bytes(raw)
        assert not verify_image(bad).ok, "one changed bit went unnoticed"

    def burn() -> str | None:
        if not shutil.which("xorriso"):
            return "xorriso is not installed"
        burn_image(img, f"stdio:{out}", confirmed=True, eject=False, speed="4b")
        assert verify_image(out).ok
        return None

    def refuses() -> None:
        for target in ("/dev/sda", "stdio:/dev/sda", "/etc/passwd"):
            try:
                check_target(target)
            except BurnError:
                continue
            raise AssertionError(f"{target} was accepted")

    def disc_list() -> None:
        catalog.record_burn("a" * 64, "TEST", "BD-R", "4b", 1, ["Photos/cat.jpg"])
        catalog.record_check("a" * 64, True, [])
        (found, hits), = catalog.search("cat")
        assert hits == ["Photos/cat.jpg"] and found.checks[0]["ok"]

    def link() -> None:
        b = bus.Bus(lambda: None, lambda p, r: "dismissed")  # type: ignore[arg-type,return-value]
        assert not b.handle({"id": 1, "tool": "burn"})["ok"], "the bus must have no way to burn"

    def window() -> None:
        from PySide6.QtWidgets import QApplication
        app = QApplication.instance() or QApplication(["phosphor-burn"])
        from .ui.window import MainWindow
        w = MainWindow(test_target=str(tmp / "t"))
        w._poll.stop()
        w.show()
        app.processEvents()
        assert not w.windowIcon().isNull() and not w.windowIcon().pixmap(64, 64).isNull(), "no icon"
        assert "Cate-Tech" in w.credit.text()
        w.wait_for_jobs(20)
        w.close()

    return [("build a disc image", make), ("read it back and check it", verify_ok),
            ("notice one changed bit", verify_catches), ("burn to a file with xorriso", burn),
            ("refuse anything that is not a burner", refuses), ("disc list", disc_list),
            ("the bus cannot burn", link), ("open the window", window)]
