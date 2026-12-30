# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dennis Godowsky
from __future__ import annotations

import os
import sys

from .. import APP_ID, __version__


def run(argv: list[str]) -> int:
    from PySide6.QtCore import QUrl
    from PySide6.QtWidgets import QApplication

    from .window import MainWindow

    look, test_dir = "modern", None
    add: list[str] = []
    it = iter(argv)
    for a in it:
        if a == "--look":
            look = next(it, "modern")
        elif a.startswith("--look="):
            look = a.partition("=")[2]
        elif a == "--add":
            continue  # what follows are files, with or without it
        elif a == "--test-mode":
            test_dir = ""  # a folder may follow; otherwise one is made below
        elif test_dir == "" and not a.startswith("--"):
            test_dir = a
        elif a.startswith("file://"):
            add.append(QUrl(a).toLocalFile())
        elif not a.startswith("--"):
            add.append(a)
        else:
            print(f"unknown option {a}", file=sys.stderr)
            return 2
    if test_dir == "":
        import tempfile
        test_dir = tempfile.mkdtemp(prefix="phosphor-burn-test-")
    app = QApplication(sys.argv[:1])
    app.setApplicationName("phosphor-burn")
    app.setApplicationVersion(__version__)
    app.setDesktopFileName(APP_ID)
    win = MainWindow(look=look, test_target=test_dir)
    win.show()
    if add:
        win.receive(add)
    code = app.exec()
    win.bus.stop()
    win.wait_for_jobs(10)  # a cancelled job tidies its temporary image away
    if win.running_jobs():
        # Only read-only jobs can still be running here (closing is refused during a burn).
        # Leave at once rather than let Qt abort on threads that are still reading.
        sys.stdout.flush()
        sys.stderr.flush()
        os._exit(code)
    return code
