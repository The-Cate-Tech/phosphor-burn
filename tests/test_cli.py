# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dennis Godowsky
import json
import shutil

import pytest

from phosphor_burn.cli import CONFIRM_FLAG, main


def run(capsys, *argv):
    rc = main(list(argv))
    out = capsys.readouterr()
    return rc, out.out, out.err


def test_plan_with_a_preset(tree, capsys):
    rc, out, _ = run(capsys, "plan", "--json", "--preset", "BD-R 25 GB", str(tree))
    data = json.loads(out)
    assert rc == 0 and data["fits"] and data["files"] == 3


def test_plan_says_when_it_does_not_fit(tree, capsys, monkeypatch):
    monkeypatch.setitem(__import__("phosphor_burn.core", fromlist=["PRESETS"]).PRESETS, "BD-R 25 GB", 10)
    rc, out, _ = run(capsys, "plan", "--json", "--preset", "BD-R 25 GB", str(tree))
    assert rc == 1 and json.loads(out)["fits"] is False


def test_build_then_verify(tree, tmp_path, capsys):
    img = tmp_path / "c.img"
    rc, out, _ = run(capsys, "build", "--json", "-o", str(img), str(tree))
    assert rc == 0 and json.loads(out)["files"] == 3
    rc, out, _ = run(capsys, "verify", "--json", str(img))
    assert rc == 0 and json.loads(out)["ok"]


def test_burn_needs_the_long_flag(tmp_path, capsys):
    img = tmp_path / "x.img"
    img.write_bytes(b"\0" * 2048)
    rc, _, err = run(capsys, "burn", str(img))
    assert rc == 3 and CONFIRM_FLAG in err


@pytest.mark.skipif(shutil.which("xorriso") is None, reason="xorriso not installed")
def test_burn_to_a_file_with_the_flag(tree, tmp_path, capsys):
    img, disc = tmp_path / "c.img", tmp_path / "disc.img"
    run(capsys, "build", "-o", str(img), str(tree))
    rc, _, _ = run(capsys, "burn", "--json", "--no-eject", "--device", f"stdio:{disc}", CONFIRM_FLAG, str(img))
    assert rc == 0
    rc, out, _ = run(capsys, "verify", "--json", str(disc))
    assert rc == 0


def test_errors_are_readable(capsys):
    rc, _, err = run(capsys, "plan", "--preset", "BD-R 25 GB", "/nonexistent")
    assert rc == 1 and "does not exist" in err
