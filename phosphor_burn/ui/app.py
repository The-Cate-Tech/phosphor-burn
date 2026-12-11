# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dennis Godowsky
from __future__ import annotations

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
            import tempfile
            test_dir = next(it, None) or tempfile.mkdtemp(prefix="phosphor-burn-test-")
    app = QApplication(sys.argv[:1])
    app.setApplicationName("phosphor-burn")
    app.setDesktopFileName("phosphor-burn")
    win = MainWindow(look=look, test_target=test_dir)
    win.show()
    return app.exec()
