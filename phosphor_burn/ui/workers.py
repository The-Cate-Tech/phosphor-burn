# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dennis Godowsky
"""Run slow work (scan, hash, build, burn, verify) off the window thread."""

from __future__ import annotations

from PySide6.QtCore import QThread, Signal


class Worker(QThread):
    progress = Signal(str, object, object)
    done = Signal(object)
    failed = Signal(str)

    def __init__(self, fn, parent=None) -> None:
        super().__init__(parent)
        self._fn = fn

    def run(self) -> None:
        try:
            result = self._fn(lambda s, d, t: self.progress.emit(s, d, t))
        except Exception as exc:  # shown to the person; nothing is swallowed
            self.failed.emit(str(exc) or exc.__class__.__name__)
            return
        self.done.emit(result)
