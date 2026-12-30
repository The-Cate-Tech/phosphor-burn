# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dennis Godowsky
"""Draw docs/images/window.png and discs.png: the real window, with made-up files and a made-up disc.

    python3 scripts/screenshots.py EMPTY_FOLDER

EMPTY_FOLDER becomes the pretend home folder, and its name shows in the picture (/home/alex is good).
"""

import os
import sys
import time
from pathlib import Path

HOME = Path(sys.argv[1])
os.environ.update(HOME=str(HOME), QT_QPA_PLATFORM="offscreen", XDG_DATA_HOME=str(HOME / ".local/share"),
                  XDG_CONFIG_HOME=str(HOME / ".config"), XDG_CACHE_HOME=str(HOME / ".cache"))
ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from PySide6.QtWidgets import QApplication  # noqa: E402

from phosphor_burn.core import Media, Place, catalog  # noqa: E402
from phosphor_burn.ui import window as wm  # noqa: E402
from phosphor_burn.ui.discs import DiscsDialog  # noqa: E402

GB = 10 ** 9
FILES = {"Family photos 2019-2026": [("2019/Beach day.jpg", 4), ("2024/Graduation.jpg", 6), ("2026/raw/IMG_0412.dng", 11 * 1000)],
         "Home movies": [("Lake cabin 1994.mkv", 9 * 1000), ("Wedding.mkv", 12 * 1000)],
         "Documents/Family tree": [("Family tree.ods", 1)], "Music/Band demos": [("Take 3.flac", 90)],
         "Downloads": [("rocky-10.iso", 9000)], "Pictures": [("Wallpaper.png", 5)]}


def sparse(p: Path, mb: int) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    with open(p, "wb") as fh:
        fh.truncate(mb * 10 ** 6)


for folder, files in FILES.items():
    for name, mb in files:
        sparse(HOME / folder / name, mb)

blank = Media("/dev/sr0", "ASUS BW-16D1X-U", "BD-R sequential recording", "blank", 24438784)
wm.detect = wm.look = lambda dev: blank
wm.drives = lambda: [("/dev/sr0", "ASUS BW-16D1X-U")]
wm.list_places = lambda: [Place("Home", "folder", str(HOME)), Place("Documents", "folder", "x"),
                          Place("Pictures", "folder", "x"), Place("Backup", "drive", "/run/media/alex/Backup", "/dev/sdb1", 4 * 10 ** 12, "xfs"),
                          Place("Camera", "drive", None, "/dev/sdc1", 128 * GB, "exfat")]
app = QApplication([])


def settle(cond, secs=20):
    end = time.time() + secs
    while time.time() < end and not cond():
        app.processEvents()
    for _ in range(40):
        app.processEvents()
        time.sleep(0.01)


w = wm.MainWindow()
w._poll.stop()
w.show()
w.label_edit.setText("FAMILY_2026")
w._label_changed()
w.add_paths([str(HOME / n) for n in ("Family photos 2019-2026", "Home movies", "Documents/Family tree")])
settle(lambda: len(w.scans) == 3 and w.media.is_blank)
w.grab().save(str(ROOT / "docs/images/window.png"))

catalog.now = lambda: "2026-12-20 14:05"
catalog.record_burn("a" * 64, "FAMILY_2025", "BD-R", "6b", 44 * GB, [f"Family photos/{n}" for n in ("Beach day.jpg", "Graduation.jpg", "Lake cabin.jpg")])
catalog.record_check("a" * 64, True, [])
catalog.now = lambda: "2026-11-02 09:30"
catalog.record_burn("b" * 64, "HOME_MOVIES", "BD-R", "4b", 47 * GB, ["Lake cabin 1994.mkv", "Wedding.mkv"])
catalog.record_check("b" * 64, True, [])
d = DiscsDialog(w)
d.show()
d.find.setText("lake cabin")
d.fill()
settle(lambda: False, 1)
d.grab().save(str(ROOT / "docs/images/discs.png"))
os._exit(0)
