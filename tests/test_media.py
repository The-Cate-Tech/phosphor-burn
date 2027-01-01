# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dennis Godowsky
import pytest

from phosphor_burn.core import media

# Real output from the author's ASUS BW-16D1X-U with a blank Verbatim M-DISC BD-R DL.
BLANK_DL = """\
xorriso 1.5.6 : RockRidge filesystem manipulator, libburnia project.

Drive current: -outdev '/dev/sr0'
Media current: BD-R sequential recording
Media status : is blank
Media summary: 0 sessions, 0 data blocks, 0 data, 46.6g free
Drive current: -outdev '/dev/sr0'
Drive access : exclusive:unrestricted
Drive type   : vendor 'ASUS' product 'BW-16D1X-U' revision 'A105'
Drive id     : 'EXAMPLE00001 '
Media current: BD-R sequential recording
Media product: VERBAT/IMf/0 , Mitsubishi Kagaku Media Co.
Media status : is blank
Media blocks : 0 readable , 24438784 writable , 24438784 overall
Media summary: 0 sessions, 0 data blocks, 0 data, 46.6g free
"""

NO_DISC = """\
Drive current: -outdev '/dev/sr0'
Drive type   : vendor 'ASUS' product 'BW-16D1X-U' revision 'A105'
Media current: is not recognizable
"""

WRITTEN = """\
Drive type   : vendor 'ASUS' product 'BW-16D1X-U' revision 'A105'
Media current: BD-R sequential recording
Media status : is written , is closed
Media blocks : 24438784 readable , 0 writable , 24438784 overall
"""


def test_blank_dl_disc():
    m = media.parse_toc(BLANK_DL, "/dev/sr0")
    assert m.drive == "ASUS BW-16D1X-U"
    assert m.media_type == "BD-R sequential recording"
    assert m.is_blank and m.is_bluray and m.has_disc
    assert m.writable_blocks == 24438784
    assert m.capacity_bytes == 24438784 * 2048
    assert round(m.capacity_bytes / 1024 ** 3, 1) == 46.6


def test_no_disc():
    m = media.parse_toc(NO_DISC, "/dev/sr0")
    assert not m.has_disc and m.drive == "ASUS BW-16D1X-U" and m.capacity_bytes == 0


def test_written_disc_is_not_blank():
    m = media.parse_toc(WRITTEN, "/dev/sr0")
    assert m.status == "closed" and not m.is_blank


def test_stdio_summary_fallback():
    text = ("Media current: stdio file, overwriteable\nMedia status : is blank\n"
            "Media summary: 0 sessions, 0 data blocks, 0 data, 54.2g free\n")
    m = media.parse_toc(text, "stdio:/x")
    assert m.is_blank and m.capacity_bytes > 50 * 1024 ** 3


def test_detect_uses_runner_and_explains_failures():
    assert media.detect("/dev/sr0", runner=lambda a, t: (0, BLANK_DL)).is_blank
    with pytest.raises(media.MediaError, match="permission"):
        media.detect("/dev/sr0", runner=lambda a, t: (1, "xorriso : FAILURE : Permission denied"))
    with pytest.raises(media.MediaError, match="busy"):
        media.detect("/dev/sr0", runner=lambda a, t: (1, "Cannot grab drive: busy"))


def test_list_devices():
    out = "0  -dev '/dev/sr0' rwrw-- :  'ASUS    ' 'BW-16D1X-U     '\n"
    assert media.list_devices(runner=lambda a, t: (0, out)) == [("/dev/sr0", "ASUS BW-16D1X-U")]


def test_presets_match_the_real_dl_size():
    assert media.PRESETS["BD-R DL 50 GB"] == 24438784


def test_missing_drive_is_explained_plainly():
    out = ("libburn : FAILURE : Cannot access '/dev/sr0' as SG_IO CDROM drive\n"
           "xorriso : FAILURE : Cannot acquire drive '/dev/sr0'\n")
    assert "plugged in" in media.explain_failure(out)


def test_eject_unmounts_then_ejects():
    calls = []

    class R:
        returncode = 0
        stdout = stderr = ""

    def run(argv, **kw):
        calls.append(argv[0])
        return R()
    media.eject_disc("/dev/sr0", runner=run)
    assert calls == ["udisksctl", "eject"]


def test_eject_failure_is_explained():
    class R:
        returncode = 1
        stdout = ""
        stderr = "eject: unable to eject"
    with pytest.raises(media.MediaError, match="would not open"):
        media.eject_disc("/dev/sr0", runner=lambda argv, **kw: R())


def test_install_hint_follows_the_distro(tmp_path):
    from phosphor_burn.core.util import install_hint
    cases = {"ID=arch\n": "sudo pacman -S libisoburn",
             'ID=ubuntu\nID_LIKE=debian\n': "sudo apt install xorriso",
             'ID="rocky"\nID_LIKE="rhel centos fedora"\n': "sudo dnf install xorriso"}
    for text, want in cases.items():
        f = tmp_path / "os-release"
        f.write_text(text)
        assert install_hint("xorriso", str(f)) == want
