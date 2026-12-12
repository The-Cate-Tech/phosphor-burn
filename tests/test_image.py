# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dennis Godowsky
import hashlib
import os
import resource

import pycdlib
import pytest

from phosphor_burn.core import DiscProject, ImageError, build_image, hash_project, verify_image
from phosphor_burn.core.image import manifest_text


def test_roundtrip_verifies(tree, tmp_path):
    p = DiscProject("RT")
    p.add(tree / "models")
    p.add(tree / "notes.txt")
    seen = []
    info = build_image(p, tmp_path / "a.img", progress=lambda s, d, t: seen.append(s))
    assert info.files == 3 and info.bytes % 2048 == 0
    assert {"hash", "image"} <= set(seen)
    res = verify_image(tmp_path / "a.img")
    assert res.ok and res.checked == 3


def test_names_survive_on_both_sides(tree, tmp_path):
    p = DiscProject("NM")
    p.add(tree / "models")
    build_image(p, tmp_path / "n.img")
    iso = pycdlib.PyCdlib()
    iso.open(str(tmp_path / "n.img"))
    try:
        assert iso.has_udf() and iso.has_rock_ridge()
        udf = {c.file_identifier().decode() for c in iso.list_children(udf_path="/models") if c.file_identifier()}
        assert "sub dir" in udf and "a.gguf" in udf
        rr = {c.rock_ridge.name().decode() for c in iso.list_children(iso_path="/D0000001")
              if c.rock_ridge and c.rock_ridge.name()}
        assert {"sub dir", "a.gguf"} <= rr
    finally:
        iso.close()


def test_a_changed_file_is_caught(tree, tmp_path):
    p = DiscProject("BAD")
    p.add(tree / "models")
    hashes = hash_project(p)
    (tree / "models" / "a.gguf").write_bytes(os.urandom(300_000))
    # caught while building, before anything could be burned, and no image is left behind
    with pytest.raises(ImageError, match="changed while"):
        build_image(p, tmp_path / "b.img", hashes=hashes)
    assert not (tmp_path / "b.img").exists()


def test_a_shrunk_file_is_caught(tree, tmp_path):
    p = DiscProject("SHRINK")
    p.add(tree / "models")
    hashes = hash_project(p)
    os.truncate(tree / "models" / "a.gguf", 1000)
    with pytest.raises(ImageError, match="changed while|got shorter"):
        build_image(p, tmp_path / "s.img", hashes=hashes)
    assert not (tmp_path / "s.img").exists()


def test_a_file_shrinking_mid_read_is_caught(tmp_path):
    from phosphor_burn.core.image import _LazyFile
    size = 16 * 1024 * 1024  # far past any read-ahead buffer, so the shrink is really seen
    f = tmp_path / "f.bin"
    f.write_bytes(b"x" * size)
    lf = _LazyFile(f, size)
    assert lf.read(1000) == b"x" * 1000
    os.truncate(f, 2 * 1024 * 1024)
    with pytest.raises(ImageError, match="got shorter"):
        while lf.read(1024 * 1024):
            pass
    lf.close()


def test_a_file_added_after_hashing_is_caught(tree, tmp_path):
    p = DiscProject("LATE")
    p.add(tree / "models")
    hashes = hash_project(p)
    (tree / "models" / "late.bin").write_bytes(b"x" * 10)
    with pytest.raises(ImageError, match="appeared after"):
        build_image(p, tmp_path / "l.img", hashes=hashes)


def test_manifest_matches_sha256sum_format(tree):
    p = DiscProject("MF")
    p.add(tree / "notes.txt")
    text = manifest_text(hash_project(p)).decode()
    assert text == f"{hashlib.sha256(b'notes' + bytes([10])).hexdigest()}  ./notes.txt\n"


def test_empty_project_is_refused(tmp_path):
    with pytest.raises(ImageError, match="empty"):
        build_image(DiscProject("E"), tmp_path / "e.img")


def test_many_files_do_not_run_out_of_file_handles(tmp_path):
    src = tmp_path / "many"
    src.mkdir()
    for i in range(600):
        (src / f"f{i:04d}.txt").write_text(str(i))
    soft, hard = resource.getrlimit(resource.RLIMIT_NOFILE)
    resource.setrlimit(resource.RLIMIT_NOFILE, (200, hard))
    try:
        p = DiscProject("MANY")
        p.add(src)
        build_image(p, tmp_path / "m.img")
        assert verify_image(tmp_path / "m.img").checked == 600
    finally:
        resource.setrlimit(resource.RLIMIT_NOFILE, (soft, hard))


def test_file_over_4_gib(tmp_path):
    src = tmp_path / "big"
    src.mkdir()
    with open(src / "model.gguf", "wb") as fh:
        fh.truncate(4 * 1024 ** 3 + 12345)
    (src / "tiny.txt").write_text("t")
    p = DiscProject("BIG")
    p.add(src)
    build_image(p, tmp_path / "big.img")
    res = verify_image(tmp_path / "big.img")
    assert res.ok and res.checked == 2
    os.remove(tmp_path / "big.img")


def test_every_file_is_checked_while_building(tree, tmp_path, monkeypatch):
    """The in-build check is only worth something if pycdlib reads each file once, in order."""
    from phosphor_burn.core import image as im
    seen = []
    real = im._LazyFile.digest
    monkeypatch.setattr(im._LazyFile, "digest", lambda self: seen.append(real(self)) or seen[-1])
    p = DiscProject("ALL")
    p.add(tree)
    build_image(p, tmp_path / "all.img")
    assert seen and all(d is not None for d in seen)
