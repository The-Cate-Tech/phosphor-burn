# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dennis Godowsky
"""What 0.2.0 fixed or added in the core. Each test names the failure it stands for."""

import json
import os
import signal
import socket
import subprocess
import sys
import textwrap
import time
from pathlib import Path

import pytest

from phosphor_burn.core import (BurnError, DiscProject, ImageError, Media, MediaError, build_image, burn_image,
                                bus, catalog, drives, eject_disc, estimate_image_bytes, host, scan_path,
                                verify_image, verify_tree)
from phosphor_burn.core import verify as vf
from phosphor_burn.core.project import _bad_name

ROOT = Path(__file__).resolve().parent.parent


def test_names_that_used_to_crash_are_left_out_with_a_reason(tmp_path):
    d = tmp_path / "d"
    d.mkdir()
    (d / "good.txt").write_text("x")
    with open(os.fsencode(d) + b"/caf\xe9.txt", "w"):  # Latin-1 bytes from an old drive
        pass
    (d / "bell\x07").write_text("x")
    (d / ("a" * 254)).write_text("x")
    (d / ("é" * 40 + "日" * 40)).write_text("x")
    sc = scan_path(d)
    assert sc.files == 2 and len(sc.skipped) == 3
    "\n".join(sc.skipped).encode("utf-8")  # can be shown and saved
    p = DiscProject("T")
    p.add(d)
    assert verify_image(build_image(p, tmp_path / "i.iso").path).ok


@pytest.mark.parametrize("name,ok", [("a" * 253, True), ("a" * 254, False), ("é" * 127, True), ("日" * 85, True),
                                     ("日" + "a" * 125, True), ("日" + "a" * 126, False), ("😀" * 63, True),
                                     ("bad\rname", False), ("x\x7f", False), ("line\u2028sep", True)])
def test_the_name_rule_matches_what_the_image_builder_accepts(tmp_path, name, ok):
    assert (_bad_name(name) is None) == ok
    if ok:
        (tmp_path / "d").mkdir()
        (tmp_path / "d" / name).write_text("x")
        p = DiscProject("T")
        p.add(tmp_path / "d")
        res = verify_image(build_image(p, tmp_path / "i.iso").path)
        assert res.ok and res.checked == 1


@pytest.mark.skipif(os.geteuid() == 0, reason="root can read everything")
def test_an_unreadable_file_is_found_at_once(tmp_path):
    f = tmp_path / "f"
    f.write_text("x")
    f.chmod(0)
    assert "no permission" in scan_path(tmp_path).skipped[0]


def test_a_very_deep_tree_is_scanned(tmp_path):
    cur = os.open(tmp_path, os.O_RDONLY)
    for _ in range(1200):  # deeper than Python's recursion limit
        os.mkdir("d", dir_fd=cur)
        nxt = os.open("d", os.O_RDONLY, dir_fd=cur)
        os.close(cur)
        cur = nxt
    os.close(cur)
    assert scan_path(tmp_path).dirs == 1201


def test_estimate_covers_long_names_and_tiny_files(tmp_path):
    d = tmp_path / "d"
    d.mkdir()
    for i in range(3000):
        (d / (f"{i:05d}" + "n" * 230)).write_text("x")
    p = DiscProject("T")
    p.add(d)
    assert build_image(p, tmp_path / "i.iso").bytes <= estimate_image_bytes(p.scan())


def test_a_failed_build_never_touches_a_file_already_there(tmp_path, tree):
    out = tmp_path / "precious.iso"
    out.write_text("precious")
    p = DiscProject("T")
    p.add(tree)
    with pytest.raises(ImageError):
        build_image(p, out, hashes={})
    assert out.read_text() == "precious" and not list(tmp_path.glob("*.part"))


def test_odd_but_legal_names_survive_the_checksum_list():
    rel = "a\u2028b\x85c.txt"
    assert vf.parse_manifest(f"{'0' * 64}  ./{rel}\n".encode()) == {rel: "0" * 64}


def test_mount_points_in_any_language_are_found(monkeypatch):
    out = "/run/media/me/F\\xc3\\xaate\\x202024 udf\n"
    monkeypatch.setattr(vf, "_run", lambda *a: subprocess.CompletedProcess([], 0, out, ""))
    assert vf.find_mount("/dev/sr0") == (Path("/run/media/me/Fête 2024"), "udf")


def test_verify_reads_the_drive_itself_when_mounting_is_refused(tmp_path, tree, monkeypatch):
    p = DiscProject("T")
    p.add(tree)
    img = build_image(p, tmp_path / "i.iso").path

    def refused(dev):
        raise vf.VerifyError("Not authorized")
    monkeypatch.setattr(vf, "mount_for_verify", refused)
    assert vf.verify_device(str(img)).ok
    with pytest.raises(vf.VerifyError, match="Not authorized"):
        vf.verify_device(str(tmp_path / "nothing"))


def test_a_pressed_disc_is_not_called_write_once():
    m = Media("/dev/sr0", "d", "BD-ROM", "closed", 0)
    assert not m.write_once and "only be read" in m.describe()


def test_only_empty_folders_is_not_called_a_match(tmp_path):
    (tmp_path / "SHA256SUMS").write_text("")
    assert "no files" in verify_tree(tmp_path).summary()


def test_an_eject_that_hangs_is_explained():
    def hangs(argv, **kw):
        raise subprocess.TimeoutExpired(argv, 30)
    with pytest.raises(MediaError, match="30 seconds"):
        eject_disc("/dev/sr0", hangs)


def test_eject_without_the_eject_program(monkeypatch):
    opened = []
    monkeypatch.setattr(host, "open_tray", opened.append)
    monkeypatch.setattr(host, "udisks_unmount", lambda d: None)

    def missing(argv, **kw):
        raise FileNotFoundError(argv[0])
    eject_disc("/dev/sr0", missing)
    assert opened == ["/dev/sr0"]


def test_drives_are_listed_without_touching_them(tmp_path):
    for n in ("sr0", "sr10", "sr2", "sda"):
        (tmp_path / "dev").mkdir(exist_ok=True)
        (tmp_path / "dev" / n).touch()
    sysd = tmp_path / "sys/sr0/device"
    sysd.mkdir(parents=True)
    (sysd / "vendor").write_text("ASUS    \n")
    (sysd / "model").write_text("BW-16D1X-U      \n")
    got = drives(tmp_path / "dev", tmp_path / "sys")
    assert [Path(d).name for d, _ in got] == ["sr0", "sr2", "sr10"] and got[0][1] == "ASUS BW-16D1X-U"


def test_drives_from_udisks_look_like_drives_from_lsblk():
    from phosphor_burn.core.places import parse_lsblk

    def obj(dev, label, fstype, mounts):
        return {"org.freedesktop.UDisks2.Block": {"PreferredDevice": ("ay", dev.encode() + b"\0"),
                "IdLabel": ("s", label), "IdType": ("s", fstype), "Size": ("t", 1000)},
                "org.freedesktop.UDisks2.Filesystem": {"MountPoints": ("aay", [m.encode() + b"\0" for m in mounts])}}
    got = host.parse_objects({"/a": obj("/dev/sda1", "Fotos", "ext4", ["/run/media/me/Fotos"]),
                              "/b": obj("/dev/sdb1", "", "ntfs", []), "/c": obj("/dev/sr0", "DISC", "udf", []),
                              "/d": {"org.freedesktop.UDisks2.Drive": {}}})
    places = parse_lsblk(json.dumps({"blockdevices": got}))
    assert [(p.name, p.path, p.device) for p in places] == [("Fotos", "/run/media/me/Fotos", "/dev/sda1"),
                                                            ("sdb1", None, "/dev/sdb1")]


# --- the burn must survive anything that happens to this program ---------------------------------

FAKE = """#!/bin/sh
echo $$ > "{d}/pid"
i=0
while [ $i -lt {n} ]; do printf '%s: UPDATE:   %s of   {n} MB written   padpadpadpadpadpadpadpadpadpad\\r' x $i; i=$((i+1)); {nap} done
echo "{end}"
echo done > "{d}/finished"
exit {rc}
"""


def fake_xorriso(tmp_path, monkeypatch, n=5, nap="", end="Writing to 'x' completed successfully.", rc=0):
    b = tmp_path / "bin"
    b.mkdir()
    (b / "xorriso").write_text(FAKE.format(d=tmp_path, n=n, nap=nap, end=end, rc=rc))
    (b / "xorriso").chmod(0o755)
    monkeypatch.setenv("PATH", f"{b}:{os.environ['PATH']}")
    img = tmp_path / "i.iso"
    img.write_bytes(b"x")
    return img


def test_broken_progress_display_does_not_stall_the_burn(tmp_path, monkeypatch):
    """The pipe used to fill up after 64 KiB, and the burner then waited for ever."""
    img = fake_xorriso(tmp_path, monkeypatch, n=3000)

    def broken(stage, done, total):
        if done < 3000 and stage == "burn" and total > 1:
            raise OSError("the terminal is gone")
    burn_image(img, f"stdio:{tmp_path}/o", confirmed=True, progress=broken)
    assert (tmp_path / "finished").exists()


@pytest.mark.parametrize("sig", [signal.SIGKILL, signal.SIGINT, signal.SIGHUP])
def test_a_burn_outlives_this_program(tmp_path, monkeypatch, sig):
    img = fake_xorriso(tmp_path, monkeypatch, n=20, nap="sleep 0.1;")
    code = textwrap.dedent(f"""
        import sys; sys.path.insert(0, {str(ROOT)!r})
        from phosphor_burn.core import burn_image
        burn_image({str(img)!r}, "stdio:{tmp_path}/o", confirmed=True)""")
    p = subprocess.Popen([sys.executable, "-c", code], stderr=subprocess.DEVNULL, start_new_session=True)
    end = time.time() + 20
    while not (tmp_path / "pid").exists() and time.time() < end:
        time.sleep(0.05)
    os.killpg(p.pid, sig)  # what Ctrl+C or closing a terminal does: the whole group
    p.wait(20)
    while not (tmp_path / "finished").exists() and time.time() < end:
        time.sleep(0.05)
    assert (tmp_path / "finished").exists()


def test_a_problem_after_writing_is_not_called_a_failed_burn(tmp_path, monkeypatch):
    img = fake_xorriso(tmp_path, monkeypatch, rc=5, end="Writing to 'x' completed successfully.\n"
                       "xorriso : FAILURE : Cannot eject")
    assert "was written" in burn_image(img, f"stdio:{tmp_path}/o", confirmed=True)


def test_an_early_failure_is_seen_however_long_the_output(tmp_path, monkeypatch):
    lots = "\n".join(["xorriso : FAILURE : write error"] + ["note"] * 40)
    img = fake_xorriso(tmp_path, monkeypatch, end=lots)
    with pytest.raises(BurnError):
        burn_image(img, f"stdio:{tmp_path}/o", confirmed=True)


def test_keep_awake_never_stops_a_burn(monkeypatch):
    monkeypatch.setenv("DBUS_SYSTEM_BUS_ADDRESS", "unix:path=/nonexistent")
    with host.keep_awake("test") as awake:
        assert awake is False


# --- the disc list --------------------------------------------------------------------------------

def test_disc_list_survives_damage_and_stays_private(monkeypatch):
    catalog.record_burn("a" * 64, "ONE", "BD-R", "4b", 10, ["x/Cat Photo.jpg"])
    catalog.record_check("b" * 64, False, ["x: bad"], "TWO", ["dog.jpg"])
    (catalog.folder() / f"{'c' * 64}.json").write_text("{broken")
    (catalog.folder() / f"{'d' * 64}.json").write_text(json.dumps({"id": "d" * 64, "files": 7}))
    assert {d.label for d in catalog.all_discs()} == {"ONE", "TWO"}
    (one, hits), = catalog.search("photo CAT")
    assert one.label == "ONE" and hits == ["x/Cat Photo.jpg"]
    assert (catalog.folder() / f"{'a' * 64}.json").stat().st_mode & 0o077 == 0
    catalog.forget("a" * 64)
    catalog.forget("../../etc/passwd")
    assert len(catalog.all_discs()) == 1
    with pytest.raises(ValueError):
        catalog.save(catalog.Disc("../x"))


# --- the bus --------------------------------------------------------------------------------------

BLANK = Media("/dev/sr0", "d", "BD-R", "blank", 24438784)


@pytest.fixture
def link(tmp_path, monkeypatch):
    home = tmp_path / "home"
    (home / "Pictures").mkdir(parents=True)
    (home / "Pictures/a.jpg").write_bytes(b"x" * 5000)
    monkeypatch.setenv("HOME", str(home))
    run = tmp_path / "run"
    run.mkdir()
    monkeypatch.setenv("XDG_RUNTIME_DIR", str(run))
    monkeypatch.delenv("FLATPAK_ID", raising=False)
    asked = []
    b = bus.Bus(lambda: BLANK, lambda p, r: asked.append((p, r)) or "dismissed")
    yield b, home, asked
    b.stop()


def test_bus_over_the_real_socket(link):
    b, home, asked = link
    assert b.start() == "" and bus.socket_path().stat().st_mode & 0o777 == 0o600
    with socket.socket(socket.AF_UNIX) as s:
        s.connect(str(bus.socket_path()))
        f = s.makefile("rw")
        for req, key in (('{"id":1,"tool":"drive_info"}', "result"), ("nonsense", "error"), ("[1]", "error"),
                         ('{"id":2,"tool":"burn"}', "error"),
                         (json.dumps({"id": 3, "tool": "check_fit", "args": {"paths": [str(home / "Pictures")]}}), "result")):
            f.write(req + "\n")
            f.flush()
            assert key in json.loads(f.readline()), req
    other = bus.Bus(lambda: BLANK, lambda p, r: "")
    assert "another" in other.start()
    b.stop()
    assert not bus.socket_path().exists()


def test_the_fence(link, tmp_path):
    b, home, asked = link
    (home / ".ssh").mkdir()
    (home / ".ssh/config").touch()
    (home / "id_ed25519").touch()
    (home / "sneaky").symlink_to("/etc")
    for bad in ("/etc/passwd", str(home), str(home / "sneaky"), str(home / ".ssh"), str(home / ".ssh/config"),
                str(home / "id_ed25519"), "Pictures", str(home / "nope"), str(home / "Pictures/../.ssh"), 5):
        assert not b.handle({"tool": "propose_disc", "args": {"paths": [bad]}})["ok"], bad
    assert not asked
    r = b.handle({"tool": "propose_disc", "args": {"paths": [str(home / "Pictures")], "reason": "r\n" * 999}})
    assert r["result"] == {"answer": "dismissed", "burned": False}
    assert asked[0][0] == [str(home / "Pictures")] and len(asked[0][1]) <= 300


def test_no_tool_can_burn():
    assert {t["function"]["name"] for t in bus.TOOLS} == {"drive_info", "check_fit", "find_on_discs", "propose_disc"}
    src = (ROOT / "phosphor_burn/core/bus.py").read_text()
    assert "burn_image" not in src and "confirmed" not in src


def test_only_the_bus_uses_sockets():
    """No network code anywhere: the bus is a socket file, and it is the only module with sockets."""
    for f in (ROOT / "phosphor_burn").rglob("*.py"):
        text = f.read_text()
        for word in ("import urllib", "import http", "requests", "QtNetwork", "AF_INET", "import ssl"):
            assert word not in text or (word == "requests" and "import requests" not in text), (f, word)
        assert ("import socket" in text) == (f.name == "bus.py"), f


# --- starting it ----------------------------------------------------------------------------------

def test_what_opens_the_window(tmp_path, monkeypatch):
    from phosphor_burn.__main__ import opens_window
    monkeypatch.chdir(tmp_path)
    (tmp_path / "verify").touch()
    (tmp_path / "holiday").mkdir()
    for argv in ([], ["--look=crt"], ["--test-mode"], ["/a"], ["file:///a"], ["holiday"], ["--add", "x"]):
        assert opens_window(argv), argv
    for argv in (["verify", "x"], ["info"], ["--version"], ["typo"]):
        assert not opens_window(argv), argv


def test_update_check_reads_dnf(monkeypatch):
    from phosphor_burn import howinstalled as h
    monkeypatch.setattr(h.shutil, "which", lambda p: "/usr/bin/dnf")
    monkeypatch.setattr(h, "_ask_packagekit", lambda *a, **k: (False, None))
    calls = []

    def dnf(answers):
        it = iter(answers)
        monkeypatch.setattr(h, "_dnf", lambda a, t: calls.append(a) or next(it))
    dnf([(100, "\nphosphor-burn.x86_64   0.3.0-1.el10   phosphor\n", "")])
    assert h.newer_rpm() == "0.3.0" and "--enablerepo=phosphor" in calls[0]
    dnf([(0, "", "")])
    assert h.newer_rpm() is None
    dnf([(1, "", "Error: Unknown repo"), (1, "", "Error: no network")])
    with pytest.raises(h.UpdateError, match="no network"):
        h.newer_rpm()
    monkeypatch.setenv("PHOSPHOR_PACKAGE", "rpm")
    monkeypatch.delenv("APPIMAGE", raising=False)
    assert h.kind() == "rpm"

def test_update_check_asks_packagekit_first(monkeypatch):
    """The suite's rule (SOFTWARE-MANAGERS.md in phosphor-packages): PackageKit, then dnf."""
    h = __import__("phosphor_burn.howinstalled", fromlist=["x"])
    pkg = h.PACKAGE
    assert h.read_packagekit(5, "Status: \tFinished\nResults:\nThere are no updates available at this time.\n") == (True, None)
    assert h.read_packagekit(0, f"Results:\nAvailable    {pkg}-1:0.9.1-1.el10.x86_64 (phosphor)\n") == (True, "0.9.1")
    # other packages' updates, and one that only starts with our name, aren't ours
    assert h.read_packagekit(0, f"Status: \tFinished\nResults:\nSecurity bash-5.2-1.el10.x86_64 (baseos)\nAvailable {pkg}-extras-1.0-1.noarch (x)\n") == (True, None)
    assert h.read_packagekit(7, "") == (False, None)      # PackageKit not running: dnf gets the question
    # PackageKit's exit code can't be believed by itself (seen on Rocky 10.3 and Fedora 45)
    gone = "Failed to contact PackageKit: Error calling StartServiceByName for org.freedesktop.PackageKit\n"
    assert h.read_packagekit(0, gone) == (False, None)
    assert h.read_packagekit(5, "Status: \tFinished\n", "Error: Failed to download metadata") == (False, None)
    monkeypatch.setattr(h, "_ask_packagekit", lambda *a, **k: (True, "0.9.1"))
    assert h.newer_rpm() == "0.9.1"


def test_a_repository_dnf_skipped_is_never_the_newest(monkeypatch):
    h = __import__("phosphor_burn.howinstalled", fromlist=["x"])
    assert h.dnf_skipped("Importing GPG key 0xA53D7305:\n") and h.dnf_skipped("Ignoring repositories: phosphor")
    assert h.dnf_skipped("Error: Failed to download metadata for repo 'phosphor': Cannot download repomd.xml\n")
    assert h.dnf_skipped(">>> repomd.xml GPG signature verification error: Signing key not found\n")  # dnf 5
    assert not h.dnf_skipped("") and not h.dnf_skipped("Phosphor apps   1.5 MB/s | 1.5 kB     00:00    \n")
    monkeypatch.setattr(h, "_ask_packagekit", lambda *a, **k: (False, None))
    monkeypatch.setattr(h.shutil, "which", lambda p: "/usr/bin/" + p)
    monkeypatch.setattr(h, "_dnf", lambda a, t: (0, "", "Importing GPG key 0xA53D7305:\n"))
    with pytest.raises(h.UpdateError, match="Couldn't check"):
        h.newer_rpm()

