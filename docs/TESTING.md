# Testing

How Phosphor Burn is tested, what has been proven on real discs, and the
by-hand check before a release. The README's "What is tested" section is the
short version of this page.

## Run the tests

```sh
pip install -e ".[dev]"
QT_QPA_PLATFORM=offscreen python -m pytest -q     # offscreen only on a machine with no display
```

The burn tests need `xorriso`. They burn to an image file, so no drive or disc
is needed.

## On every push (GitHub, `.github/workflows/tests.yml`)

Ubuntu 22.04 with xorriso: the full test suite with the window offscreen,
plus `shellcheck -S warning scripts/*.sh`.

## The automated tests

106 tests when this page was written (some files run one test over several
inputs, so the count below per file is of test functions). `python -m pytest
--collect-only -q` gives the current number.

| File | What it checks |
|---|---|
| `test_burn.py` (11) | burn refuses without confirmation; device names are checked; check fits; burn to a file reproduces the image; a failed burn raises; speed is validated and passed through; burn accepts a speed; write once detection; only optical drives and plain files are targets; stdio refuses a link or folder; a link to an optical drive is accepted |
| `test_cli.py` (6) | plan with a preset; plan says when it does not fit; build then verify; burn needs the long flag; burn to a file with the flag; errors are readable |
| `test_desktop.py` (6) | not offered outside an appimage; install writes entry and icons; offered again when the appimage moved; a source install entry is left alone; remove undoes install; awkward paths round trip |
| `test_image.py` (11) | roundtrip verifies; names survive on both sides; a changed file is caught; a shrunk file is caught; a file shrinking mid read is caught; a file added after hashing is caught; manifest matches sha256sum format; empty project is refused; many files do not run out of file handles; file over 4 gib; every file is checked while building |
| `test_licences.py` (3) | every dependency has an allowed licence; dependencies are written up; source files carry the spdx header |
| `test_media.py` (11) | blank dl disc; no disc; written disc is not blank; stdio summary fallback; detect uses runner and explains failures; list devices; presets match the real dl size; missing drive is explained plainly; eject unmounts then ejects; eject failure is explained; install hint follows the distro |
| `test_packaging.py` (5) | qt version matches the pinned pyside6; every requirement is pinned with a hash; python is pinned by hash; notices cover what ships and skip what was removed; notices fail when a licence is missing |
| `test_places.py` (5) | parse hides system noise and keeps data drives; old lsblk single mountpoint field; garbage is an error; standard folders first; mount parses udisks output and refuses unknown devices |
| `test_project.py` (9) | label rules; add remove and duplicates; scan counts; symlinks and odd names are skipped; estimate is never below the real image; a chosen link is followed but links inside are not; broken link is refused; looks secret; scan lists secrets |
| `test_ui.py` (24) | meter levels; meter text; real burn explains what is missing; too big says how much; test mode burn end to end; remove and clear; screenshot; navigation and history; places mount on click; a real disc always sets the size; watcher picks up a disc; eject button opens tray; no disc is not an error on startup; context menu adds to disc; drop outline and drag badge; disc menu removes; write once is acknowledged in the confirm dialog; speed defaults to 4x; a short job cannot unlock the window during a long one; closing is refused during a burn; the disc is read again just before burning; confirm lists likely secrets; test mode folder argument is optional; app grid button only for an unlisted appimage |
| `test_verify.py` (5) | good tree; bad and missing files; missing manifest; unsafe paths are refused; read errors are not reported as checksum failures |

## Real discs (all on Rocky Linux 10.3, ASUS BW-16D1X-U, Verbatim M-DISC BD-R DL 50 GB)

| Release | Burn | Result |
|---|---|---|
| first burn | about 30 GiB, drive's maximum speed | 7 of 8 files verified; one 7 GiB file across the layer switch had unreadable patches. Led to decision D18 |
| 0.0.5 | about 46 GB of GGUF files at 4x, across the layer switch | Verify passed; `sha256sum -c` on the mounted disc reported every file OK (author) |
| 0.1.2 | about 46 GB at 6x, with the pre-burn read and in-build file check | Verify passed (author) |

Debian 13 and Arch: the install script and every automated test pass in clean
containers, including burning an image to a file with the distro's own
xorriso; the 0.1.2 AppImage opens its window under Xvfb on both. No real
drive or disc was used there.

## Not tested yet

More than one disc per speed; a second drive reading a disc; Windows or macOS
reading a disc; other burners; 25 GB and 100 GB discs; BD-RE; a real drive on
Debian or Arch; a Wayland-only session. There is no way to cancel a burn once it starts.

## By hand, before a release (on Petra)

1. Install the release build and check `phosphor-burn --version`.
2. Without a disc: `phosphor-burn build` an image to a file from a folder with a file over
   4 GiB, then `phosphor-burn verify` it.
3. With a disc, when a release changes the burn path: burn it, run
   `sha256sum -c SHA256SUMS` on the mounted disc, and add the result to the
   table above with drive, firmware, disc and speed.
4. In the window: a burn in progress can't be edited or closed half-way.
