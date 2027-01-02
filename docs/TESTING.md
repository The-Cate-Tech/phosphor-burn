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
`--selftest` with the network cut off, plus `shellcheck -S warning scripts/*.sh`. A version tag also
builds every package and installs each one on Rocky 10, Alma 10, Fedora, Debian 13, Ubuntu 24.04 and Arch.

## The automated tests

171 tests for 0.2.0 (some files run one test over several
inputs, so the count below per file is of test functions). `python -m pytest
--collect-only -q` gives the current number.

| File | What it checks |
|---|---|
| `test_020.py` (27) | one test for each core fix and addition in 0.2.0: names that used to crash; very deep folders; a failed build leaves other files alone; **a burn outlives the app** being killed, interrupted or cut off; a broken progress display doesn't stall it; the tray, eject and drive list; My discs survives damage and stays private; the bus over its real socket, its fence, and that it has no way to burn; no network code anywhere; the update check |
| `test_burn.py` (11) | burn refuses without confirmation; device names are checked; check fits; burn to a file reproduces the image; a failed burn raises; speed is validated and passed through; burn accepts a speed; write once detection; only optical drives and plain files are targets; stdio refuses a link or folder; a link to an optical drive is accepted |
| `test_cli.py` (6) | plan with a preset; plan says when it does not fit; build then verify; burn needs the long flag; burn to a file with the flag; errors are readable |
| `test_desktop.py` (7) | not offered outside an appimage; install writes entry and icons; offered again when the appimage moved; a source install entry is left alone; remove undoes install; awkward paths round trip; the 0.1 entry is replaced |
| `test_image.py` (11) | roundtrip verifies; names survive on both sides; a changed file is caught; a shrunk file is caught; a file shrinking mid read is caught; a file added after hashing is caught; manifest matches sha256sum format; empty project is refused; many files do not run out of file handles; file over 4 gib; every file is checked while building |
| `test_licences.py` (3) | every dependency has an allowed licence; dependencies are written up; source files carry the spdx header |
| `test_media.py` (11) | blank dl disc; no disc; written disc is not blank; stdio summary fallback; detect uses runner and explains failures; list devices; presets match the real dl size; missing drive is explained plainly; eject unmounts then ejects; eject failure is explained; install hint follows the distro |
| `test_packaging.py` (6) | the version is the same everywhere; qt version matches the pinned pyside6; every requirement is pinned with a hash; python is pinned by hash; notices cover what ships and skip what was removed; notices fail when a licence is missing |
| `test_places.py` (5) | parse hides system noise and keeps data drives; old lsblk single mountpoint field; garbage is an error; standard folders first; mount parses udisks output and refuses unknown devices |
| `test_project.py` (9) | label rules; add remove and duplicates; scan counts; symlinks and odd names are skipped; estimate is never below the real image; a chosen link is followed but links inside are not; broken link is refused; looks secret; scan lists secrets |
| `test_ui.py` (38) | meter levels; meter text; real burn explains what is missing; too big says how much; test mode burn end to end; remove and clear; screenshot; navigation and history; places mount on click; a real disc always sets the size; watcher picks up a disc; eject button opens tray; no disc is not an error on startup; context menu adds to disc; drop outline and drag badge; disc menu removes; write once is acknowledged in the confirm dialog; speed defaults to 4x; a short job cannot unlock the window during a long one; closing is refused during a burn; the disc is read again just before burning; confirm lists likely secrets; test mode folder argument is optional; app grid button only for an unlisted appimage; credit line; a failed or late scan; cancel; left-over images; changing the drive; save and burn an image; My discs after a burn; a suggestion needs a yes; the bus is off by default; looking never closes the tray |
| `test_verify.py` (5) | good tree; bad and missing files; missing manifest; unsafe paths are refused; read errors are not reported as checksum failures |

## Virtual machines, for 0.2.0 (2026-12-28)

Real installs of each system in QEMU, with a virtual disc drive holding a disc made by Phosphor Burn,
logged in on the machine's own screen (not over SSH, which has fewer rights).

| | Rocky 10.3, SELinux enforcing | Debian 13.8 | Arch (kernel 7.3) | the Flatpak, on Rocky 10.3 |
|---|---|---|---|---|
| Package installs, `--selftest` | pass | pass | pass (tarball) | pass |
| Sees the drive and the disc | pass | pass | pass | pass |
| Verify, mounted by the desktop's udisks | pass | pass | pass | pass (reads the drive directly) |
| My discs records it | pass | pass | pass | pass |
| The system refuses to sleep during a "burn" | pass | pass | pass | lock seen |
| Eject; the tray then stays open | pass | pass | pass | eject: pass |

SELinux logged no denials. These found three bugs that containers couldn't: the tray that closed itself,
Verify giving up when mounting is refused, and the Flatpak not listing drives.

**What this can't show:** a virtual drive can't burn. No desktop (GNOME, KDE) ran there; the window
was opened on a virtual X11 screen in containers. RHEL itself was only tested as Red Hat's free base image
in a container, with the libraries and xorriso it lacks taken from Rocky's matching repositories.

## Real discs (all on Rocky Linux 10.3, ASUS BW-16D1X-U, Verbatim M-DISC BD-R DL 50 GB)

| Release | Burn | Result |
|---|---|---|
| first burn | about 30 GiB, drive's maximum speed | 7 of 8 files verified; one 7 GiB file across the layer switch had unreadable patches. Led to decision D18 |
| 0.0.5 | about 46 GB of GGUF files at 4x, across the layer switch | Verify passed; `sha256sum -c` on the mounted disc reported every file OK (author) |
| 0.1.2 | about 46 GB at 6x, with the pre-burn read and in-build file check | Verify passed (author) |
| 0.1.x | every speed setting (drive decides, 2x, 4x, 6x, 8x), at least one disc each, several at 6x | successful (reported by the author, 2026-12-22) |

The first failure has not been seen again. Its cause was never proven (D18).

## Not tested yet

A real burn with 0.2.0; a second drive reading a disc; Windows or macOS reading a disc; other burners;
25 GB, 100 GB and rewritable discs; CD and DVD; a real drive on Debian or Arch; a full RHEL desktop.

## By hand, before a release (on a real PC with a burner)

Without a disc:

1. Install the RPM, open Phosphor Burn from the app grid. The icon shows in the grid and in the dock, and
   the bottom line shows the right version.
2. `phosphor-burn --test-mode`: add a folder, press Burn, press Cancel. Then burn, and it verifies.
3. *More* > *Save the disc as an image file*, then `phosphor-burn verify` on it.

With a disc:

4. Put in a disc you burned before. It is recognised. *Verify disc* passes. It is in *My discs*, and a
   search finds one of its files.
5. *Open disc in files*, then eject. The tray stays open.
6. Burn a disc. While it writes, there is no Cancel, the window won't close, and
   `systemd-inhibit --list` shows Phosphor Burn. Afterwards the tray opens and stays open.
7. Put it back, *Verify disc*, and add the result to the table above with drive, disc and speed.

## 0.2.1: the update check (2027-01-01)

By Claude, in a Rocky 10.3 container or a cloud computer. Dennis has not tested this version.

- Tested: 166 of 173 tests; 5 are skipped there, and 2 (burning to a file) need xorriso, which that computer lacks. They fail the same way without this change. GitHub runs all of them before a release.
- The check is tested against what PackageKit and dnf really said on Rocky 10.3 and Fedora 45, recorded with Phosphor Local AI 0.21.0: an update waiting, nothing waiting, the service gone, the signing key missing, the repository out of reach.
- Not tested: the button clicked in Phosphor Burn's window, on GNOME or on KDE.
