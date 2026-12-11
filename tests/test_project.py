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
