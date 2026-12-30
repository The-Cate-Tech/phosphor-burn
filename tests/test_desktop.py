# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dennis Godowsky
"""Adding the AppImage to the app grid, and taking it off again."""

import pytest

from phosphor_burn import APP_ID, desktop


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "share"))
    img = tmp_path / "Apps" / "Phosphor Burn.AppImage"  # a space in the path, on purpose
    img.parent.mkdir()
    img.write_bytes(b"\x7fELF")
    monkeypatch.setenv("APPIMAGE", str(img))
    return tmp_path, img


def test_not_offered_outside_an_appimage(monkeypatch, tmp_path):
    monkeypatch.delenv("APPIMAGE", raising=False)
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path))
    assert desktop.appimage() is None and not desktop.needs_entry()
    with pytest.raises(OSError):
        desktop.install()


def test_install_writes_entry_and_icons(home):
    tmp, img = home
    assert desktop.needs_entry()
    entry = desktop.install()
    text = entry.read_text()
    assert f'Exec="{img}"' in text and f"Icon={APP_ID}" in text
    assert f"StartupWMClass={APP_ID}" in text
    assert desktop._exec_of(entry) == str(img)  # the quoted path reads back intact
    share = tmp / "share/icons/hicolor"
    assert (share / f"scalable/apps/{APP_ID}.svg").exists()
    assert (share / f"256x256/apps/{APP_ID}.png").exists()
    assert not desktop.needs_entry()


def test_offered_again_when_the_appimage_moved(home):
    tmp, img = home
    desktop.install()
    moved = img.with_name("new.AppImage")
    img.rename(moved)
    assert desktop.needs_entry(moved)


def test_a_source_install_entry_is_left_alone(home, tmp_path):
    tmp, _img = home
    other = tmp / "bin" / "phosphor-burn"
    other.parent.mkdir()
    other.write_text("#!/bin/sh\n")
    desktop.entry_path().parent.mkdir(parents=True)
    desktop.entry_path().write_text(f"[Desktop Entry]\nExec={other}\n")
    assert not desktop.needs_entry()       # a working entry exists: don't offer to replace it
    assert desktop.remove() is False       # and never delete it
    assert desktop.entry_path().exists()


def test_remove_undoes_install(home):
    tmp, _img = home
    desktop.install()
    assert desktop.remove() is True
    assert not desktop.entry_path().exists()
    assert not (tmp / f"share/icons/hicolor/scalable/apps/{APP_ID}.svg").exists()


@pytest.mark.parametrize("name", ["plain.AppImage", "with space.AppImage", 'q"uote$and`tick.AppImage',
                                  "back\\slash.AppImage", "100%.AppImage"])
def test_awkward_paths_round_trip(tmp_path, monkeypatch, name):
    monkeypatch.setenv("XDG_DATA_HOME", str(tmp_path / "share"))
    img = tmp_path / name
    img.write_bytes(b"x")
    entry = desktop.install(img)
    assert desktop._exec_of(entry) == str(img)


def test_the_0_1_entry_is_replaced_not_doubled(home):
    old = desktop.entry_path(desktop.LEGACY_ID)
    old.parent.mkdir(parents=True)
    old.write_text(f"[Desktop Entry]\nExec=/old\n{desktop.MARK}\n")
    desktop.install()
    assert desktop.entry_path().exists() and not old.exists()
