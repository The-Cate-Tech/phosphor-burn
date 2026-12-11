# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dennis Godowsky
import hashlib

import pytest

from phosphor_burn.core import VerifyError, verify_tree
from phosphor_burn.core.verify import parse_manifest


def _mk(root, files):
    lines = []
    for rel, data in files.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_bytes(data)
        lines.append(f"{hashlib.sha256(data).hexdigest()}  ./{rel}\n")
    (root / "SHA256SUMS").write_text("".join(lines))


def test_good_tree(tmp_path):
    _mk(tmp_path, {"a.txt": b"a", "d/b.txt": b"bb"})
    r = verify_tree(tmp_path)
    assert r.ok and r.checked == 2


def test_bad_and_missing_files(tmp_path):
    _mk(tmp_path, {"a.txt": b"a", "b.txt": b"b"})
    (tmp_path / "a.txt").write_bytes(b"changed")
    (tmp_path / "b.txt").unlink()
    r = verify_tree(tmp_path)
    assert not r.ok and len(r.bad) == 2


def test_missing_manifest(tmp_path):
    with pytest.raises(VerifyError, match="not found"):
        verify_tree(tmp_path)


def test_unsafe_paths_are_refused():
    h = "0" * 64
    with pytest.raises(VerifyError, match="unsafe"):
        parse_manifest(f"{h}  ./../../etc/passwd\n".encode())
    with pytest.raises(VerifyError, match="unsafe"):
        parse_manifest(f"{h}  /etc/passwd\n".encode())
    with pytest.raises(VerifyError, match="unreadable"):
        parse_manifest(b"garbage\n")


def test_read_errors_are_not_reported_as_checksum_failures(tmp_path, monkeypatch):
    import builtins
    import errno
    _mk(tmp_path, {"a.txt": b"a", "b.txt": b"bb"})
    real_open = builtins.open

    def flaky(path, *a, **k):
        if str(path).endswith("b.txt"):
            raise OSError(errno.EIO, "Input/output error")
        return real_open(path, *a, **k)

    monkeypatch.setattr(builtins, "open", flaky)
    r = verify_tree(tmp_path)
    assert not r.ok and len(r.bad) == 1
    assert "unreadable" in r.bad[0] and "disc or drive" in r.bad[0]
    assert "checksum differs" not in r.bad[0]
