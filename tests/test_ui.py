# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dennis Godowsky
import os
import shutil
import threading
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


def fake_drive(monkeypatch, fn):
    """The window looks by itself with look(), and with detect() when asked or about to burn."""
    from phosphor_burn.ui import window as wm
    monkeypatch.setattr(wm, "detect", fn)
    monkeypatch.setattr(wm, "look", fn)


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
    fake_drive(monkeypatch, lambda dev: dl)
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
    state = {"m": Media("/dev/sr0", "ASUS")}
    fake_drive(monkeypatch, lambda dev: state["m"])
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

    def boom(dev):
        raise MediaError("xorriso is not installed")
    fake_drive(monkeypatch, boom)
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
    go = threading.Event()

    def job(j):
        j.commit()
        go.wait(20)

    w._burning = True
    burn = w._long(job, lambda _r: None)
    assert wait(app, lambda: burn.committed)
    ev = QCloseEvent()
    w.closeEvent(ev)
    assert not ev.isAccepted() and not burn.cancel()
    assert wait(app, lambda: not w.btn_cancel.isVisibleTo(w), 5)
    go.set()
    assert wait(app, lambda: not w.busy)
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
    fake_drive(monkeypatch, lambda dev: reads.append(dev) or (blank if len(reads) == 1 else used))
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

        def wait_for_jobs(self, secs):
            return True

        def receive(self, paths):
            got["add"] = paths

        class bus:
            stop = staticmethod(lambda: None)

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
    appmod.run(["--look=crt", "--add", "/tmp/a b", "file:///tmp/c%20d"])
    assert got["look"] == "crt" and got["add"] == ["/tmp/a b", "/tmp/c d"]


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
    assert (tmp_path / "share/applications/io.github.the_cate_tech.PhosphorBurn.desktop").exists()


# --- 0.2.0 ---------------------------------------------------------------------------------------

def quiet(**kw):
    w = MainWindow(**kw)
    w._poll.stop()
    return w


def test_name_version_and_author_are_on_the_window(app):
    from phosphor_burn import __version__
    assert quiet().credit.text() == f"Phosphor Burn {__version__}  ·  By Dennis Godowsky, a.k.a. Cate-Tech"


def test_a_scan_that_fails_does_not_block_the_window(app, tree, monkeypatch, tmp_path):
    """Before 0.2.0 the window said "Measuring…" for ever and Burn never worked again."""
    from phosphor_burn.ui import window as wm
    w = quiet(test_target=str(tmp_path / "out"))
    monkeypatch.setattr(wm, "scan_path", lambda *a: 1 / 0)
    w.add_paths([str(tree)])
    assert wait(app, lambda: not w.project.entries)
    assert w.disc.topLevelItemCount() == 0 and "taken off" in w.status.text()


def test_a_late_scan_of_a_removed_item_is_dropped(app, tree, monkeypatch, tmp_path):
    from phosphor_burn.ui import window as wm
    from phosphor_burn.core import Scan
    go, seen = threading.Event(), []

    def slow(src, name):
        seen.append(1)
        if len(seen) == 1:
            go.wait(20)
            return Scan(files=999, bytes=999)
        return Scan(files=1, bytes=1)

    monkeypatch.setattr(wm, "scan_path", slow)
    w = quiet(test_target=str(tmp_path / "out"))
    w.add_paths([str(tree)])
    assert wait(app, lambda: seen)
    w.clear_all()
    w.add_paths([str(tree)])
    assert wait(app, lambda: len(w.scans) == 1)
    go.set()
    assert wait(app, lambda: not w.running_jobs())
    app.processEvents()
    assert w.scans["src"].files == 1


def test_cancel_stops_before_the_disc_and_cleans_up(app, tree, monkeypatch, tmp_path):
    from phosphor_burn.ui import window as wm
    monkeypatch.setattr(wm, "work_dir", lambda: tmp_path)
    burned = []
    monkeypatch.setattr(wm, "burn_image", lambda *a, **k: burned.append(a))
    started = threading.Event()

    def slow_hash(project, job):
        started.set()
        for _ in range(2000):
            job("hash", 1, 2)
            time.sleep(0.01)

    monkeypatch.setattr(wm, "hash_project", slow_hash)
    w = quiet(test_target=str(tmp_path / "out"))
    w.add_paths([str(tree)])
    assert wait(app, lambda: len(w.scans) == 1)
    w.confirm_burn = lambda text, once=False: True
    w.start_burn()
    assert w.btn_cancel.isVisibleTo(w)
    assert wait(app, started.is_set)
    w.btn_cancel.click()
    assert wait(app, lambda: not w.busy, 10)
    assert not burned and "Cancelled" in w.status.text()
    assert not list(tmp_path.glob("img-*")) and not w.btn_cancel.isVisibleTo(w)


def test_images_left_by_a_crash_are_swept_but_not_ones_in_use(tmp_path, monkeypatch):
    from phosphor_burn.ui import window as wm
    monkeypatch.setattr(wm, "work_dir", lambda: tmp_path)
    left = tmp_path / "img-left"
    left.mkdir()
    (left / "lock").touch()
    old = tmp_path / "img-old"
    old.mkdir()
    os.utime(old, (1, 1))
    recent = tmp_path / "img-recent"
    recent.mkdir()
    with wm.job_folder() as used:
        assert wm.sweep() == 2
        assert used.exists() and recent.exists() and not left.exists() and not old.exists()
    assert not used.exists()


def test_changing_the_drive_forgets_the_old_disc(app, monkeypatch):
    blank = Media("/dev/sr0", "d", "BD-R", "blank", 24438784)
    fake_drive(monkeypatch, lambda dev: blank if dev == "/dev/sr0" else Media(dev))
    w = quiet()
    assert wait(app, lambda: w.media.is_blank)
    w.device.setText("/dev/sr1")
    w._device_changed()
    assert not w.media.is_blank
    assert wait(app, lambda: not w._detecting)
    assert w.media.device == "/dev/sr1" and not w.media.is_blank


def test_what_is_left_out_is_said_before_burning(app, tree, tmp_path):
    (tree / "link").symlink_to("/etc")
    w = quiet(test_target=str(tmp_path / "out"))
    w.add_paths([str(tree)])
    assert wait(app, lambda: len(w.scans) == 1)
    seen = {}
    w.confirm_burn = lambda text, once=False: seen.update(t=text) and False
    w.start_burn()
    assert "LEFT OUT" in seen["t"] and "symlink" in seen["t"]


def test_save_image_then_burn_it(app, tree, tmp_path):
    from phosphor_burn.core import verify_image
    w = quiet(test_target=str(tmp_path / "out"))
    w.add_paths([str(tree)])
    assert wait(app, lambda: len(w.scans) == 1)
    out = tmp_path / "saved.iso"
    w._save_image_to(out)
    assert wait(app, lambda: not w.busy)
    assert verify_image(out).ok and "Saved" in w.status.text()
    w.confirm_burn = lambda text, once=False: True
    w.burn_image_file(out)
    assert wait(app, lambda: not w.busy)
    assert verify_image(tmp_path / "out/test-disc.img").ok, w.status.text()


def test_an_image_needs_a_blank_disc_and_a_yes(app, tmp_path, monkeypatch):
    from phosphor_burn.ui import window as wm
    img = tmp_path / "x.iso"
    img.write_bytes(b"x" * 4096)
    burned = []
    monkeypatch.setattr(wm, "burn_image", lambda *a, **k: burned.append(a) or "")
    disc = [Media("/dev/sr0", "d", "BD-R", "closed", 0)]
    fake_drive(monkeypatch, lambda dev: disc[0])
    w = quiet()
    assert wait(app, lambda: w.media.has_disc)
    w.confirm_burn = lambda *a: pytest.fail("asked although the disc is not blank")
    w.burn_image_file(img)
    assert "not blank" in w.status.text()
    w.media = disc[0] = Media("/dev/sr0", "d", "BD-R", "blank", 24438784)
    asked = []
    w.confirm_burn = lambda text, once=False: asked.append(once) and False
    w.burn_image_file(img)
    assert asked == [True] and not burned
    w.confirm_burn = lambda text, once=False: True
    w.burn_image_file(img)
    assert wait(app, lambda: not w.busy)
    assert len(burned) == 1 and img.exists()  # burned from where it is, never deleted


def test_a_real_burn_goes_on_the_disc_list_and_verify_finds_it(app, tree, monkeypatch, tmp_path):
    from phosphor_burn.core import catalog, verify_image
    from phosphor_burn.ui import window as wm
    fake_drive(monkeypatch, lambda dev: Media(dev, "d", "BD-R", "blank", 24438784))
    kept = tmp_path / "kept.img"
    monkeypatch.setattr(wm, "burn_image", lambda img, *a, **k: shutil.copy(img, kept) and "")
    monkeypatch.setattr(wm, "verify_device", lambda dev, j: verify_image(kept, j))
    w = quiet()
    assert wait(app, lambda: w.media.is_blank)
    w.add_paths([str(tree)])
    assert wait(app, lambda: len(w.scans) == 1)
    w.confirm_burn = lambda text, once=False: True
    w.start_burn()
    assert wait(app, lambda: not w.busy)
    w.verify_disc()
    assert wait(app, lambda: not w.busy)
    (disc, hits), = catalog.search("gguf")
    assert hits == ["src/models/a.gguf"] and disc.burned and disc.last_check.startswith("passed")
    from phosphor_burn.ui.discs import DiscsDialog
    dlg = DiscsDialog()
    dlg.find.setText("a.gguf")
    dlg.fill()
    assert dlg.tree.topLevelItemCount() == 1 and dlg.tree.topLevelItem(0).childCount() == 1


def test_a_proposal_only_adds_files_after_yes(app, tree, tmp_path):
    w = quiet(test_target=str(tmp_path / "out"))
    for yes, entries in ((False, 0), (True, 1)):
        got = []
        t = threading.Thread(target=lambda: got.append(w._ask_from_bus([str(tree)], "<b>because</b>")))
        t.start()
        assert wait(app, lambda: w._proposal_box is not None)
        box = w._proposal_box
        assert not w.project.entries and "<b>because</b>" in box.text()
        next(b for b in box.buttons() if b.text() == ("Add to the disc" if yes else "Dismiss")).click()
        assert wait(app, lambda: got)
        t.join()
        assert len(w.project.entries) == entries and not w.busy
        assert got[0].startswith("added" if yes else "dismissed")


def test_the_bus_is_off_until_switched_on(app, tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(tmp_path))
    w = quiet()
    assert not w.bus.running and not list(tmp_path.glob("*.sock"))
    w.set_bus(True)
    assert w.bus.running and (tmp_path / "phosphor-burn.sock").exists()
    w.set_bus(False)
    assert not list(tmp_path.glob("*.sock"))


def test_an_image_from_another_app_is_asked_about(app, tmp_path):
    img = tmp_path / "x.iso"
    img.write_bytes(b"x")
    w = quiet(test_target=str(tmp_path / "out"))
    box, as_image = w.build_image_question(str(img))
    assert [b.text().replace("&", "") for b in box.buttons()].count("Burn it as the disc") == 1
    assert as_image.text() == "Burn it as the disc"
    w.receive([str(img), str(tmp_path)])  # several things: they are files to put on a disc
    assert len(w.project.entries) == 2


def test_looking_unasked_never_closes_the_tray(app, monkeypatch):
    """xorriso shuts an open tray to read it. 0.1.x did that seconds after every burn."""
    from phosphor_burn.core import host, media
    from phosphor_burn.ui import window as wm
    monkeypatch.setattr(host, "tray", lambda dev: "open")
    touched = []
    monkeypatch.setattr(media, "detect", lambda dev: touched.append(dev) or Media(dev))
    monkeypatch.setattr(wm, "detect", lambda dev: touched.append(dev) or Media(dev))
    w = quiet()
    assert wait(app, lambda: not w._detecting)
    for _ in range(3):
        w.show()
        w._poll_disc()
        assert wait(app, lambda: not w._detecting)
    assert not touched and "tray open" in w.disc_label.text()
    w.detect_disc()  # asked for: now it may
    assert wait(app, lambda: not w._detecting)
    assert touched == ["/dev/sr0"]
