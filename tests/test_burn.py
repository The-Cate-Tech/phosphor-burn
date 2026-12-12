# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dennis Godowsky
import shutil

import pytest

from phosphor_burn.core import (BurnError, ConfirmationRequired, DiscProject, Media, build_image,
                                burn_image, check_fits, verify_image)
from phosphor_burn.core.burn import burn_command

needs_xorriso = pytest.mark.skipif(shutil.which("xorriso") is None, reason="xorriso not installed")


def test_burn_refuses_without_confirmation(tmp_path):
    img = tmp_path / "x.img"
    img.write_bytes(b"\0" * 2048)
    for bad in (False, None, 1, "yes"):
        with pytest.raises(ConfirmationRequired):
            burn_image(img, "/dev/sr0", confirmed=bad)


def test_device_names_are_checked():
    for bad in ("-eject", "sr0", "/dev/sr0; rm -rf /", "stdio:", ""):
        with pytest.raises(BurnError):
            burn_command("x.img", bad)
    assert burn_command("x.img", "/dev/sr0")[-2:] == ["-eject", "x.img"]
    assert burn_command("x.img", "stdio:/tmp/o.img", eject=False)[-1] == "x.img"


def test_check_fits(tmp_path):
    img = tmp_path / "x.img"
    img.write_bytes(b"\0" * 4096)
    ok = Media("/dev/sr0", "d", "BD-R sequential recording", "blank", 10)
    check_fits(img, ok)
    with pytest.raises(BurnError, match="no disc"):
        check_fits(img, Media("/dev/sr0"))
    with pytest.raises(BurnError, match="not blank"):
        check_fits(img, Media("/dev/sr0", "d", "BD-R", "closed", 10))
    with pytest.raises(BurnError, match="Remove some files"):
        check_fits(img, Media("/dev/sr0", "d", "BD-R", "blank", 1))


@needs_xorriso
def test_burn_to_a_file_reproduces_the_image(tree, tmp_path):
    p = DiscProject("BURNT")
    p.add(tree)
    img = tmp_path / "in.img"
    info = build_image(p, img)
    target = tmp_path / "disc.img"
    seen = []
    burn_image(img, f"stdio:{target}", confirmed=True, eject=False,
               progress=lambda s, d, t: seen.append((s, d, t)))
    assert seen and seen[-1][0] == "burn"
    assert target.read_bytes()[:info.bytes] == img.read_bytes()
    assert verify_image(target).ok


@needs_xorriso
def test_a_failed_burn_raises(tmp_path):
    img = tmp_path / "in.img"
    img.write_bytes(b"\0" * 4096)
    with pytest.raises(BurnError):
        burn_image(img, "stdio:/nonexistent-dir/disc.img", confirmed=True, eject=False)


def test_speed_is_validated_and_passed_through():
    assert "speed=4b" in burn_command("x.img", "/dev/sr0", speed="4b")
    assert not any(a.startswith("speed=") for a in burn_command("x.img", "/dev/sr0", speed="auto"))
    assert not any(a.startswith("speed=") for a in burn_command("x.img", "/dev/sr0"))
    for bad in ("4", "fast", "4b; rm -rf /", "-4b", "100b", "b4"):
        with pytest.raises(BurnError):
            burn_command("x.img", "/dev/sr0", speed=bad)


@needs_xorriso
def test_burn_accepts_a_speed(tree, tmp_path):
    p = DiscProject("SPD")
    p.add(tree)
    img = tmp_path / "in.img"
    build_image(p, img)
    target = tmp_path / "disc.img"
    burn_image(img, f"stdio:{target}", confirmed=True, eject=False, speed="4b")
    assert verify_image(target).ok


def test_write_once_detection():
    bdr = Media("/dev/sr0", "d", "BD-R sequential recording", "blank", 10)
    bdre = Media("/dev/sr0", "d", "BD-RE", "blank", 10)
    assert bdr.write_once and not bdre.write_once
    assert not Media("/dev/sr0").write_once
    assert not Media("stdio:/x", "d", "stdio file, overwriteable", "blank", 10).write_once
    assert "write-once" in bdr.describe() and "write-once" not in bdre.describe()


@pytest.mark.parametrize("dev", ["/dev/sda", "/dev/nvme0n1", "/dev/../etc/passwd", "sr0",
                                 "stdio:/dev/sda", "stdio:relative.img", "/dev/sr0x"])
def test_only_optical_drives_and_plain_files_are_targets(dev):
    with pytest.raises(BurnError):
        burn_command("x.img", dev)


def test_stdio_refuses_a_link_or_folder(tmp_path):
    (tmp_path / "dir").mkdir()
    (tmp_path / "link").symlink_to("/dev/null")
    for t in ("dir", "link"):
        with pytest.raises(BurnError):
            burn_command("x.img", f"stdio:{tmp_path / t}")
    burn_command("x.img", f"stdio:{tmp_path / 'new.img'}")  # a new file is fine


def test_a_link_to_an_optical_drive_is_accepted(tmp_path, monkeypatch):
    import os.path
    monkeypatch.setattr(os.path, "realpath", lambda p: "/dev/sr0" if p == "/dev/cdrom" else p)
    assert "dev=/dev/cdrom" in burn_command("x.img", "/dev/cdrom")
