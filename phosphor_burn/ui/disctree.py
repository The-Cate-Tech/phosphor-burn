# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dennis Godowsky
"""The two file panes. FileTree is where files are dragged from, DiscTree is where they land."""

from __future__ import annotations

from PySide6.QtCore import QMimeData, QPoint, Qt, Signal
from PySide6.QtGui import QColor, QDrag, QPainter, QPixmap
from PySide6.QtWidgets import QAbstractItemView, QTreeView, QTreeWidget

from .theme import tokens


def _repolish(w) -> None:
    w.style().unpolish(w)
    w.style().polish(w)
    w.update()


class FileTree(QTreeView):
    """Source pane. Dragging shows a small badge saying how many items are being carried."""

    def __init__(self) -> None:
        super().__init__()
        self.look = "modern"

    def startDrag(self, actions) -> None:
        rows = self.selectionModel().selectedRows(0)
        if not rows:
            return
        mime: QMimeData = self.model().mimeData(rows)
        if mime is None:
            return
        drag = QDrag(self)
        drag.setMimeData(mime)
        drag.setPixmap(self.drag_badge(len(rows), rows[0].data()))
        drag.setHotSpot(QPoint(12, 12))
        drag.exec(Qt.DropAction.CopyAction, Qt.DropAction.CopyAction)

    def drag_badge(self, count: int, first: str) -> QPixmap:
        t = tokens(self.look)
        text = str(first) if count == 1 else f"{count} items"
        text = text if len(text) <= 28 else text[:25] + "…"
        fm = self.fontMetrics()
        w, h = fm.horizontalAdvance(text) + 28, fm.height() + 14
        pm = QPixmap(w, h)
        pm.fill(Qt.GlobalColor.transparent)
        p = QPainter(pm)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setBrush(QColor(t["ACCENT"]))
        p.setPen(Qt.PenStyle.NoPen)
        p.setOpacity(0.92)
        p.drawRoundedRect(0, 0, w, h, 8, 8)
        p.setOpacity(1)
        p.setPen(QColor(t["PANEL_BG"]))
        p.drawText(pm.rect(), Qt.AlignmentFlag.AlignCenter, text)
        p.end()
        return pm


class DiscTree(QTreeWidget):
    pathsDropped = Signal(list)
    removeRequested = Signal()

    def __init__(self) -> None:
        super().__init__()
        self.look = "modern"
        self.setHeaderLabels(["On the disc", "Size", "Files"])
        self.setAcceptDrops(True)
        self.setDragDropMode(QAbstractItemView.DragDropMode.DropOnly)
        self.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.setRootIsDecorated(False)
        self.setAlternatingRowColors(True)
        self.setColumnWidth(0, 300)
        self.setProperty("dropping", False)

    def _urls(self, event) -> list[str]:
        return [u.toLocalFile() for u in event.mimeData().urls() if u.isLocalFile()]

    def _set_dropping(self, on: bool) -> None:
        if self.property("dropping") != on:
            self.setProperty("dropping", on)
            _repolish(self)

    @property
    def dropping(self) -> bool:
        return bool(self.property("dropping"))

    def dragEnterEvent(self, event) -> None:
        if self._urls(event):
            event.acceptProposedAction()
            self._set_dropping(True)
        else:
            event.ignore()

    def dragMoveEvent(self, event) -> None:
        (event.acceptProposedAction() if self._urls(event) else event.ignore())

    def dragLeaveEvent(self, event) -> None:
        self._set_dropping(False)
        super().dragLeaveEvent(event)

    def dropEvent(self, event) -> None:
        self._set_dropping(False)
        paths = self._urls(event)
        if paths:
            event.acceptProposedAction()
            self.pathsDropped.emit(paths)

    def paintEvent(self, event) -> None:
        super().paintEvent(event)
        if self.topLevelItemCount() == 0:
            p = QPainter(self.viewport())
            t = tokens(self.look)
            p.setPen(QColor(t["ACCENT"] if self.dropping else t["DIM"]))
            msg = "Drop here to add to the disc" if self.dropping else \
                "Drag files and folders here\nor right-click a file and choose Add to disc"
            p.drawText(self.viewport().rect(), Qt.AlignmentFlag.AlignCenter, msg)

    def keyPressEvent(self, event) -> None:
        if event.key() in (Qt.Key.Key_Delete, Qt.Key.Key_Backspace):
            self.removeRequested.emit()
        else:
            super().keyPressEvent(event)
