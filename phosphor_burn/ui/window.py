# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dennis Godowsky
"""The window. It builds a plan from clicks; only the Burn confirm dialog can start a burn (D4)."""

from __future__ import annotations

import shutil
import tempfile
import time
from pathlib import Path

from PySide6.QtCore import QDir, QEvent, QStandardPaths, Qt, QTimer, QUrl
from PySide6.QtGui import QDesktopServices, QIcon
from PySide6.QtWidgets import (QAbstractItemView, QCheckBox, QComboBox, QFileSystemModel, QFrame, QHBoxLayout, QLabel, QLineEdit,
                               QListWidget, QListWidgetItem, QMainWindow, QMenu, QMessageBox,
                               QProgressBar, QPushButton, QSplitter, QTreeWidgetItem,
                               QVBoxLayout, QWidget)

from ..core.burn import SPEEDS
from .. import desktop
from ..core import (PRESETS, DiscProject, Media, MediaError, Place, ProjectError, Scan, build_image,
                    burn_image, check_fits, check_space, detect, eject_disc, estimate_image_bytes,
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
    base = Path(QStandardPaths.writableLocation(QStandardPaths.StandardLocation.CacheLocation) or Path.home() / ".cache")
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
        self._busy_jobs = 0  # jobs that lock the window; see _run(hold=True)
        self._burning = False
        self._last_detect = 0.0
        self._detecting = False
        self._detect_error = ""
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
        # Watch for a disc going in, so nobody has to know about "Check disc" (D19).
        self._poll = QTimer(self)
        self._poll.setInterval(4000)
        self._poll.timeout.connect(self._poll_disc)
        self._poll.start()

    @property
    def busy(self) -> bool:
        """True while any job that locks the window runs. A count, not an on/off switch, so a
        short job (mounting a drive) finishing can never unlock the window during a burn."""
        return self._busy_jobs > 0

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
        # Only when run from an AppImage that has no menu entry yet: without one, GNOME and KDE
        # on Wayland show a generic icon in the dock (D24).
        self.btn_grid = QPushButton("Add to app grid")
        self.btn_grid.setToolTip("Adds Phosphor Burn to your app grid and menu, with its icon, "
                                 "for your account only. Nothing else is changed.")
        self.btn_grid.clicked.connect(self.add_to_app_grid)
        self.btn_grid.setVisible(desktop.needs_entry())
        top.addWidget(self.btn_grid)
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

        split = QSplitter(Qt.Orientation.Horizontal)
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

        browse = QSplitter(Qt.Orientation.Horizontal)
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
        self.model.setFilter(QDir.Filter.AllEntries | QDir.Filter.NoDotAndDotDot)
        self.files = FileTree()
        self.files.setModel(self.model)
        self.files.setDragEnabled(True)
        self.files.setDragDropMode(QAbstractItemView.DragDropMode.DragOnly)
        self.files.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.files.setColumnWidth(0, 260)
        self.files.hideColumn(2)
        self.files.doubleClicked.connect(self._file_double_clicked)
        self.files.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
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
        rv.setContentsMargins(10, 0, 0, 0)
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
        self.disc.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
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
        self.hint = QFrame()
        self.hint.setObjectName("hint")
        hv = QHBoxLayout(self.hint)
        hv.setContentsMargins(12, 8, 8, 8)
        self.hint_text = QLabel()
        self.hint_text.setObjectName("hinttext")
        self.hint_text.setWordWrap(True)
        hv.addWidget(self.hint_text, 1)
        self.btn_fix = QPushButton()
        self.btn_fix.clicked.connect(self._do_fix)
        hv.addWidget(self.btn_fix)
        cv.addWidget(self.hint)
        self.meter = CapacityMeter(self.look)
        cv.addWidget(self.meter)
        bottom = QHBoxLayout()
        self.status = QLabel("")
        self.status.setWordWrap(True)
        bottom.addWidget(self.status, 1)
        self.bar = QProgressBar()
        self.bar.setFixedWidth(260)
        self.bar.setVisible(False)
        bottom.addWidget(self.bar)
        self.speed_combo = QComboBox()
        self.speed_combo.setToolTip("Slower can record more cleanly. The drive may treat this only as a hint.")
        for sp in SPEEDS:
            self.speed_combo.addItem("Speed: drive decides" if sp == "auto" else f"Speed: {sp[:-1]}x", sp)
        self.speed_combo.setCurrentIndex(self.speed_combo.findData("4b"))
        bottom.addWidget(self.speed_combo)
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
        flt = QDir.Filter.AllEntries | QDir.Filter.NoDotAndDotDot
        self.model.setFilter(flt | QDir.Filter.Hidden if on else flt)

    def _file_double_clicked(self, index) -> None:
        if self.model.isDir(index):
            self.navigate(self.model.filePath(index))

    def refresh_places(self) -> None:
        def done(places) -> None:
            self.places = places
            self.places_list.clear()
            for pl in places:
                item = QListWidgetItem(pl.name + (f"\n{pl.subtitle()}" if pl.kind == "drive" else ""))
                item.setData(Qt.ItemDataRole.UserRole, pl)
                self.places_list.addItem(item)

        self._run(lambda _p: list_places(), done)

    def _place_clicked(self, item: QListWidgetItem) -> None:
        pl: Place = item.data(Qt.ItemDataRole.UserRole)
        if pl.path is not None:
            self.navigate(pl.path)
            return
        if self.busy:
            return
        self.status.setText(f"Mounting {pl.name}…")

        def done(path: str) -> None:
            self.refresh_places()
            if self.navigate(path):
                self.status.setText(f"Mounted {pl.name} at {path}.")

        places, device = list(self.places), pl.device or ""
        self._run(lambda _p: mount_device(device, places), done, hold=True)

    def capacity(self) -> tuple[int, str]:
        """A real burn always uses the disc's own size; the dropdown is for planning without one."""
        if self._disc_sets_size():
            return self.media.capacity_bytes, "this disc"
        if self.size_combo.currentText() != FROM_DRIVE:
            name = self.size_combo.currentText()
            return PRESETS[name] * 2048, f"a {name} disc"
        if self.media.is_blank:
            return self.media.capacity_bytes, "this disc"
        return 0, "no disc"

    def _disc_sets_size(self) -> bool:
        """A blank disc in the drive decides the size for a real burn. A used disc does not."""
        return bool(not self.test_dir and self.media.is_blank and self.media.capacity_bytes)

    def used_estimate(self) -> int:
        total = Scan()
        for sc in self.scans.values():
            total += sc
        return estimate_image_bytes(total) if (total.files or total.dirs) else 0

    def blocker(self) -> tuple[str, str, str] | None:
        """What stops a burn right now, in plain words: (kind, message, fix). None when ready.

        kind is "info" (nothing wrong, just a next step) or "warn". fix is "", "detect" or "eject",
        and names the button shown next to the message.
        """
        if not self.project.entries:
            return ("info", "Step 1: drag files or folders from the left onto the disc on the right "
                    "(or right-click them and choose Add to disc).", "")
        if len(self.scans) < len(self.project.entries):
            return "info", "Measuring what you added…", ""
        if not self.test_dir:
            dev = self.device.text().strip()
            if self._detect_error:
                return "warn", f"Can't read the drive {dev}: {self._detect_error}", "detect"
            if not self.media.has_disc:
                return ("warn", "Step 2: put a blank disc in the drive. Phosphor Burn will notice it "
                        "within a few seconds.", "detect")
            if not self.media.is_blank:
                return ("warn", "The disc in the drive already has data on it. If it is the one you just "
                        "burned, use Verify disc to check it. To burn again, eject it and put in a "
                        "blank disc: Phosphor Burn only writes to blank discs.", "eject")
        cap, src = self.capacity()
        if cap == 0:
            return "warn", "Pick a disc size at the top.", ""
        used = self.used_estimate()
        if used > cap:
            return ("warn", f"That is {fmt_bytes(used - cap)} too much for {src}. Remove something "
                    "from the list on the right.", "")
        return None

    def burn_ready(self) -> tuple[bool, str]:
        b = self.blocker()
        if b:
            return False, b[1]
        cap, src = self.capacity()
        return True, (f"Ready: {len(self.project.entries)} item(s), about "
                      f"{fmt_bytes(self.used_estimate())} on {src}. Click Burn.")

    def refresh(self) -> None:
        cap, _ = self.capacity()
        self.meter.set_values(self.used_estimate(), cap)
        real_disc = self._disc_sets_size()
        if real_disc and self.size_combo.currentIndex() != 0:
            self.size_combo.blockSignals(True)
            self.size_combo.setCurrentIndex(0)
            self.size_combo.blockSignals(False)
        self.size_combo.setEnabled(not real_disc and not self.busy)
        self.size_combo.setToolTip("Using the size of the disc in the drive." if real_disc else
                                   "With no disc in the drive, pick a size to plan what will fit.")
        ok, msg = self.burn_ready()
        b = self.blocker()
        self.hint.setVisible(not self.busy)
        self.hint_text.setText(msg)
        kind = b[0] if b else "ok"
        if self.hint.property("kind") != kind:
            self.hint.setProperty("kind", kind)
            self.hint.style().unpolish(self.hint)
            self.hint.style().polish(self.hint)
        fix = b[2] if b else ""
        self.btn_fix.setVisible(bool(fix))
        self.btn_fix.setText({"detect": "Check disc now", "eject": "Eject disc"}.get(fix, ""))
        self.btn_fix.setEnabled(not self.busy)
        self.btn_burn.setEnabled(bool(self.project.entries) and not self.busy)
        self.btn_burn.setToolTip("" if ok else msg)
        for bt in (self.btn_add, self.btn_remove, self.btn_clear, self.btn_detect,
                   self.btn_open, self.btn_verify, self.label_edit, self.device):
            bt.setEnabled(not self.busy)
        self.disc.setAcceptDrops(not self.busy)

    def _do_fix(self) -> None:
        b = self.blocker()
        if not b or self.busy:
            return
        if b[2] == "detect":
            self.detect_disc()
        elif b[2] == "eject":
            self.eject()

    def _poll_disc(self) -> None:
        if self.busy or self._detecting or self.test_dir or not self.isVisible():
            return
        b = self.blocker()
        if b and b[2] == "detect":
            self.detect_disc(auto=True)

    def eject(self) -> None:
        dev = self.device.text().strip()
        self.status.setText("Opening the drive…")

        def done(_r) -> None:
            self.media = Media(dev)
            self.disc_label.setText(f"{dev}: tray open")
            self.status.setText("Tray open. Put in a blank disc and close the tray.")
            self.refresh()

        self._run(lambda _p: eject_disc(dev), done, hold=True)

    def _run(self, fn, on_done, on_progress=None, hold: bool = False) -> Worker:
        """Run fn off the window thread. hold=True locks the window until this job ends."""
        w = Worker(fn, self)
        self._workers.append(w)
        if hold:
            self._busy_jobs += 1
        if on_progress:
            w.progress.connect(on_progress)
        w.done.connect(on_done)
        w.failed.connect(self._failed)

        def finished() -> None:
            if w in self._workers:
                self._workers.remove(w)
            if hold:
                self._busy_jobs -= 1
                if not self.busy:
                    self.bar.setVisible(False)
                self.refresh()

        w.finished.connect(finished)
        w.start()
        if hold:
            self.refresh()
        return w

    def running_jobs(self) -> int:
        return sum(1 for w in self._workers if w.isRunning())

    def _failed(self, msg: str) -> None:
        self.status.setText(f"Problem: {msg}")

    def _show_progress(self, stage: str, done, total) -> None:
        names = {"hash": "Checksums", "image": "Building disc image", "burn": "Burning",
                 "verify": "Verifying"}
        self.bar.setMaximum(1000)
        self.bar.setValue(int(done * 1000 / total) if total else 0)
        self.bar.setFormat(f"{names.get(stage, stage)} %p%".replace("%p%", f"{done * 100 // total if total else 0}%"))

    def _label_changed(self) -> None:
        if self.busy:
            self.label_edit.setText(self.project.label)
            return
        try:
            self.project.set_label(self.label_edit.text().strip())
        except ProjectError as exc:
            self.label_edit.setText(self.project.label)
            self.status.setText(f"Problem: {exc}")

    def detect_disc(self, auto: bool = False) -> None:
        """Read the disc. A real disc's size is always used for a real burn."""
        if self.busy or self._detecting:
            return
        dev = self.device.text().strip()
        self._last_detect = time.monotonic()
        self._detecting = True
        if not auto:
            self.status.setText("Reading the disc…")

        def job(_p):
            try:
                return detect(dev)
            except MediaError as exc:
                return str(exc)

        def done(m) -> None:
            self._detecting = False
            if not auto:
                self.status.setText("")
            if isinstance(m, str):
                self._detect_error = m
                self.media = Media(dev)
                self.disc_label.setText(f"{dev}: can't read the drive")
            else:
                self._detect_error = ""
                self.media = m
                self.disc_label.setText(m.describe())
            self.refresh()

        w = self._run(job, done, hold=not auto)
        w.failed.connect(lambda _m: setattr(self, "_detecting", False))

    def changeEvent(self, event) -> None:
        super().changeEvent(event)
        if event.type() == QEvent.Type.ActivationChange and self.isActiveWindow() and not self.busy \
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
        clr = menu.addAction("Clear the disc")
        clr.setEnabled(not self.busy)
        clr.triggered.connect(self.clear_all)
        return menu

    def add_selected(self) -> None:
        idx = list(self.files.selectionModel().selectedRows(0))
        self.add_paths([self.model.filePath(i) for i in idx])

    def _locked(self) -> bool:
        """The disc's contents may not change while a job runs: a burn reads them from its own copy,
        and a change half-way would make the disc disagree with its checksum list."""
        if self.busy:
            self.status.setText("Wait until the current job finishes before changing the disc.")
        return self.busy

    def add_paths(self, paths: list[str]) -> None:
        if self._locked():
            return
        for path in paths:
            try:
                entry = self.project.add(path)
            except ProjectError as exc:
                self.status.setText(f"Problem: {exc}")
                continue
            item = QTreeWidgetItem([entry.name, "measuring…", ""])
            item.setData(0, Qt.ItemDataRole.UserRole, entry.name)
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
        if self._locked():
            return
        for it in self.disc.selectedItems():
            name = it.data(0, Qt.ItemDataRole.UserRole)
            self.project.remove(name)
            self.scans.pop(name, None)
            self.disc.takeTopLevelItem(self.disc.indexOfTopLevelItem(it))
        self.refresh()

    def clear_all(self) -> None:
        if self._locked():
            return
        self.project.clear()
        self.scans.clear()
        self.disc.clear()
        self.refresh()

    def build_confirm(self, text: str, write_once: bool = False) -> tuple[QMessageBox, QPushButton]:
        """The one place a burn is agreed to (D4). A write-once disc adds a tick box to it (D19)."""
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Warning)
        box.setWindowTitle("Burn this disc?")
        box.setText(text)
        burn = box.addButton("Burn it", QMessageBox.ButtonRole.AcceptRole)
        cancel = box.addButton("Cancel", QMessageBox.ButtonRole.RejectRole)
        box.setDefaultButton(cancel)
        if write_once:
            tick = QCheckBox("I understand this disc is write-once and can never be erased", box)
            box.setCheckBox(tick)
            box.setProperty("tick", tick)  # keep the Python wrapper alive as long as the dialog
            burn.setEnabled(False)
            tick.toggled.connect(burn.setEnabled)
        return box, burn

    def confirm_burn(self, text: str, write_once: bool = False) -> bool:
        box, burn = self.build_confirm(text, write_once)
        box.exec()
        return box.clickedButton() is burn and burn.isEnabled()

    def explain_block(self, b: tuple[str, str, str]) -> tuple[QMessageBox, QPushButton | None]:
        box = QMessageBox(self)
        box.setIcon(QMessageBox.Icon.Information)
        box.setWindowTitle("Not ready to burn yet")
        box.setText(b[1])
        fix = None
        if b[2]:
            fix = box.addButton({"detect": "Check disc now", "eject": "Eject disc"}[b[2]],
                                QMessageBox.ButtonRole.ActionRole)
        box.addButton("OK", QMessageBox.ButtonRole.AcceptRole)
        return box, fix

    def start_burn(self) -> None:
        if self.busy:
            return
        b = self.blocker()
        if b:
            box, fix = self.explain_block(b)
            box.exec()
            if fix is not None and box.clickedButton() is fix:
                self._do_fix()
            return
        cap, src = self.capacity()
        where = "a test file (no disc is touched)" if self.test_dir else f"the disc in {self.device.text().strip()}"
        sc = Scan()
        for s in self.scans.values():
            sc += s
        speed = self.speed_combo.currentData()
        speed_txt = "the drive's own speed" if speed == "auto" else f"{speed[:-1]}x"
        disc_txt = ("" if self.test_dir else
                    f"Disc: {self.media.media_type or 'unknown'}"
                    f"{' (WRITE-ONCE, permanent)' if self.media.write_once else ' (rewritable)'}, "
                    f"{fmt_bytes(self.media.capacity_bytes)}.\n")
        text = (f"Write {sc.files} files ({fmt_bytes(sc.bytes)}) with label {self.project.label} to {where}.\n"
                f"{disc_txt}Burn speed: {speed_txt}.\n\n"
                + ("" if self.test_dir else
                   ("This cannot be undone. " if self.media.write_once else "") +
                   "The data is NOT encrypted.\n"
                   "Anything secret (keys, tokens, .env files) will be readable by anyone with the disc."))
        if sc.secrets:
            shown = "\n".join(f"  {s}" for s in sc.secrets[:8])
            more = f"\n  …and {len(sc.secrets) - 8} more" if len(sc.secrets) > 8 else ""
            text += ("\n\nTHESE LOOK LIKE SECRETS (keys, passwords, tokens):\n" + shown + more +
                     "\nIf they should not be on a disc anyone could read, Cancel and remove them.")
        once = bool(self.media.write_once and not self.test_dir)
        if not self.confirm_burn(text, once):
            self.status.setText("Cancelled. Nothing was written.")
            return
        self._burn_confirmed()

    def _burn_confirmed(self) -> None:
        # The job works from its own copy, so nothing done in the window can change it.
        project = DiscProject(self.project.label)
        project.entries = list(self.project.entries)
        dev = self.device.text().strip()
        test_dir = self.test_dir
        speed = self.speed_combo.currentData()
        self._burning = True
        self.bar.setVisible(True)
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
                    burn_image(img, f"stdio:{target}", confirmed=True, eject=False, speed=speed, progress=progress)
                    res = verify_image(target, progress)
                    return f"Test finished. {res.summary()}. File: {target}"
                # Read the disc again now: it may have been swapped since it was last checked.
                check_fits(img, detect(dev))
                burn_image(img, dev, confirmed=True, eject=True, speed=speed, progress=progress)
                return (f"Burned {info.files} files. The disc was ejected. Put it back in the drive, "
                        "wait for it to spin up, then click Verify disc.")
            finally:
                shutil.rmtree(tmp, ignore_errors=True)

        def done(msg: str) -> None:
            if not test_dir:
                self.media = Media(dev)  # ejected; the watcher reads it again when it goes back in
                self.disc_label.setText(f"{dev}: tray open")
            self.status.setText(msg)
            self.refresh()

        w = self._run(job, done, self._show_progress, hold=True)
        w.finished.connect(lambda: setattr(self, "_burning", False))

    def add_to_app_grid(self) -> None:
        try:
            entry = desktop.install()
        except OSError as exc:
            self.status.setText(f"Could not add it to the app grid: {exc}")
            return
        self.btn_grid.setVisible(False)
        self.status.setText(f"Added to your app grid ({entry}). If you move the AppImage, "
                            "start it once from its new place and add it again.")

    def closeEvent(self, event) -> None:
        """Closing mid-burn would leave xorriso writing with nobody watching, so it is refused."""
        if self._burning:
            QMessageBox.warning(self, "A burn is running",
                                "Phosphor Burn is writing a disc. Closing now could ruin it.\n\n"
                                "Wait until the burn finishes, then close.")
            event.ignore()
            return
        super().closeEvent(event)

    def verify_disc(self) -> None:
        dev = self.device.text().strip()
        self.bar.setVisible(True)
        self.status.setText("Verifying the disc…")

        def done(res) -> None:
            self.status.setText(f"Disc check ({res.fstype or 'unknown filesystem'}): {res.summary()}")

        self._run(lambda p: verify_device(dev, p), done, self._show_progress, hold=True)

    def open_disc(self) -> None:
        dev = self.device.text().strip()

        def done(res) -> None:
            QDesktopServices.openUrl(QUrl.fromLocalFile(str(res[0])))
            self.status.setText(f"Opened {res[0]} ({res[1]}). The disc is read-only.")

        self._run(lambda _p: mount_for_verify(dev), done, hold=True)
