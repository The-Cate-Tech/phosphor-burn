# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dennis Godowsky
"""Run slow work (scan, hash, build, burn, verify) off the window thread, with a way to stop it."""

from __future__ import annotations

import threading

from PySide6.QtCore import QThread, Signal

from ..core.util import Cancelled


class Worker(QThread):
    """The job is called with one thing, usable as a progress function: job(stage, done, total).
    Reporting progress is also where a cancelled job stops. Before a job does something that must
    not be stopped half-way it calls job.commit(); from then on cancel() is refused."""

    progress = Signal(str, object, object)
    done = Signal(object)
    failed = Signal(str)
    cancelled = Signal()
    committed_now = Signal()

    def __init__(self, fn, parent=None) -> None:
        super().__init__(parent)
        self._fn = fn
        self._lock = threading.Lock()
        self._cancel = False
        self.committed = False
        self.hold = self.long = False  # see MainWindow._run

    def __call__(self, stage: str, done: int, total: int) -> None:
        self.check()
        self.progress.emit(stage, done, total)

    def check(self) -> None:
        if self._cancel:
            raise Cancelled

    def commit(self) -> None:
        with self._lock:
            self.check()
            self.committed = True
        self.committed_now.emit()

    def cancel(self) -> bool:
        with self._lock:
            if self.committed:
                return False
            self._cancel = True
            return True

    def run(self) -> None:
        try:
            result = self._fn(self)
        except Cancelled:
            self.cancelled.emit()
            return
        except Exception as exc:  # shown to the person; nothing is swallowed
            self.failed.emit(str(exc) or exc.__class__.__name__)
            return
        self.done.emit(result)
