# Changelog

## 0.2.1 (2027-01-01)

- **Check for updates gives a real answer.** It could say "the newest" when nobody had been able to look: `dnf`, run by an ordinary account, leaves the signed Phosphor repository out and still ends as if all were well. It now asks the system's package service first (PackageKit, the one behind GNOME Software and KDE Discover) and `dnf` only where that can't be asked. It reads what they say, not only how they end, and says "couldn't check" when a software source couldn't be read. With an update waiting it opens Discover on KDE and GNOME Software elsewhere.
- No Flatpak in this release. The suite does RPMs first, then AppImages; its roadmap says when Flatpaks return.

## 0.2.0 (2026-12-28)

Safer burns, a searchable list of your discs, and packages for more systems. The reasons are in
docs/DECISIONS.md, D25 to D30.

A running burn is protected:
- It carries on if the window crashes, a terminal closes, or Ctrl+C is pressed. Before, any of these
  could stop the burner half-way and ruin a write-once disc.
- The computer is asked not to sleep or shut down while a disc is written.
- The tray no longer closes by itself. Looking for a disc used to pull an open tray shut, also
  moments after a burn had opened it.
- A tray that doesn't open afterwards is no longer reported as a failed burn.

Fixed, things that got stuck or failed:
- A folder that couldn't be read left the window saying "Measuring" for ever, with Burn blocked.
- A job that failed at once could leave the window locked.
- File names that aren't valid UTF-8 (common on old drives) crashed the scan. Names too long for a
  disc failed only after all checksums were done. Both are now left out at once, with the reason.
- Files you may not read are found while measuring, not after an hour of checksums.
- Very deep folders no longer fail.
- Removing something and adding it again while it was being measured could show the wrong size.
- Typing another drive's name kept the old drive's disc on screen.
- Verify works where the desktop refuses to mount a disc (over SSH, for example), and Open disc finds
  discs whose label has accents.
- `phosphor-burn build` could delete a file already at the output path when it failed early.
- An eject that hangs is explained. A pressed disc (a film) is no longer called write-once.
- Disc images left behind by a crash, up to 50 GB each, are deleted at the next start.

New:
- **Cancel**, during checksums, image building and Verify. It disappears once writing starts.
- **My discs** (*More* menu, or `phosphor-burn discs WORDS`): find which disc a file is on and when
  each disc last passed. Kept on this computer only.
- **Save the disc as an image file**, and **burn an image file**.
- **Files from other apps:** `phosphor-burn FILE...` opens with them on the list.
- **The Phosphor bus**, off by default: a local model can ask and suggest, never burn (docs/BUS.md).
- What is left out of the disc is listed in the question before the burn.
- A choice of drive in the *More* menu when there are several, and *Check for updates*.
- The name, version and author along the bottom of the window.
- `--selftest`, and packages: RPM, .deb, Arch PKGBUILD, Flatpak and a portable tarball, beside the
  AppImage. Built on GitHub and installed there on six systems before anything is published.

Changed:
- The menu entry and icons are named after the app ID. An entry made by 0.1.x is replaced.
- Labels are shown in capitals, which is how they were always written to the disc.
- One new dependency: jeepney (MIT).
- Docs: the author reports every speed setting has now burned a 50 GB M-DISC successfully (D18). New
  pages: docs/BUS.md and docs/CONNECTIONS.md. THIRD-PARTY.md had two damaged sentences; repaired.

## 0.1.3 (2026-12-17)

- **Add to app grid.** Run straight from a download, an AppImage has no menu entry, so GNOME and
  KDE on Wayland showed a generic icon in the dock. A button now appears in that case only; one
  click adds Phosphor Burn to the app grid and menu with its own icon, for your account only.
  `--add-to-app-grid` and `--remove-from-app-grid` do the same from a terminal. An entry made by
  a source install is never replaced or removed (D24).
- The AppImage now carries the full icon set (scalable SVG and PNGs from 16 to 512 px, every size
  drawn from the same SVG) and its menu entry, where AppImage managers such as Gear Lever and
  AppImageLauncher look for them. Before, it had one 256 px PNG.

- Docs: a full dual-layer M-DISC (about 46 GB) burned at 6x with 0.1.2 passed Verify. With the
  4x disc, both speeds have now written a whole disc that reads back perfectly; only full speed
  has failed (D18). 4x stays the default.

## 0.1.2 (2026-12-12)

A full audit (D22, D23). Every fix below has a test; there are now 106.

Safety and integrity:
- The command line can no longer write to anything but an optical drive (`/dev/srN`) or, for
  tests, an ordinary file. `--device stdio:/dev/sda` used to be accepted.
- The disc is read again just before writing, so a disc swapped after it was checked is never
  written to.
- A job finishing (mounting a drive, a failed scan) can no longer unlock the window during a
  burn, and the disc's contents, label and drive are locked while anything runs.
- Closing the window during a burn is refused.
- Files are checked again as they go into the image: one that changed or shrank after being
  measured stops the build before anything is burned, and no half-built image is left behind.

Easier:
- Likely secrets (`.env`, private keys, `.ssh`, password databases, folders named `keys`) are
  listed in the confirm dialog and by `phosphor-burn plan`.
- A link you add yourself (for example to a folder on another drive) is followed instead of
  silently left out.

Licensing and the AppImage:
- The AppImage now carries the licence and notice of everything inside it, generated from each
  project's own records, and a real written offer for the LGPL source. See THIRD-PARTY.md.
- Everything in it is pinned by version and SHA-256, and what the app never loads is removed:
  75 MB instead of 97 MB.
- Source installs need `PySide6-Essentials` only, not all of PySide6.

Smaller: PySide6's deprecated short enum names replaced; verify's mount tools time out and name
the missing package; `--test-mode --look` fixed; tests now run on GitHub for every push.

- Docs: the second real burn was a full dual-layer disc (about 46 GB) at 4x, so it crossed the
  layer switch where the first burn failed, and it read back perfectly. D18 now says this points
  to full speed as the cause, and that it is one disc each way, not proof.

## 0.1.1 (2026-12-11)

- AppImage: one file with its own Python and Qt, no install. Built and published by GitHub
  Actions for every version tag, which also tests it by building, burning to a file and verifying.
  It was also run on clean Debian 13 and Arch: the window starts, and a burn to a file verifies.
- Updates: the AppImage carries update information and each release has a `.zsync` file, so
  AppImageUpdate and similar tools update it in place, downloading only what changed. A fixed
  link always gives the newest: `releases/latest/download/Phosphor-Burn-x86_64.AppImage`.
- xorriso still comes from the distro and is not bundled (D21).
- The menu entry's categories are now AudioVideo and DiscBurning, as the desktop-entry spec
  expects.

## 0.1.0 (2026-12-11)

- First release. A real M-DISC burn of three GGUF files passed Verify and an independent
  `sha256sum -c` (D18 is still open: that burn may not have crossed the layer boundary).
- Installs and passes all tests on Debian 13 and Arch as well as Rocky Linux 10.3 (tested in
  clean containers, no real drive).
- Messages about a missing tool give the right install command for the distro: dnf, apt or
  pacman, with the right package name (`libisoburn` on Arch, `eject` on Debian).
- `scripts/dev-install.sh` checks for Python's venv module, which Debian ships separately.
- D20 records why Flathub comes after an AppImage.

## 0.0.5 (2026-12-11)

- Burn no longer goes grey without saying why. A bar above the meter always says what to do next
  ("drag files", "put in a blank disc", "this disc already has data", "too much by X") and, where it
  can, gives the button that fixes it: Check disc now, or Eject disc.
- Burn stays clickable once files are added. If something is missing, clicking it explains what and
  offers the fix.
- The app watches the drive every few seconds while it waits for a disc, so Check disc is optional.
- A blank disc in the drive always sets the size for a real burn; the size dropdown is only for
  planning with no disc in. The old rule that blocked a burn when the dropdown was changed is gone.
- The write-once acknowledgement moved from a tick box beside Burn into the confirm dialog: "Burn
  it" stays disabled until it is ticked.
- A used disc no longer turns the meter red with "OVER" (it was measuring against that disc's few
  KiB of leftover space).
- "Can't find the drive" is explained in plain words instead of raw xorriso output.

## 0.0.4 (2026-12-11)

- Burn speed setting (drive decides, 2x, 4x, 6x, 8x), 4x by default, and `--speed` on the command line.
- The media type is shown, and a write-once disc (BD-R, M-DISC) must be acknowledged before a burn.
  The confirm dialog names the disc type and speed.
- Verify reports a file the drive cannot read as unreadable (disc or drive problem), not as a
  bare I/O error.
- The README no longer claims a clean verification. The first real burn had one unreadable file.

## 0.0.3 (2026-12-11)

- The disc size is read from the disc and the meter follows it, instead of assuming 25 GB.
- Right-click a file or folder: Add to disc. Right-click on the disc: Remove, Clear.
- Dashed outline and message while dragging over the disc pane; a badge shows the item count
  while dragging from the file pane.

## 0.0.2

- File picker is a small file manager: Places sidebar, every drive (mounted or not), path bar,
  Back, Up, Hidden toggle. Unmounted drives mount through udisks as the normal user.

## 0.0.1

- First working version: detect the drive and disc, build a UDF 2.60 + ISO 9660 + Rock Ridge
  image with pycdlib, burn it with xorriso, verify it against SHA256SUMS. Command line with
  `--json`, two-pane window with a fill meter, a test mode that burns to a file.
- Verified on Rocky Linux 10.3 with an ASUS BW-16D1X-U on a 50 GB BD-R DL disc.
