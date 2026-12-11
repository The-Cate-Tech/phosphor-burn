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
