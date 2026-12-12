# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dennis Godowsky
import os

import pytest

from phosphor_burn.core import DiscProject, ProjectError, estimate_image_bytes, scan_path, build_image


def test_label_rules():
    DiscProject("OK_label-1")
    for bad in ("", "has space", "a" * 31, "ünï"):
        with pytest.raises(ProjectError):
            DiscProject(bad)


def test_add_remove_and_duplicates(tree):
    p = DiscProject()
    p.add(tree / "models")
    p.add(tree / "notes.txt")
    with pytest.raises(ProjectError, match="already"):
        p.add(tree / "models")
    p.remove("models")
    assert [e.name for e in p.entries] == ["notes.txt"]
    with pytest.raises(ProjectError, match="does not exist"):
        p.add(tree / "nope")
    with pytest.raises(ProjectError, match="reserved"):
        p.add(tree / "notes.txt", name="SHA256SUMS")


def test_scan_counts(tree):
    sc = scan_path(tree)
    assert sc.files == 3 and sc.dirs == 5
    assert sc.bytes == 300_000 + 6 + 6


def test_symlinks_and_odd_names_are_skipped(tree):
    os.symlink(tree / "notes.txt", tree / "link")
    (tree / "bad\\name").write_text("x")
    sc = scan_path(tree)
    assert any("symlink" in s for s in sc.skipped)
    assert any("backslash" in s for s in sc.skipped)
    assert sc.files == 3


def test_estimate_is_never_below_the_real_image(tree, tmp_path):
    p = DiscProject("EST")
    p.add(tree)
    info = build_image(p, tmp_path / "e.img")
    assert estimate_image_bytes(p.scan()) >= info.bytes
    assert estimate_image_bytes(p.scan()) < info.bytes + 8 * 1024 * 1024


def test_a_chosen_link_is_followed_but_links_inside_are_not(tmp_path):
    real = tmp_path / "drive" / "models"
    real.mkdir(parents=True)
    (real / "m.gguf").write_bytes(b"x" * 100)
    (real / "inner").symlink_to(real / "m.gguf")
    link = tmp_path / "models-link"
    link.symlink_to(real)
    p = DiscProject()
    p.add(link)
    sc = p.scan()
    assert sc.files == 1 and sc.bytes == 100
    assert any("symlink" in s for s in sc.skipped)  # the link inside the folder
    assert [it.rel for it in p.items()] == ["models-link", "models-link/m.gguf"]


def test_broken_link_is_refused(tmp_path):
    (tmp_path / "gone").symlink_to(tmp_path / "nothing")
    with pytest.raises(ProjectError, match="broken link"):
        DiscProject().add(tmp_path / "gone")


@pytest.mark.parametrize("name,is_dir,want", [
    (".env", False, True), (".env.local", False, True), (".env.example", False, False),
    ("server.pem", False, True), ("id_ed25519", False, True), ("id_ed25519.pub", False, False),
    ("vault.kdbx", False, True), (".ssh", True, True), ("keys", True, True),
    ("model.gguf", False, False), ("keys.txt", False, False), ("Photos", True, False)])
def test_looks_secret(name, is_dir, want):
    from phosphor_burn.core import looks_secret
    assert looks_secret(name, is_dir) is want


def test_scan_lists_secrets(tmp_path):
    d = tmp_path / "proj"
    (d / "keys").mkdir(parents=True)
    (d / ".env").write_text("TOKEN=x")
    (d / "keys" / "a.pem").write_text("x")
    (d / "readme.md").write_text("x")
    p = DiscProject()
    p.add(d)
    assert sorted(p.scan().secrets) == ["proj/.env", "proj/keys", "proj/keys/a.pem"]
