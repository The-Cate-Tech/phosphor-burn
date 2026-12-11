# Decisions

Each entry says what was chosen, why, what else was considered, and whether it is settled.
Status is one of: DECIDED, OPEN (needs a test), or DEFERRED.

## D1. Drive xorriso; write no burning code

DECIDED. Burning, media detection and capacity come from xorriso (libburnia). It is in
RHEL 10's AppStream, so Rocky has it today. Alternatives: K3b and Brasero both lean on
`growisofs` (dvd+rw-tools), which RHEL 10 does not ship, and EL10's own request to package
it was still open when this was written. Writing our own burner on libburn adds bugs on
media that cannot be re-burned.

## D2. Python 3.11+ and PySide6, matching Phosphor

DECIDED. Same stack as Phosphor, so the two apps look alike and can share code. Phosphor's
theme is a set of tokens read as module attributes (`theme.GREEN`, `theme.PANEL_BG`),
switched live by `apply()`. Phosphor Burn starts with a copy of that file and the `modern`
look as the default. A shared `phosphor-ui` package replaces the copy once two apps need
the same fix twice.

## D3. GPL-3.0-or-later, DCO sign-off, names reserved

DECIDED. Same as Phosphor (docs/LICENSING.md there). xorriso is GPL-3.0-or-later and
PySide6 is used under LGPL-3.0, so GPL-3.0-or-later fits both. Every source file starts
with the same two SPDX lines. A dependency licence check runs in the tests, as in Phosphor.

## D4. Core, CLI and window are separate; a model can suggest but never burn

DECIDED. `phosphor_burn.core` does the work. A CLI with `--json` output wraps it. The
window calls the same core. Later, a local model calls the same functions as tools in
Phosphor's tool format.

The rule that matters: **a burn is started by a person clicking a confirm dialog, always.**
A model, a script, or the CLI can build a plan (which files, which disc, what fits) but a
plan only becomes a burn through the confirm dialog. Reason: a burn cannot be undone, and a
model that misreads a request must never cost a disc. Read-only tools (drive info, will it
fit, list a disc) can run freely.

## D5. Discs are UDF, for Windows and for files over 4 GB

OPEN. Decided: the data disc filesystem is UDF, because ISO 9660 cannot hold a file over
4 GB cleanly on Windows, and the target files are model files of tens of GB.

Undecided: how to write it on EL10. As far as is known, xorriso does not author UDF (not
yet checked against 1.5.6), so something else must build the image, and xorriso (or
cdrskin) then burns the finished image.

Checked on Rocky 10.3 (2026-12-11): `udftools`, `genisoimage` and `cdrkit` are not in any
enabled repository, EPEL and CRB included. Only `xorriso` is present. So the two obvious
tools are out without packaging them ourselves.

Candidates:

- `pycdlib` (pure Python, pip-installable, LGPL-2.1-only, compatible with GPL-3.0): writes
  an ISO 9660 plus UDF 2.60 image from files without root or a system tool. In a test it
  built an image holding a 4.4 GiB file in about 3 seconds, and read it back with the full
  length in both the UDF and ISO 9660 records. That check is pycdlib reading its own
  output, so it proves nothing about other readers.
- `genisoimage -udf` and `mkudffs`: not available (above). Only worth revisiting if we
  package them ourselves.

Result (2026-12-11, Rocky 10.3, kernel 6.12.0-264.24.1.el10_3): `scripts/spike-udf.sh`
path C PASSED. The image pycdlib built mounted with `mount -t udf` and the 4.4 GiB file
(4613734400 bytes) was intact. The kernel ships the `udf` module. Separately, a 16 GiB file
plus 1,500 small files wrote in 13 s with a peak of 29 MB of memory, so pycdlib streams
file data and does not hold the payload in memory.

Status: DECIDED for Linux. pycdlib builds the UDF 2.60 + ISO 9660 image; xorriso burns it.
Still open before this is called done:

- Windows must read the image, including the file over 4 GB. Not tested.
- DONE (2026-12-11): burned to real media (50 GB BD-R DL, ASUS BW-16D1X-U) and read back on
  Rocky 10.3 as UDF; all nine files, about 40 GiB, matched their SHA256SUMS.
- DONE (2026-12-11): LGPL-2.1-only is in the allow-list (`tests/test_licences.py`), with the
  reasoning and where its licence was read in docs/LICENSING.md and THIRD-PARTY.md.
- The 16 GiB test used a sparse file, so the 13 s says nothing about real read speed.

Fallback if Windows fails: ISO 9660 with Rock Ridge via xorriso, labelled Linux-only.

## D6. Verify after every burn

DECIDED. The image carries a SHA256SUMS manifest. After the burn the disc is ejected,
reinserted, mounted read-only and checked. A pass is shown in green; a failure shows the
list of bad files. Reason: M-DISC is only worth its price if the data is known good.

## D7. Finalize by default

DECIDED. The disc is closed after the burn. Leaving it open (multisession) comes later and
is off by default. Reason: a closed disc reads in every drive, and M-DISC is write-once.

## D8. A disc is a project of some type; data is only the first type

DECIDED. The core models a "disc project" with a type. `data` is the only type now. A
`bdmv` type (playable Blu-ray video with scenes and menus) can be added without changing
the window, the meter or the burn step. Reason: the video work is planned and should not
need a rewrite.

## D9. Develop on BD-RE, never on M-DISC

DECIDED. BD-RE discs can be erased and reused, so the burn path can be tested many times
at low cost. M-DISC is used only after a pipeline has passed on BD-RE. The tests use image
files (`stdio:` targets) for everything that does not need a real disc.

## D10. Install from source first, AppImage and Flathub later

DEFERRED. Phosphor already ships an AppImage build and plans Flathub. Burn follows once the
first version burns and verifies a disc. The first target is Rocky Linux 10.3 only.

## D11. The image is built as a file in the user cache folder, then burned

Status: decided. The disc image is written to `~/.cache/phosphor-burn/img-*/disc.img`, burned with
xorriso, and deleted afterwards. It is not built in `/tmp`, which can be RAM on some distros, and a
50 GB image would exhaust it. Space is checked before the build (`check_space`). The cost is that a
full disc needs up to a disc's worth of free space on the home drive. Building straight into the
burner as a stream would avoid that but removes the chance to check the image before burning.

## D12. Test mode

Status: decided. `phosphor-burn --test-mode [folder]` runs the whole pipeline (checksums, image,
burn, verify) against a file (`stdio:` target) instead of a drive. Same code path as a real burn
except the device name, so it exercises everything but the laser.

## D13. Verification reads UDF

Status: decided. After a burn the disc is mounted (the desktop's own mount, else `udisksctl`) and
every file is hashed against `SHA256SUMS`. The reported filesystem is shown, so a disc that mounted
as iso9660 rather than udf is visible to the user.

## D14. The file picker is a small file manager

Status: decided. Burning is mostly choosing files, and the files are often on a drive that is not
the home folder (the author's models live on a separate drive). So the left pane has a Places
sidebar listing Home, the standard folders and every drive with a filesystem, a path bar, Back and
Up, and a Hidden toggle. This is what Dolphin and Files offer, and people expect it.
Rejected: a native "Add files" dialog only. It cannot be dragged from, and it hides the two-pane
idea the app is built on.

## D15. Drives are found with lsblk and mounted with udisks, never root

Status: decided. `lsblk -J` lists drives, hiding swap, LVM and RAID members, loop devices, the
optical drive and system mounts (`/boot` and friends). An unmounted drive is mounted with
`udisksctl mount`, which polkit allows for the logged-in user, the same path the desktop uses. The
device must be one lsblk listed (`mount_device` refuses anything else), so a crafted name cannot
reach udisksctl. Encrypted drives are hidden until an unlock flow exists (see ROADMAP).

## D16. The disc size is read from the disc, not assumed

Status: decided. The meter must match the disc in the drive. At startup, and when the window gets
focus again (no more than once per 15 seconds, never while busy), the disc is read with xorriso and
the size selector follows it. A size picked by hand wins until the app is restarted. Polling on a
timer was rejected: every read takes the drive exclusively and spins it up. A 50 GB M-DISC shows as
46.6 GiB, which is the 24438784 blocks the drive reports, not a rounding error.

## D17. Drag and drop gives feedback

Status: decided. The disc pane gets a dashed accent outline and a "Drop here" message while a drag
is over it, and shows a hint when empty. The file pane drags with a badge ("3 items") instead of
Qt's default. Right-click menus do the same job for people who do not drag.
