# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dennis Godowsky
"""My discs: which file is on which disc, and when each disc was last checked (D28)."""

from __future__ import annotations

from PySide6.QtCore import Qt, QTimer
from PySide6.QtWidgets import (QDialog, QHBoxLayout, QLabel, QLineEdit, QMessageBox, QPushButton, QTreeWidget,
                               QTreeWidgetItem, QVBoxLayout)

from ..core import catalog
from ..core.util import fmt_bytes


class DiscsDialog(QDialog):
    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self.setWindowTitle("My discs")
        self.resize(860, 520)
        v = QVBoxLayout(self)
        self.find = QLineEdit()
        self.find.setPlaceholderText("Find a file or a disc label")
        self.find.setClearButtonEnabled(True)
        v.addWidget(self.find)
        self.tree = QTreeWidget()
        self.tree.setHeaderLabels(["Disc", "Burned", "Kind", "Size", "Last check"])
        for i, w in enumerate((300, 130, 110, 90, 170)):
            self.tree.setColumnWidth(i, w)
        v.addWidget(self.tree, 1)
        self.note = QLabel("Discs burned or checked on this computer. The list stays here.")
        self.note.setObjectName("dim")
        self.note.setWordWrap(True)
        row = QHBoxLayout()
        row.addWidget(self.note, 1)
        self.btn_forget = QPushButton("Forget this disc")
        self.btn_forget.clicked.connect(self.forget)
        row.addWidget(self.btn_forget)
        close = QPushButton("Close")
        close.clicked.connect(self.accept)
        row.addWidget(close)
        v.addLayout(row)
        self._wait = QTimer(self)  # search once typing pauses, not on every key
        self._wait.setSingleShot(True)
        self._wait.setInterval(200)
        self._wait.timeout.connect(self.fill)
        self.find.textChanged.connect(lambda _t: self._wait.start())
        self.tree.itemSelectionChanged.connect(lambda: self.btn_forget.setEnabled(bool(self.tree.selectedItems())))
        self.fill()

    def fill(self) -> None:
        query = self.find.text()
        self.tree.clear()
        found = catalog.search(query)
        for disc, hits in found:
            it = QTreeWidgetItem([disc.label or "(no label)", disc.burned or "elsewhere", disc.media,
                                  fmt_bytes(disc.bytes) if disc.bytes else "", disc.last_check])
            it.setData(0, Qt.ItemDataRole.UserRole, disc.id)
            self.tree.addTopLevelItem(it)
            files = hits if query.strip() else disc.files[:500]
            for f in files:
                it.addChild(QTreeWidgetItem([f]))
            if not query.strip() and len(disc.files) > 500:
                it.addChild(QTreeWidgetItem([f"…and {len(disc.files) - 500} more; search to find them"]))
            it.setExpanded(bool(query.strip()))
        self.btn_forget.setEnabled(False)
        if query.strip() and not found:
            self.note.setText("No disc has that. Discs burned before 0.2.0 appear once you verify them.")
        else:
            self.note.setText("Discs burned or checked on this computer. The list stays on this computer.")

    def forget(self) -> None:
        items = self.tree.selectedItems()
        if not items:
            return
        top = items[0].parent() or items[0]
        if QMessageBox.question(self, "Forget this disc?", f"Take {top.text(0)} off the list? The disc itself is "
                                "not touched, and it comes back if you verify it again.") \
                == QMessageBox.StandardButton.Yes:
            catalog.forget(top.data(0, Qt.ItemDataRole.UserRole))
            self.fill()
