# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dennis Godowsky
import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))


@pytest.fixture
def tree(tmp_path):
    """A small messy tree: nested folders, spaces, Unicode, an empty folder."""
    root = tmp_path / "src"
    (root / "models" / "sub dir" / "ünï").mkdir(parents=True)
    (root / "empty").mkdir()
    (root / "models" / "a.gguf").write_bytes(os.urandom(300_000))
    (root / "models" / "sub dir" / "ünï" / "файл.txt").write_text("hello\n")
    (root / "notes.txt").write_text("notes\n")
    return root


@pytest.fixture(autouse=True)
def private_folders(tmp_path_factory, monkeypatch):
    """No test reads or writes the real disc list, settings or image cache."""
    base = tmp_path_factory.mktemp("xdg")
    for var in ("XDG_DATA_HOME", "XDG_CONFIG_HOME", "XDG_CACHE_HOME"):
        monkeypatch.setenv(var, str(base / var))
