# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dennis Godowsky
from __future__ import annotations

import os
import sys


def run(argv: list[str]) -> int:
    from PySide6.QtWidgets import QApplication

    from .window import MainWindow

    look, test_dir = "modern", None
    it = iter(argv)
    for a in it:
        if a == "--look":
            look = next(it, "modern")
        elif a == "--test-mode":
            test_dir = ""  # a folder may follow; otherwise one is made below
        elif test_dir == "" and not a.startswith("--"):
            test_dir = a
    if test_dir == "":
        import tempfile
        test_dir = tempfile.mkdtemp(prefix="phosphor-burn-test-")
    app = QApplication(sys.argv[:1])
    app.setApplicationName("phosphor-burn")
    app.setDesktopFileName("phosphor-burn")
    win = MainWindow(look=look, test_target=test_dir)
    win.show()
    code = app.exec()
    if win.running_jobs():
        # Only read-only jobs can still be running here (closing is refused during a burn).
        # Leave at once rather than let Qt abort on threads that are still reading.
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(code)
    return code
