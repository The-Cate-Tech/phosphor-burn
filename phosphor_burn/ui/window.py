# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dennis Godowsky
"""The window. It builds a plan from clicks; only the Burn confirm dialog can start a burn (D4)."""

from __future__ import annotations

import os
import shutil
import tempfile
import time
from pathlib import Path

from PySide6.QtCore import QDir, QEvent, QStandardPaths, Qt, QUrl
from PySide6.QtGui import QDesktopServices, QIcon
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QFileDialog,
                               QFileSystemModel, QFrame, QHBoxLayout, QLabel, QLineEdit,
                               QListWidget, QListWidgetItem, QMainWindow, QMenu, QMessageBox,
                               QProgressBar, QPushButton, QSplitter, QTreeView, QTreeWidgetItem,
                               QVBoxLayout, QWidget)

from .. import __version__
from ..core import (PRESETS, DiscProject, Media, MediaError, Place, ProjectError, Scan, build_image,
                    burn_image, check_fits, check_space, detect, estimate_image_bytes,
                    hash_project, list_places, mount_device, scan_path, verify_device,
                    verify_image)
from ..core.verify import mount_for_verify
from ..core.util import fmt_bytes
from .disctree import DiscTree, FileTree
from .meter import CapacityMeter
from .theme import LOOKS, stylesheet
from .workers import Worker

FROM_DRIVE = "Size from the disc in the drive"
DATA_DIR = Path(__file__).resolve().parent.parent / "data"


def work_dir() -> Path:
    """Images go in the cache folder, not /tmp, which may be RAM."""
    base = Path(QStandardPaths.writableLocation(QStandardPaths.CacheLocation) or Path.home() / ".cache")
    base = base.parent / "phosphor-burn" if base.name != "phosphor-burn" else base
    base.mkdir(parents=True, exist_ok=True)
    return base


class MainWindow(QMainWindow):
    def __init__(self, look: str = "modern", test_target: str | None = None) -> None:
        super().__init__()
        self.look = look if look in LOOKS else "modern"
        self.test_dir: Path | None = Path(test_target) if test_target else None
        self.project = DiscProject()
        self.scans: dict[str, Scan] = {}
        self.media = Media("/dev/sr0")
        self.busy = False
        self._size_chosen = False
        self._last_detect = 0.0
        self._workers: list[Worker] = []
        self.setWindowTitle("Phosphor Burn" + ("  [TEST MODE: writes a file, not a disc]" if self.test_dir else ""))
        icon = DATA_DIR / "phosphor-burn.svg"
        if icon.exists():
            self.setWindowIcon(QIcon(str(icon)))
        self.resize(1320, 780)
        self._build()
        self._apply_look()
        self.navigate(str(Path.home()))
        self.refresh_places()
        self.detect_disc(auto=True)
        self.refresh()

    def _build(self) -> None:
        root = QWidget()
        self.setCentralWidget(root)
        v = QVBoxLayout(root)
        v.setContentsMargins(14, 12, 14, 12)
        v.setSpacing(10)

        top = QHBoxLayout()
        title = QLabel("Phosphor Burn")
        title.setObjectName("h")
        top.addWidget(title)
        top.addSpacing(16)
        self.device = QLineEdit("/dev/sr0")
        self.device.setFixedWidth(120)
        top.addWidget(QLabel("Drive"))
        top.addWidget(self.device)
        self.btn_detect = QPushButton("Check disc")
        self.btn_detect.clicked.connect(lambda: self.detect_disc())
        top.addWidget(self.btn_detect)
        self.size_combo = QComboBox()
        self.size_combo.addItem(FROM_DRIVE)
        self.size_combo.addItems(sorted(PRESETS))
        if self.test_dir:
            self.size_combo.setCurrentIndex(self.size_combo.findText("BD-R DL 50 GB"))
        self.size_combo.currentIndexChanged.connect(self.refresh)
        self.size_combo.activated.connect(lambda _i: setattr(self, "_size_chosen", True))
        top.addWidget(self.size_combo)
        top.addStretch(1)
        self.look_combo = QComboBox()
        self.look_combo.addItems(LOOKS)
        self.look_combo.setCurrentText(self.look)
        self.look_combo.currentTextChanged.connect(self.set_look)
        top.addWidget(QLabel("Look"))
        top.addWidget(self.look_combo)
        v.addLayout(top)

        self.disc_label = QLabel("No disc checked yet")
        self.disc_label.setObjectName("dim")
        v.addWidget(self.disc_label)

        split = QSplitter(Qt.Horizontal)
        left = QWidget()
        lv = QVBoxLayout(left)
        lv.setContentsMargins(0, 0, 0, 0)
        nav = QHBoxLayout()
        self.btn_back = QPushButton("<")
        self.btn_back.setToolTip("Back")
        self.btn_back.setFixedWidth(36)
        self.btn_back.clicked.connect(self.go_back)
        self.btn_up = QPushButton("^")
        self.btn_up.setToolTip("Up one folder")
        self.btn_up.setFixedWidth(36)
        self.btn_up.clicked.connect(self.go_up)
        self.path_edit = QLineEdit()
        self.path_edit.setPlaceholderText("Type a folder path and press Enter")
        self.path_edit.returnPressed.connect(lambda: self.navigate(self.path_edit.text().strip()))
        self.hidden_box = QCheckBox("Hidden")
        self.hidden_box.toggled.connect(self._toggle_hidden)
        for w in (self.btn_back, self.btn_up):
            nav.addWidget(w)
        nav.addWidget(self.path_edit, 1)
        nav.addWidget(self.hidden_box)
        lv.addLayout(nav)

        browse = QSplitter(Qt.Horizontal)
        side = QWidget()
        sv = QVBoxLayout(side)
        sv.setContentsMargins(0, 0, 0, 0)
        sh = QHBoxLayout()
        sl = QLabel("Places")
        sl.setObjectName("dim")
        sh.addWidget(sl)
        sh.addStretch(1)
        self.btn_refresh_places = QPushButton("Rescan")
        self.btn_refresh_places.setToolTip("Look for drives again")
        self.btn_refresh_places.setMinimumWidth(92)
        self.btn_refresh_places.clicked.connect(self.refresh_places)
        sh.addWidget(self.btn_refresh_places)
        sv.addLayout(sh)
        self.places_list = QListWidget()
        self.places_list.itemClicked.connect(self._place_clicked)
        sv.addWidget(self.places_list)
        browse.addWidget(side)

        self.places: list[Place] = []
        self.history: list[str] = []
        self.model = QFileSystemModel()
        self.model.setRootPath("/")
        self.model.setFilter(QDir.AllEntries | QDir.NoDotAndDotDot)
        self.files = FileTree()
        self.files.setModel(self.model)
        self.files.setDragEnabled(True)
        self.files.setDragDropMode(QAbstractItemView.DragOnly)
        self.files.setSelectionMode(QAbstractItemView.ExtendedSelection)
        self.files.setColumnWidth(0, 260)
        self.files.hideColumn(2)
        self.files.doubleClicked.connect(self._file_double_clicked)
        self.files.setContextMenuPolicy(Qt.CustomContextMenu)
        self.files.customContextMenuRequested.connect(self._files_menu)
        browse.addWidget(self.files)
        browse.setSizes([170, 420])
        lv.addWidget(browse, 1)
        hint = QLabel("Double-click a folder to open it. Drag files or folders to the right, or select and press Add.")
        hint.setObjectName("dim")
        hint.setWordWrap(True)
        lv.addWidget(hint)
        split.addWidget(left)

        right = QWidget()
        rv = QVBoxLayout(right)
        rv.setContentsMargins(0, 0, 0, 0)
        rh = QHBoxLayout()
        rl = QLabel("The disc")
        rl.setObjectName("dim")
        rh.addWidget(rl)
        rh.addStretch(1)
        rh.addWidget(QLabel("Label"))
        self.label_edit = QLineEdit(self.project.label)
        self.label_edit.setMaximumWidth(190)
        self.label_edit.editingFinished.connect(self._label_changed)
        rh.addWidget(self.label_edit)
        rv.addLayout(rh)
        self.disc = DiscTree()
        self.disc.pathsDropped.connect(self.add_paths)
        self.disc.removeRequested.connect(self.remove_selected)
        self.disc.setContextMenuPolicy(Qt.CustomContextMenu)
        self.disc.customContextMenuRequested.connect(self._disc_menu)
        rv.addWidget(self.disc)
        split.addWidget(right)
        split.setSizes([700, 560])
        v.addWidget(split, 1)

        row = QHBoxLayout()
        self.btn_add = QPushButton("Add  →")
        self.btn_add.clicked.connect(self.add_selected)
        self.btn_remove = QPushButton("←  Remove")
        self.btn_remove.clicked.connect(self.remove_selected)
        self.btn_clear = QPushButton("Clear")
        self.btn_clear.clicked.connect(self.clear_all)
        for b in (self.btn_add, self.btn_remove, self.btn_clear):
            row.addWidget(b)
        row.addStretch(1)
        self.btn_open = QPushButton("Open disc in files")
        self.btn_open.clicked.connect(self.open_disc)
        self.btn_verify = QPushButton("Verify disc")
        self.btn_verify.clicked.connect(self.verify_disc)
        row.addWidget(self.btn_open)
        row.addWidget(self.btn_verify)
        v.addLayout(row)

        card = QFrame()
        card.setObjectName("card")
        cv = QVBoxLayout(card)
        self.meter = CapacityMeter(self.look)
        cv.addWidget(self.meter)
        bottom = QHBoxLayout()
        self.status = QLabel("Add files to begin.")
        self.status.setWordWrap(True)
        bottom.addWidget(self.status, 1)
        self.bar = QProgressBar()
        self.bar.setFixedWidth(260)
        self.bar.setVisible(False)
        bottom.addWidget(self.bar)
        self.btn_burn = QPushButton("Burn")
        self.btn_burn.setObjectName("burn")
        self.btn_burn.setMinimumWidth(130)
        self.btn_burn.clicked.connect(self.start_burn)
        bottom.addWidget(self.btn_burn)
        cv.addLayout(bottom)
        v.addWidget(card)

    def _apply_look(self) -> None:
        self.setStyleSheet(stylesheet(self.look))
        self.meter.set_look(self.look)
        self.files.look = self.disc.look = self.look
        self.disc.viewport().update()

    def set_look(self, look: str) -> None:
        self.look = look
        self.files.look = look
        self.disc.look = look
        self._apply_look()

    def navigate(self, path: str, remember: bool = True) -> bool:
        p = Path(path).expanduser()
        if not p.is_dir():
            self.status.setText(f"Problem: {path or 'that'} is not a folder I can open.")
            return False
        path = str(p.resolve())
        self.files.setRootIndex(self.model.index(path))
        self.path_edit.setText(path)
        if remember and (not self.history or self.history[-1] != path):
            self.history.append(path)
        self.btn_back.setEnabled(len(self.history) > 1)
        self.btn_up.setEnabled(path != "/")
        return True

    def go_up(self) -> None:
        self.navigate(str(Path(self.path_edit.text()).parent))

    def go_back(self) -> None:
        if len(self.history) > 1:
            self.history.pop()
            self.navigate(self.history[-1], remember=False)

    def _toggle_hidden(self, on: bool) -> None:
        flt = QDir.AllEntries | QDir.NoDotAndDotDot
        self.model.setFilter(flt | QDir.Hidden if on else flt)

    def _file_double_clicked(self, index) -> None:
        if self.model.isDir(index):
            self.navigate(self.model.filePath(index))

    def refresh_places(self) -> None:
        def done(places) -> None:
            self.places = places
            self.places_list.clear()
            for pl in places:
                item = QListWidgetItem(pl.name + (f"\n{pl.subtitle()}" if pl.kind == "drive" else ""))
                item.setData(Qt.UserRole, pl)
                self.places_list.addItem(item)

        self._run(lambda _p: list_places(), done)

    def _place_clicked(self, item: QListWidgetItem) -> None:
        pl: Place = item.data(Qt.UserRole)
        if pl.mounted:
            self.navigate(pl.path)
            return
        self.status.setText(f"Mounting {pl.name}…")
        self.busy = True
        self.refresh()

        def done(path: str) -> None:
            self.busy = False
            self.refresh()
            self.refresh_places()
            if self.navigate(path):
                self.status.setText(f"Mounted {pl.name} at {path}.")

        self._run(lambda _p: mount_device(pl.device, self.places), done)

    def capacity(self) -> tuple[int, str]:
        if self.size_combo.currentText() != FROM_DRIVE:
            name = self.size_combo.currentText()
            return PRESETS[name] * 2048, name
        if self.media.has_disc:
            return self.media.capacity_bytes, "the disc in the drive"
        return 0, "no disc"

    def used_estimate(self) -> int:
        total = Scan()
        for sc in self.scans.values():
            total += sc
        return estimate_image_bytes(total) if (total.files or total.dirs) else 0

    def burn_ready(self) -> tuple[bool, str]:
        if not self.project.entries:
            return False, "Add files to begin."
        if len(self.scans) < len(self.project.entries):
            return False, "Measuring what you added…"
        cap, src = self.capacity()
        used = self.used_estimate()
        if not self.test_dir:
            if not self.media.has_disc:
                return False, "Put a blank disc in the drive and click Check disc."
            if not self.media.is_blank:
                return False, "That disc is not blank. Phosphor Burn only writes blank discs."
            if not self.size_combo.currentText() == FROM_DRIVE:
                return False, "Choose “Size from the disc in the drive” to burn for real."
        if cap == 0:
            return False, "Pick a disc size above, or put a disc in the drive and click Check disc."
        if used > cap:
            return False, f"Too much: {fmt_bytes(used - cap)} over what {src} holds."
        return True, f"Ready: {len(self.project.entries)} item(s), about {fmt_bytes(used)} on {src}."

    def refresh(self) -> None:
        cap, _ = self.capacity()
        self.meter.set_values(self.used_estimate(), cap)
        ok, msg = self.burn_ready()
        if not self.busy:
            self.status.setText(msg)
        self.btn_burn.setEnabled(ok and not self.busy)
        for b in (self.btn_add, self.btn_remove, self.btn_clear, self.btn_detect,
                  self.btn_open, self.btn_verify):
            b.setEnabled(not self.busy)

    def _run(self, fn, on_done, on_progress=None) -> Worker:
        w = Worker(fn, self)
        self._workers.append(w)
        if on_progress:
            w.progress.connect(on_progress)
        w.done.connect(on_done)
        w.failed.connect(self._failed)
        w.finished.connect(lambda: self._workers.remove(w) if w in self._workers else None)
        w.start()
        return w

    def _failed(self, msg: str) -> None:
        self.busy = False
        self.bar.setVisible(False)
        self.status.setText(f"Problem: {msg}")
        self.refresh()
        self.status.setText(f"Problem: {msg}")

    def _show_progress(self, stage: str, done, total) -> None:
        names = {"hash": "Checksums", "image": "Building disc image", "burn": "Burning",
                 "verify": "Verifying"}
        self.bar.setMaximum(1000)
        self.bar.setValue(int(done * 1000 / total) if total else 0)
        self.bar.setFormat(f"{names.get(stage, stage)} %p%".replace("%p%", f"{done * 100 // total if total else 0}%"))

    def _label_changed(self) -> None:
        try:
            self.project.set_label(self.label_edit.text().strip())
        except ProjectError as exc:
            self.label_edit.setText(self.project.label)
            self.status.setText(f"Problem: {exc}")

    def detect_disc(self, auto: bool = False) -> None:
        """Read the disc. On success the size follows the disc, unless you picked a size yourself."""
        if self.busy:
            return
        dev = self.device.text().strip()
        self._last_detect = time.monotonic()
        if not auto:
            self.busy = True
            self.status.setText("Reading the disc…")
            self.refresh()

        def job(_p):
            try:
                return detect(dev)
            except MediaError as exc:
                if not auto:
                    raise
                return str(exc)

        def done(m) -> None:
            self.busy = False
            if isinstance(m, str):
                self.disc_label.setText("No disc information yet. Put a disc in and click Check disc.")
                self.refresh()
                return
            self.media = m
            self.disc_label.setText(m.describe())
            if m.has_disc and m.capacity_bytes and not self._size_chosen:
                self.size_combo.setCurrentIndex(0)
            self.refresh()

        self._run(job, done)

    def changeEvent(self, event) -> None:
        super().changeEvent(event)
        if event.type() == QEvent.ActivationChange and self.isActiveWindow() and not self.busy \
                and time.monotonic() - self._last_detect > 15:
            self.detect_disc(auto=True)

    def _files_menu(self, pos) -> None:
        self.build_files_menu(pos).exec(self.files.viewport().mapToGlobal(pos))

    def build_files_menu(self, pos) -> QMenu:
        idx = self.files.indexAt(pos)
        if idx.isValid() and not self.files.selectionModel().isSelected(idx):
            self.files.setCurrentIndex(idx)
        menu = QMenu(self)
        n = len(self.files.selectionModel().selectedRows(0))
        add = menu.addAction("Add to disc" if n <= 1 else f"Add {n} items to disc")
        add.setEnabled(n > 0 and not self.busy)
        add.triggered.connect(self.add_selected)
        if n == 1 and self.model.isDir(self.files.selectionModel().selectedRows(0)[0]):
            menu.addAction("Open folder").triggered.connect(
                lambda: self.navigate(self.model.filePath(self.files.selectionModel().selectedRows(0)[0])))
        return menu

    def _disc_menu(self, pos) -> None:
        self.build_disc_menu(pos).exec(self.disc.viewport().mapToGlobal(pos))

    def build_disc_menu(self, pos) -> QMenu:
        idx = self.disc.indexAt(pos)
        if idx.isValid() and not self.disc.selectionModel().isSelected(idx):
            self.disc.setCurrentItem(self.disc.itemFromIndex(idx))
        menu = QMenu(self)
        rm = menu.addAction("Remove from disc")
        rm.setEnabled(bool(self.disc.selectedItems()) and not self.busy)
        rm.triggered.connect(self.remove_selected)
        menu.addAction("Clear the disc").triggered.connect(self.clear_all)
        return menu

    def add_selected(self) -> None:
        idx = list(self.files.selectionModel().selectedRows(0))
        self.add_paths([self.model.filePath(i) for i in idx])

    def add_paths(self, paths: list[str]) -> None:
        for path in paths:
            try:
                entry = self.project.add(path)
            except ProjectError as exc:
                self.status.setText(f"Problem: {exc}")
                continue
            item = QTreeWidgetItem([entry.name, "measuring…", ""])
            item.setData(0, Qt.UserRole, entry.name)
            self.disc.addTopLevelItem(item)
            self._run(lambda _p, e=entry: (e.name, scan_path(e.src, e.name)),
                      lambda res, it=item: self._scanned(it, res))
        self.refresh()

    def _scanned(self, item: QTreeWidgetItem, res) -> None:
        name, sc = res
        if not any(e.name == name for e in self.project.entries):
            return
        self.scans[name] = sc
        item.setText(1, fmt_bytes(sc.bytes))
        item.setText(2, str(sc.files))
        if sc.skipped:
            item.setToolTip(0, "Left out:\n" + "\n".join(sc.skipped[:20]))
            self.status.setText(f"{len(sc.skipped)} thing(s) in {name} can't go on a disc and were left out (symlinks, odd names, unreadable).")
        self.refresh()

    def remove_selected(self) -> None:
        for it in self.disc.selectedItems():
            name = it.data(0, Qt.UserRole)
            self.project.remove(name)
            self.scans.pop(name, None)
            self.disc.takeTopLevelItem(self.disc.indexOfTopLevelItem(it))
        self.refresh()

    def clear_all(self) -> None:
        self.project.clear()
        self.scans.clear()
        self.disc.clear()
        self.refresh()

    def confirm_burn(self, text: str) -> bool:
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Warning)
        box.setWindowTitle("Burn this disc?")
        box.setText(text)
        burn = box.addButton("Burn it", QMessageBox.AcceptRole)
        cancel = box.addButton("Cancel", QMessageBox.RejectRole)
        box.setDefaultButton(cancel)
        box.exec()
        return box.clickedButton() is burn

    def start_burn(self) -> None:
        ok, _ = self.burn_ready()
        if not ok or self.busy:
            return
        cap, src = self.capacity()
        where = "a test file (no disc is touched)" if self.test_dir else f"the disc in {self.device.text().strip()}"
        sc = Scan()
        for s in self.scans.values():
            sc += s
        text = (f"Write {sc.files} files ({fmt_bytes(sc.bytes)}) with label {self.project.label} to {where}.\n\n"
                + ("" if self.test_dir else "This cannot be undone. M-DISC is permanent and the data is NOT encrypted.\n"
                   "Anything secret (keys, tokens, .env files) will be readable by anyone with the disc."))
        if not self.confirm_burn(text):
            self.status.setText("Cancelled. Nothing was written.")
            return
        self._burn_confirmed()

    def _burn_confirmed(self) -> None:
        project = self.project
        dev = self.device.text().strip()
        test_dir = self.test_dir
        media = self.media
        self.busy = True
        self.bar.setVisible(True)
        self.refresh()
        self.status.setText("Working…")

        def job(progress):
            wd = work_dir()
            tmp = Path(tempfile.mkdtemp(prefix="img-", dir=wd))
            try:
                check_space(tmp, estimate_image_bytes(project.scan()))
                hashes = hash_project(project, progress)
                img = tmp / "disc.img"
                info = build_image(project, img, hashes=hashes, progress=progress)
                if test_dir:
                    test_dir.mkdir(parents=True, exist_ok=True)
                    target = test_dir / "test-disc.img"
                    burn_image(img, f"stdio:{target}", confirmed=True, eject=False, progress=progress)
                    res = verify_image(target, progress)
                    return f"Test finished. {res.summary()}. File: {target}"
                check_fits(img, media)
                burn_image(img, dev, confirmed=True, eject=True, progress=progress)
                return (f"Burned {info.files} files. The disc was ejected. Put it back in the drive, "
                        "wait for it to spin up, then click Verify disc.")
            finally:
                shutil.rmtree(tmp, ignore_errors=True)

        def done(msg: str) -> None:
            self.busy = False
            self.bar.setVisible(False)
            self.refresh()
            self.status.setText(msg)

        self._run(job, done, self._show_progress)

    def verify_disc(self) -> None:
        dev = self.device.text().strip()
        self.busy = True
        self.bar.setVisible(True)
        self.refresh()
        self.status.setText("Verifying the disc…")

        def done(res) -> None:
            self.busy = False
            self.bar.setVisible(False)
            self.refresh()
            self.status.setText(f"Disc check ({res.fstype or 'unknown filesystem'}): {res.summary()}")

        self._run(lambda p: verify_device(dev, p), done, self._show_progress)

    def open_disc(self) -> None:
        dev = self.device.text().strip()

        def done(res) -> None:
            self.busy = False
            self.refresh()
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(res[0])))
            self.status.setText(f"Opened {res[0]} ({res[1]}). The disc is read-only.")

        self.busy = True
        self.refresh()
        self._run(lambda _p: mount_for_verify(dev), done)
