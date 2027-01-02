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

## D18. First real burn: what happened, and what changed

Status: likely answered, not proven. Recorded 2026-12-11. Updates: a full second burn at 4x passed
(2026-12-11), and a full third burn at 6x passed (2026-12-12), both below.

First real burn: Rocky Linux 10.3, ASUS BW-16D1X-U, Verbatim M-DISC BD-R DL 50 GB (a write-once
disc, so the BD-RE test in D9 did not take place), default speed, 8 files and a SHA256SUMS list,
about 40 GiB.

Result of Verify: 7 of 8 files matched. `z-anime-base-q8_0.gguf` failed with an I/O error.
The kernel logged an uncorrectable medium error and then drive timeouts. A `xorriso -check_media`
of blocks 12,219,300 to 12,224,000 found the following.

- The first layer ends at block 12,219,392. The file straddles that point, and the first bad block
  is 196 blocks into the second layer.
- Run 1 found five unreadable clusters (32 to 64 blocks each); run 2 found three. Two clusters
  (12,219,588 and 12,221,700) were unreadable both times; the others were not. Everything before
  the boundary, everything after block 12,224,000, and the other seven files read cleanly.

Not known: whether the cause is the disc, the burn or the drive's read. Possible causes include a weak
recording right after the layer switch at full burn speed, a flaw in this one disc, and a drive that
reads that area poorly. Untried: a slower burn, a second drive reading the same disc.

An earlier version of this project's notes called this burn verified. It was not: the "success" was
the disc mounting and listing its files, and the checksum run had not happened. Verify is now the
only thing that may be called verification.

Changes made because of it:

- Burn speed is a setting, 4x by default, passed as `speed=4b` to xorriso. The drive may treat it
  as a hint only.
- The media type is shown, and a write-once disc needs an explicit acknowledgement before Burn
  turns on. The confirm dialog names the disc and speed.
- A read error in Verify is reported as unreadable (disc or drive), not as a checksum failure.

Considered, not done yet:

- Formatting the BD-R first, which lets the drive replace bad blocks during the burn. xorriso's
  documentation says an unformatted BD-R keeps that off and allows full speed. It costs some
  capacity and speed, and it is untested here.
- Keeping files off the layer boundary. The boundary is fixed by the disc (block 12,219,392 on a
  50 GB BD-R DL) but file placement is not controllable with the current image builder.
- A mandatory test-mode run before a first write-once burn. The acknowledgement was chosen over
  it because test mode is a separate launch of the app.

Second burn (0.0.5, same machine and drive, a new M-DISC BD-R DL from the same spindle, three GGUF
files totalling about 46 GB, burned at 4x): Verify passed, and an independent `sha256sum -c
SHA256SUMS` on the mounted disc reported every file OK, as reported by the author. About 46 GB is
nearly the whole disc and far past the layer switch (about 23.3 GiB, block 12,219,392 × 2048 bytes),
so this burn wrote and read back the exact region where the first one failed.

What that shows: the same drive, disc type and amount of data gave a bad disc at full speed and a
perfect one at 4x. That points to writing the start of layer 1 at full speed as the cause, and it
supports 4x as the default. What it does not show: it is one disc each way, so a weak first disc
is not ruled out, and the second disc has been read only by the drive that burned it. Not done,
and still worth doing: a second burn at 4x, and reading a disc in another drive.

Third burn (0.1.2, same machine, drive and spindle, about 46 GB, 6x): Verify passed, as reported
by the author. So 4x and 6x have each written a whole dual-layer disc that reads back perfectly,
and only the drive's full speed has failed. That narrows the cause to the top speed (or to the
first disc), and 6x looks safe on this drive and media. 4x stays the default: it is the setting
with the most margin, and one good disc at 6x is not enough to move it.


Update, 2026-12-22: the author reports that every speed setting has now burned a 50 GB M-DISC
successfully, at least once each and several times at 6x, on the same machine and drive. So speed was
not the cause by itself: the failed first disc was most likely a bad disc or a one-off. That can't be
proven now. The other speeds have few discs behind them, and all were read by the drive that wrote
them. 4x stays the default because a slower burn costs only time and an M-DISC can't be redone, not
because faster is known to fail. The README no longer says that full speed fails.


## D19. Burn always says why it can't go, and offers the fix

Status: decided. Recorded 2026-12-11, after the first real use.

Problem: in 0.0.4 the Burn button went grey for five different reasons (no disc read, disc not blank,
size dropdown changed, write-once box unticked, folder still measuring). The reason was only in a small
status line that other messages overwrote, so in practice nothing told the user why, or what to do.
Two of the five were friction the app created itself: the size-dropdown rule, and a separate tick box
that only appeared after a disc was read.

Decided:

- One hint bar, always visible above the meter, with one sentence about the next step and, when
  there is one, a button that does it (Check disc now, Eject disc). Blue for a normal next step,
  amber for a problem, green for ready.
- Burn is enabled as soon as there is something to burn. Clicking it while something is missing
  shows the same sentence in a dialog, with the same fix button. A grey button explains nothing.
- The app re-reads the drive every 4 seconds while it is waiting for a disc (not while a used disc
  sits in it, so the drive is not spun up for nothing), and when the window regains focus.
- A blank disc in the drive sets the size for a real burn, and the dropdown is locked to it. With no
  disc in, the dropdown is free for planning. This removes the "choose size from disc to burn" rule.
- The write-once acknowledgement lives in the confirm dialog itself. Burn it is disabled until the
  box is ticked. D4 is unchanged: only that dialog can start a burn.
- The status line under the meter is now only for results and progress (burned, verified, problem),
  and refreshing the window no longer overwrites it.

Not changed: Phosphor Burn still refuses a disc that is not blank. Appending sessions to a used disc
is a roadmap item, not a default.


## D20. Flathub: not first, and only on Flathub's terms

Status: decided. Recorded 2026-12-11.

The goal is easy installs on Rocky, Debian and Arch. Flathub would do that, but three things stand in
the way, so it comes after an AppImage, not before.

1. **Flathub's generative AI policy** (amended September 2026). Submitters must disclose AI-generated
   code, documentation or packaging, naming the parts and roughly how much. Reviewers may reject a
   submission because of how much is generated, and disclosure does not mean acceptance. Most of
   Phosphor Burn's code and documentation was written with Claude (each commit says so in its
   Co-Authored-By line), so this must be disclosed in full. The policy also says the Flathub
   manifest may not contain AI-generated or AI-assisted content, and that AI tools may not open the
   submission pull request or write its description, commit messages or replies. So the author
   writes the manifest and handles the submission himself. Claude may help only with research and
   discussion.
2. **The sandbox.** Burning needs the drive's device node (`--device=all`). The file picker reads
   any folder and mounts drives through udisks (`--filesystem=host`, plus system D-Bus access to
   UDisks2). Flathub moderates each of these. An attempt to package K3b ran into burning tools that
   could not reach the drive inside the sandbox even with those permissions, and that thread has no
   resolution. This has to be proven by a real burn from a local Flatpak build before any
   submission.
3. **Maturity.** One clean burn is not enough history for a burner people will trust with
   write-once discs.

Order instead: an AppImage built by GitHub Actions and attached to tagged releases (no sandbox, and
it works the same on Rocky, Debian and Arch), then a local Flatpak build tested with a real burn,
then a Flathub submission written by the author, with the AI disclosure.

Debian and Arch were tested in clean containers: install, launch and all tests pass. Package names
for missing tools now follow the distro (`libisoburn` on Arch, `eject` as its own package on
Debian).


## D21. The AppImage brings its own Python and Qt, but not xorriso

Status: decided. Recorded 2026-12-11.

The AppImage holds CPython (python-build-standalone), PySide6-Essentials, pycdlib and Phosphor
Burn, built the same way as Phosphor's. It does not hold xorriso, udisks, lsblk or eject.

Why: those are the parts that talk to the drive and the system's disks. Every distro packages
them, keeps them patched, and sets their device permissions. A bundled xorriso would be one
more GPL binary to ship with its source and keep current. The app already names the right
install command for the distro when one is missing.

Updates: the AppImage carries `gh-releases-zsync` update information and every release has a
`.zsync` file, so update tools download only the changed blocks. The app itself does not check
for updates. That keeps it from contacting anything on the internet, which matters for an app
that handles people's private files. A fixed link, `releases/latest/download/Phosphor-Burn-x86_64.AppImage`,
always gives the newest.

Built by GitHub Actions from each version tag (`.github/workflows/release.yml`, called `appimage.yml` before 0.2.0). The workflow
refuses a tag that does not match `__version__`, and tests the AppImage it built (build an
image, burn it to a file, verify) before publishing. Tested by hand on clean Debian 13 and Arch
containers: the window starts, and a burn to a file verifies.


## D22. Full audit for 0.1.2: what was wrong, and how it is now prevented

Status: done. Recorded 2026-12-12.

A line-by-line review of every module, plus mypy, ruff, bandit and shellcheck, found these.
Each fix has a test, so it cannot quietly come back.

**Safety of the write.**

- The command line accepted `--device stdio:ANY_PATH`, so `stdio:/dev/sda` would have written
  an image over a hard disk. A real target must now resolve to `/dev/srN` (`/dev/cdrom` links
  are fine), and a `stdio:` test target must be an ordinary or new file outside `/dev`.
- A burn used the disc detected earlier. A disc swapped after that check, before the burn, was
  never read again, and xorriso would have appended to a used disc. The disc is now read again
  right before writing, and must be blank and big enough.
- One on/off "busy" switch was shared by every job, so mounting a drive or a failed folder scan
  during a burn unlocked the window. It is now a count of running jobs, and a failure never
  unlocks anything.
- During a burn, files could still be dropped on the disc, removed with Delete, or cleared from
  the right-click menu, which changed the list the burn was reading. The burn now works from its
  own copy, and the disc list, label and drive are locked while any job runs.
- Closing the window during a burn left xorriso writing with nobody watching. Closing is now
  refused until the burn ends; closing during a read-only job (verify, scan) exits cleanly.

**Integrity of the image.**

- If a file shrank between being measured and being written (a model still being saved, say),
  the image built "successfully" with the file cut short, and only Verify after the burn would
  have caught it. Now every file is hashed again as it is copied into the image and compared with
  the checksum list; any difference, a short read, or a file appearing late stops the build
  before anything is burned. A half-built image is deleted, never left looking usable.

**Ease of use.**

- A link chosen as a top-level item (say `~/models` pointing at another drive) was silently
  left off the disc. A link you pick is now followed; links inside folders are still left out.
- Likely secrets (`.env`, private keys, `.ssh`, `.gnupg`, password databases, folders named
  `keys` or `secrets`) are listed in the confirm dialog and by `phosphor-burn plan`. A disc is
  permanent and unencrypted, and the docs already warned about this; now the app checks. It
  warns, it does not block.

**Smaller.**

- 46 uses of PySide6's deprecated short enum names (`Qt.AlignLeft`) became full names
  (`Qt.AlignmentFlag.AlignLeft`), so a future PySide6 that drops the old names can't break the
  app. The AppImage always uses a fixed PySide6 now (D23), but source installs don't.
- Verify's calls to `findmnt` and `udisksctl` had no time limit and crashed on a missing tool;
  they now time out and name the package to install. Mount paths with spaces are decoded.
- `phosphor-burn --test-mode --look crt` took `--look` as the test folder.
- The CLI showed a Python traceback for a missing image file; it now prints one line.
- `pyproject.toml` asked for all of PySide6, which pulls in hundreds of MB of add-ons the app
  never imports. It now asks for PySide6-Essentials.

Tests went from 68 to 106. A new GitHub workflow runs them, and shellcheck, on every push.

## D23. The AppImage: pinned, trimmed, and fully noticed

Status: done. Recorded 2026-12-12.

0.1.1's AppImage worked, but the audit found it short on licensing: no LGPL-3.0 text, no
licence text for PySide6 or Qt, no notices for the libraries compiled into Python (OpenSSL,
libffi, expat and others) or inside Qt (HarfBuzz, FreeType, PCRE2 and others), and a
"written offer" that `SOURCES.txt` mentioned but no document made. It also shipped about
180 MB of Qt and Python it never loads, and took whatever versions were newest that day.

Decided:

- **Pinned.** python-build-standalone by release and SHA-256 of both archives; PySide6-Essentials,
  shiboken6 and pycdlib by version and SHA-256 (`pip --require-hashes`); Qt's notices from Qt's
  source at the same version, checked against what PySide6 reports.
- **Trimmed** (`scripts/appimage_trim.py`): only the Qt modules the app imports and the plugins a
  desktop needs to show a window, plus every library those link to, followed through ELF
  `NEEDED` entries. pip, Tk, Berkeley DB, curses and readline go too. 97 MB became 75 MB.
- **Noticed** (`scripts/appimage_notices.py`): every licence for what is left, from each
  project's own record, written into the AppImage and the sources archive. The build fails if
  one is missing. The written offer is now real, in `SOURCES.txt` and THIRD-PARTY.md.
- **Proven.** The build starts the trimmed app before packing. By hand, on clean Debian 13 and
  Arch with a real X11 display (Xvfb), the window opens, and on Debian without the system's
  libxcb-cursor, so the bundled copy is what made it work.

It needs glibc 2.34 or newer (the PySide6 wheels are built for that): Rocky/RHEL 9+,
Fedora 35+, Debian 12+, Ubuntu 22.04+, current Arch.


## D24. The icon, everywhere the AppImage shows up

Status: done. Recorded 2026-12-17.

Problem: the AppImage carried its icon only as one 256 px PNG at its top level. AppImage
managers found that. But most people double-click a download, and an AppImage run that way has
no menu entry. GNOME and KDE on Wayland choose a window's dock icon from the menu entry whose
name matches the app (`phosphor-burn`), so the dock showed a generic icon instead of ours.

Decided:

- The AppImage carries the full freedesktop icon set (`usr/share/icons/hicolor`: scalable SVG and
  PNGs from 16 to 512 px) and its menu entry (`usr/share/applications`). The 48 and 256 px PNGs
  are the hand-made ones; the rest are drawn from the SVG at build time by the AppImage's own Qt,
  so every size is the same design.
- An **Add to app grid** button, shown only when running from an AppImage that has no working
  entry. It writes the menu entry and icons to `~/.local/share` for that user. It is never done
  without the click: writing to someone's menu unasked is not ours to do. If the AppImage is
  moved, the button comes back so the entry can point at the new place.
- An entry that points at some other working copy (a source install) is never replaced, and
  `--remove-from-app-grid` removes only an entry the AppImage itself wrote (it marks its own).
- The `Exec=` line is quoted the way the Desktop Entry spec says (double quotes, with `"` `` ` ``
  `$` `\` escaped and `%` doubled), so a download path with spaces or odd characters still
  launches. Checked with `desktop-file-validate`.

## D25. One build, wrapped for every system

0.2.0 ships an RPM, a .deb, an Arch PKGBUILD, a portable tarball, an AppImage and a Flatpak. The
suite's rule makes the RPM the main one: it must install on Rocky or RHEL 10 with only BaseOS,
AppStream and the Phosphor repository.

- **One bundle.** `build-appimage.sh` makes a self-contained folder (its own Python and Qt, pinned by
  SHA-256) and packs it as the AppImage and the tarball. `build-packages.sh` wraps that same tarball
  as the RPM, .deb and PKGBUILD. One thing is tested, and the licence notices are written once.
- **Why not the distro's Python and Qt?** PySide6 for EL 10 is only in EPEL, which the rule excludes.
  The price: a security fix in Qt or Python needs a new release from us. The package is about 64 MB.
- **xorriso, udisks2 and util-linux stay the system's** (D21); the packages require them.
- **The Flatpak** can't use the system's xorriso, so it builds GNU xorriso itself. It needs every
  device and all files, because Flatpak has no "disc drive only" permission and any file may go on a
  disc. So its sandbox protects little, and the README says that. It has no network permission. It is
  for this project's own releases. It was written with AI help, so D20 still rules out Flathub.
- **Names.** Everything that lands in system folders uses the app ID
  `io.github.the_cate_tech.PhosphorBurn`. 0.1.x used `phosphor-burn`; adding the AppImage to the app
  grid, or running `dev-install.sh`, removes the old entry so there are never two.
- **Built on GitHub**, not with the suite's `phosphor-release` (D23). The RPM is built in a Rocky 10
  container there.

## D26. Once the disc is being written, nothing we do may stop it

A disc that can be written once doesn't forgive a program that dies half-way. Found while testing 0.2.0:

- **xorriso was tied to the app by a pipe.** If the window crashed, or a terminal was closed or got
  Ctrl+C, xorriso ended at its next progress line. If showing progress failed, the pipe filled up and
  the burn stalled for ever. It now runs in its own session and writes to a file that the app reads.
  Tests kill the app in three ways and check that the burner still finishes.
- **The computer could go to sleep.** The app now holds systemd-logind locks against sleep, idle and
  shutdown while it burns. If the system refuses, it says so and burns anyway. A power cut, or a forced
  shutdown by an administrator, can't be prevented.
- **The tray closed by itself.** xorriso pulls an open tray shut to look at the disc, and the window
  looked every four seconds, so a tray could close moments after a burn opened it. The kernel is asked
  first now. Only *Check disc* and starting a burn may move the tray.
- **Cancel** works during checksums and image building and during Verify. It disappears when writing starts.
- **A failure after writing** (the tray doesn't open) is reported as that, not as a failed burn.

## D27. The Phosphor bus: a model may ask and suggest

The suite's bus, as in Phosphor Date and Convert: JSON lines over a private socket file, off until
switched on in *More*. Four tools: what is in the drive, does this fit, which disc is this file on,
and suggest files. This is D4 made real: there is no tool that starts, confirms or prepares a burn,
and a test checks the list. A suggestion opens a question, and yes only adds files to the list.
Suggested paths are resolved first, must be in the home folder or on a mounted drive, and are refused
if they look like keys or passwords. `drive_info` answers from what the window last saw, so a model
can never disturb a drive that is burning. See [BUS.md](BUS.md).

## D28. My discs: a list that stays here

After a burn, and after every Verify, the app notes the disc's label, date, file names and the result
in `~/.local/share/phosphor-burn/discs`, one file per disc, readable only by you. It answers "which
disc is it on?" and "when did I last check it?" with no disc in the drive.

- A disc is recognised by the SHA-256 of its own `SHA256SUMS`, so nothing extra is written to it, and
  discs burned before 0.2.0 or on another computer join when they are verified.
- File names can be private. They stay on this computer, and *Forget this disc* removes an entry.
- Losing the list loses nothing on the discs.

## D29. One new dependency: jeepney

Keeping the computer awake, and mounting from inside the Flatpak, mean talking D-Bus. Options: run
`systemd-inhibit` and `gdbus` as programs (not in the Flatpak runtime in a usable form, since a lock
lasts only as long as its connection), use QtDBus (another Qt module), or jeepney (pure Python, MIT,
no dependencies, already in Phosphor Lin2Win). jeepney won.

## D30. Files can arrive from other apps

`phosphor-burn FILE...` opens the window with those files on the list, and the menu entry accepts
files, so a file manager or another Phosphor app can hand over with one command. A single disc image
is asked about: burn it as the disc, or add it as a file. Nothing is burned without the usual question.
What connects to what is in [CONNECTIONS.md](CONNECTIONS.md).

## D31. Check for updates asks PackageKit first (2026-12-30)

The suite's rule since 2026-12-30; the evidence and the options that were turned down are in SOFTWARE-MANAGERS.md in The-Cate-Tech/phosphor-packages. Found with Phosphor Mic on Rocky 10.3: `dnf check-update` run by an ordinary account skips a signed repository (the key isn't in that account's dnf cache and `--assumeno` declines it) and still exits with 0, so the button said "the newest" with an update waiting. PackageKit, the service behind GNOME Software and KDE Discover, holds the key and answers correctly for any account, whichever repository the package came from. So: `pkcon -p get-updates` first; dnf only where that can't be asked, and a repository dnf skipped is reported as "couldn't check". Never `-y`, never a key accepted, nothing installed, no forced refresh (it can ask for a password). The answer is as fresh as PackageKit's cache. To install, the button opens Discover on KDE and GNOME Software elsewhere. Known gap: Fedora Workstation 44 and later, where GNOME Software no longer uses PackageKit; nothing was tested on Fedora.

## D32. Check for updates reads the words, not the exit code (2027-01-01)

The suite's rule as first written believed PackageKit's exit code. Phosphor Local AI 0.21.0 measured both programs on Rocky 10.3 and Fedora 45: `pkcon` ends with 0 when its service is gone, and with 5 both for "no updates" and for a repository it couldn't read; `dnf -q` doesn't print "Ignoring repositories"; dnf 5 marks trouble with `>>>` and names no repository. So the words are read too, `-q` is gone, and anything that isn't a clear answer is "couldn't check". The recorded answers are in the tests.
