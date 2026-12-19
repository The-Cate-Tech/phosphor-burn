# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dennis Godowsky
import os
import time

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

import pytest

pytest.importorskip("PySide6")
from PySide6.QtWidgets import QApplication

from phosphor_burn.core import Media
from phosphor_burn.ui.meter import CapacityMeter, level
from phosphor_burn.ui.window import MainWindow


@pytest.fixture(scope="module")
def app():
    return QApplication.instance() or QApplication([])


def wait(app, cond, secs=60):
    end = time.time() + secs
    while time.time() < end:
        app.processEvents()
        if cond():
            return True
        time.sleep(0.02)
    return False


def test_meter_levels():
    assert level(0.5) == "green" and level(0.8) == "amber" and level(0.95) == "red" and level(1.01) == "over"


def test_meter_text(app):
    m = CapacityMeter()
    m.set_values(10 * 1024 ** 3, 40 * 1024 ** 3)
    assert "25.0%" in m.text() and "free" in m.text()
    m.set_values(41 * 1024 ** 3, 40 * 1024 ** 3)
    assert "OVER" in m.text()


def test_real_burn_explains_what_is_missing(app, tree):
    w = MainWindow()
    w._poll.stop()
    assert wait(app, lambda: not w._detecting)
    assert "drag files" in w.hint_text.text().lower() and not w.btn_burn.isEnabled()
    w.add_paths([str(tree)])
    assert wait(app, lambda: len(w.scans) == 1)
    w._detect_error = ""
    w.media = Media("/dev/sr0")
    w.refresh()
    # Burn stays clickable and says why it can't go yet, with a button that fixes it
    assert w.btn_burn.isEnabled() and "blank disc" in w.hint_text.text()
    assert w.btn_fix.text() == "Check disc now"
    w.media = Media("/dev/sr0", "d", "BD-R sequential recording", "closed", 100)
    w.refresh()
    assert "already has data" in w.hint_text.text() and w.btn_fix.text() == "Eject disc"
    assert w.meter.capacity != 100 * 2048  # a used disc's leftover space is not the meter's size
    box, fix = w.explain_block(w.blocker())
    assert "already has data" in box.text() and fix.text() == "Eject disc"
    called = []
    w.confirm_burn = lambda text, once=False: called.append(text)
    w.explain_block = lambda b: (type("B", (), {"exec": lambda s: 0,
                                                 "clickedButton": lambda s: None})(), None)
    w.start_burn()
    assert not called  # a disc with data never reaches the confirm dialog
    w.media = Media("/dev/sr0", "d", "BD-R sequential recording", "blank", 24438784)
    w.refresh()
    assert w.hint_text.text().startswith("Ready") and not w.btn_fix.isVisible()
    w.confirm_burn = lambda text, once=False: False
    w.start_burn()
    assert "Nothing was written" in w.status.text()


def test_too_big_says_how_much(app, tree):
    w = MainWindow()
    w._poll.stop()
    assert wait(app, lambda: not w._detecting)
    w._detect_error = ""
    w.media = Media("/dev/sr0", "d", "BD-R sequential recording", "blank", 100)
    w.add_paths([str(tree)])
    assert wait(app, lambda: len(w.scans) == 1)
    w.refresh()
    assert "too much" in w.hint_text.text()


def test_test_mode_burn_end_to_end(app, tree, tmp_path):
    w = MainWindow(test_target=str(tmp_path / "out"))
    w.add_paths([str(tree / "models"), str(tree / "notes.txt")])
    assert wait(app, lambda: len(w.scans) == 2)
    assert w.btn_burn.isEnabled()
    w.confirm_burn = lambda text, once=False: True
    w.start_burn()
    assert wait(app, lambda: not w.busy and "Test finished" in w.status.text(), 120), w.status.text()
    assert "all 3 files match" in w.status.text()
    assert (tmp_path / "out" / "test-disc.img").exists()


def test_remove_and_clear(app, tree):
    w = MainWindow(test_target="/tmp/x")
    w.add_paths([str(tree / "notes.txt")])
    assert wait(app, lambda: len(w.scans) == 1)
    w.disc.topLevelItem(0).setSelected(True)
    w.remove_selected()
    assert not w.project.entries and not w.scans and w.meter.used == 0


def test_screenshot(app, tree, tmp_path):
    for look in ("modern", "crt"):
        w = MainWindow(look=look, test_target=str(tmp_path / "o"))
        w.show()
        w.add_paths([str(tree)])
        wait(app, lambda: len(w.scans) == 1)
        w.grab().save(f"/tmp/pb-{look}.png")


def test_navigation_and_history(app, tree, tmp_path):
    w = MainWindow(test_target=str(tmp_path / "o"))
    assert w.navigate(str(tree))
    assert w.path_edit.text() == str(tree.resolve())
    assert w.navigate(str(tree / "models"))
    w.go_up()
    assert w.path_edit.text() == str(tree.resolve())
    w.go_back()
    assert w.path_edit.text() == str((tree / "models").resolve())
    assert not w.navigate(str(tree / "notes.txt"))
    assert "not a folder" in w.status.text()


def test_places_mount_on_click(app, tree, tmp_path, monkeypatch):
    from phosphor_burn.core import Place
    from phosphor_burn.ui import window as wm

    drive = tmp_path / "llms"
    drive.mkdir()
    state = {"mounted": False}

    def fake_places():
        return [Place("Home", "folder", str(tmp_path)),
                Place("LLMs", "drive", str(drive) if state["mounted"] else None, "/dev/sda1", 4 * 10 ** 12, "ext4")]

    def fake_mount(dev, known):
        assert dev == "/dev/sda1"
        state["mounted"] = True
        return str(drive)

    monkeypatch.setattr(wm, "list_places", fake_places)
    monkeypatch.setattr(wm, "mount_device", fake_mount)
    w = MainWindow(test_target=str(tmp_path / "o"))
    assert wait(app, lambda: w.places_list.count() == 2)
    assert "click to mount" in w.places_list.item(1).text()
    w._place_clicked(w.places_list.item(1))
    assert wait(app, lambda: w.path_edit.text() == str(drive.resolve()))
    assert wait(app, lambda: "click to mount" not in w.places_list.item(1).text())


def test_a_real_disc_always_sets_the_size(app, tree, monkeypatch):
    from phosphor_burn.ui import window as wm
    dl = Media("/dev/sr0", "ASUS", "BD-R sequential recording", "blank", 24438784)
    monkeypatch.setattr(wm, "detect", lambda dev: dl)
    w = MainWindow()
    w._poll.stop()
    assert wait(app, lambda: w.media.has_disc)
    assert w.size_combo.currentText() == wm.FROM_DRIVE and not w.size_combo.isEnabled()
    assert round(w.capacity()[0] / 1024 ** 3, 1) == 46.6
    # no disc: the dropdown is free again for planning
    w.media = Media("/dev/sr0")
    w.refresh()
    assert w.size_combo.isEnabled()
    w.size_combo.setCurrentText("BD-R 25 GB")
    assert w.capacity()[1] == "a BD-R 25 GB disc"


def test_watcher_picks_up_a_disc(app, tree, monkeypatch):
    from phosphor_burn.ui import window as wm
    state = {"m": Media("/dev/sr0", "ASUS")}
    monkeypatch.setattr(wm, "detect", lambda dev: state["m"])
    w = MainWindow()
    w._poll.stop()
    w.show()
    w.add_paths([str(tree)])
    assert wait(app, lambda: len(w.scans) == 1 and not w._detecting)
    assert "blank disc" in w.hint_text.text()
    state["m"] = Media("/dev/sr0", "ASUS", "BD-R sequential recording", "blank", 24438784)
    w._poll_disc()
    assert wait(app, lambda: w.hint_text.text().startswith("Ready"))


def test_eject_button_opens_tray(app, tree, monkeypatch):
    from phosphor_burn.ui import window as wm
    seen = []
    monkeypatch.setattr(wm, "eject_disc", lambda dev: seen.append(dev))
    w = MainWindow()
    w._poll.stop()
    w.add_paths([str(tree)])
    assert wait(app, lambda: len(w.scans) == 1 and not w._detecting)
    w._detect_error = ""
    w.media = Media("/dev/sr0", "d", "BD-R sequential recording", "closed", 100)
    w.refresh()
    w.btn_fix.click()
    assert wait(app, lambda: not w.busy and "Tray open" in w.status.text())
    assert seen == ["/dev/sr0"] and not w.media.has_disc


def test_no_disc_is_not_an_error_on_startup(app, tmp_path, monkeypatch):
    from phosphor_burn.core import MediaError
    from phosphor_burn.ui import window as wm

    def boom(dev):
        raise MediaError("xorriso is not installed")
    monkeypatch.setattr(wm, "detect", boom)
    w = MainWindow()
    w._poll.stop()
    assert wait(app, lambda: "can't read the drive" in w.disc_label.text())
    assert not w.status.text().startswith("Problem")
    # it is explained in the hint, with a button to try again, not as an error dialog
    assert w._detect_error == "xorriso is not installed"


def test_context_menu_adds_to_disc(app, tree, tmp_path, monkeypatch):
    w = MainWindow(test_target=str(tmp_path / "o"))
    w.show()
    w.navigate(str(tree))
    notes = str(tree.resolve() / "notes.txt")
    assert wait(app, lambda: w.model.index(notes).isValid(), 10)
    idx = w.model.index(notes)
    w.files.setCurrentIndex(idx)
    menu = w.build_files_menu(w.files.visualRect(idx).center())
    acts = {a.text(): a for a in menu.actions()}
    assert "Add to disc" in acts and acts["Add to disc"].isEnabled()
    acts["Add to disc"].trigger()
    assert [e.name for e in w.project.entries] == ["notes.txt"]


def test_drop_outline_and_drag_badge(app):
    from PySide6.QtCore import QMimeData, QPoint, QUrl, Qt
    from PySide6.QtGui import QDragEnterEvent
    w = MainWindow(test_target="/tmp/x")
    w.show()
    mime = QMimeData()
    mime.setUrls([QUrl.fromLocalFile("/tmp")])
    ev = QDragEnterEvent(QPoint(5, 5), Qt.DropAction.CopyAction, mime, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
    w.disc.dragEnterEvent(ev)
    assert w.disc.dropping and ev.isAccepted()
    from PySide6.QtGui import QDragLeaveEvent
    w.disc.dragLeaveEvent(QDragLeaveEvent())
    assert not w.disc.dropping
    pm = w.files.drag_badge(3, "x")
    assert pm.width() > 40
    bad = QMimeData()
    bad.setText("not a file")
    ev2 = QDragEnterEvent(QPoint(5, 5), Qt.DropAction.CopyAction, bad, Qt.MouseButton.LeftButton, Qt.KeyboardModifier.NoModifier)
    w.disc.dragEnterEvent(ev2)
    assert not w.disc.dropping


def test_disc_menu_removes(app, tree, tmp_path):
    from PySide6.QtCore import QPoint
    w = MainWindow(test_target=str(tmp_path / "o"))
    w.add_paths([str(tree / "notes.txt")])
    assert wait(app, lambda: len(w.scans) == 1)
    w.disc.topLevelItem(0).setSelected(True)
    acts = {a.text(): a for a in w.build_disc_menu(QPoint(1, 1)).actions()}
    assert acts["Remove from disc"].isEnabled()
    acts["Remove from disc"].trigger()
    assert not w.project.entries


def test_write_once_is_acknowledged_in_the_confirm_dialog(app, tree):
    w = MainWindow()
    w._poll.stop()
    w.add_paths([str(tree)])
    assert wait(app, lambda: len(w.scans) == 1 and not w._detecting)
    w._detect_error = ""
    w.media = Media("/dev/sr0", "d", "BD-R sequential recording", "blank", 24438784)
    w.refresh()
    assert w.btn_burn.isEnabled() and w.hint_text.text().startswith("Ready")
    seen = {}
    w.confirm_burn = lambda text, once=False: seen.update(t=text, once=once) and False
    w.start_burn()
    assert seen["once"] is True
    assert "WRITE-ONCE" in seen["t"] and "4x" in seen["t"] and "cannot be undone" in seen["t"].lower()
    box, burn = w.build_confirm(seen["t"], True)
    assert not burn.isEnabled()
    box.checkBox().setChecked(True)
    assert burn.isEnabled()
    box, burn = w.build_confirm("x", False)
    assert burn.isEnabled() and box.checkBox() is None


def test_speed_defaults_to_4x(app):
    w = MainWindow()
    assert w.speed_combo.currentData() == "4b"


def test_a_short_job_cannot_unlock_the_window_during_a_long_one(app, tree):
    import threading
    w = MainWindow()
    w._poll.stop()
    assert wait(app, lambda: not w._detecting)
    gate = threading.Event()
    w._run(lambda _p: gate.wait(30), lambda _r: None, hold=True)   # stands in for a burn
    assert w.busy
    w._run(lambda _p: None, lambda _r: None, hold=True)            # e.g. mounting a drive
    assert wait(app, lambda: w._busy_jobs == 1)
    assert w.busy and not w.btn_clear.isEnabled() and not w.disc.acceptDrops()
    w.add_paths([str(tree)])
    assert not w.project.entries and "Wait until" in w.status.text()
    w._failed("a scan went wrong")                                  # a failure must not unlock it
    assert w.busy
    gate.set()
    assert wait(app, lambda: not w.busy)
    assert w.btn_clear.isEnabled() and w.disc.acceptDrops()


def test_closing_is_refused_during_a_burn(app, monkeypatch):
    from PySide6.QtGui import QCloseEvent
    from phosphor_burn.ui import window as wm
    monkeypatch.setattr(wm.QMessageBox, "warning", lambda *a, **k: None)
    w = MainWindow()
    w._poll.stop()
    w._burning = True
    ev = QCloseEvent()
    w.closeEvent(ev)
    assert not ev.isAccepted()
    w._burning = False
    ev = QCloseEvent()
    w.closeEvent(ev)
    assert ev.isAccepted()


def test_the_disc_is_read_again_just_before_burning(app, tree, monkeypatch):
    """A disc swapped after it was checked must not be written to."""
    from phosphor_burn.ui import window as wm
    blank = Media("/dev/sr0", "d", "BD-R sequential recording", "blank", 24438784)
    used = Media("/dev/sr0", "d", "BD-R sequential recording", "appendable", 1000)
    reads = []
    monkeypatch.setattr(wm, "detect", lambda dev: reads.append(dev) or (blank if len(reads) == 1 else used))
    burned = []
    monkeypatch.setattr(wm, "burn_image", lambda *a, **k: burned.append(a))
    monkeypatch.setattr(wm, "work_dir", lambda: tree.parent)
    w = MainWindow()
    w._poll.stop()
    assert wait(app, lambda: w.media.is_blank)
    w.add_paths([str(tree)])
    assert wait(app, lambda: len(w.scans) == 1)
    w.confirm_burn = lambda text, once=False: True
    w.start_burn()
    assert wait(app, lambda: not w.busy, 120)
    assert not burned and "not blank" in w.status.text() and len(reads) >= 2


def test_confirm_lists_likely_secrets(app, tmp_path):
    d = tmp_path / "proj"
    d.mkdir()
    (d / ".env").write_text("TOKEN=x")
    (d / "notes.txt").write_text("x")
    w = MainWindow(test_target=str(tmp_path / "out"))
    w._poll.stop()
    w.add_paths([str(d)])
    assert wait(app, lambda: len(w.scans) == 1)
    seen = {}
    w.confirm_burn = lambda text, once=False: seen.update(t=text) and False
    w.start_burn()
    assert "LOOK LIKE SECRETS" in seen["t"] and "proj/.env" in seen["t"]


def test_test_mode_folder_argument_is_optional(monkeypatch):
    from phosphor_burn.ui import app as appmod
    got = {}

    class FakeWin:
        def __init__(self, look, test_target):
            got.update(look=look, test=test_target)

        def show(self):
            pass

        def running_jobs(self):
            return 0

    class FakeApp:
        def __init__(self, *a):
            pass

        def __getattr__(self, n):
            return lambda *a, **k: 0

    import PySide6.QtWidgets as qw
    monkeypatch.setattr(qw, "QApplication", FakeApp)
    monkeypatch.setattr("phosphor_burn.ui.window.MainWindow", FakeWin)
    appmod.run(["--test-mode", "--look", "crt"])
    assert got["look"] == "crt" and got["test"] and got["test"] != "--look"
    appmod.run(["--test-mode", "/tmp/x"])
    assert got["test"] == "/tmp/x"


def test_app_grid_button_only_for_an_unlisted_appimage(app, tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "share"))
    monkeypatch.delenv("APPIMAGE", raising=False)
    w = MainWindow()
    w._poll.stop()
    assert not w.btn_grid.isVisibleTo(w)
    img = tmp_path / "pb.AppImage"
    img.write_bytes(b"x")
    monkeypatch.setenv("APPIMAGE", str(img))
    w = MainWindow()
    w._poll.stop()
    assert w.btn_grid.isVisibleTo(w)
    w.btn_grid.click()
    assert not w.btn_grid.isVisibleTo(w) and "app grid" in w.status.text()
    assert (tmp_path / "share/applications/phosphor-burn.desktop").exists()
