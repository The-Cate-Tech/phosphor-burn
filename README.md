# Phosphor Burn

Drag, drop and burn data to Blu-ray and M-DISC on Linux. By [Cate-Tech](https://github.com/The-Cate-Tech).

![Phosphor Burn window: file browser on the left, the disc on the right, a fill meter below](docs/images/window.png)

*The window with sample files. The disc size and the fill meter come from the disc in the drive.*

Linux has had no simple, maintained burner for Blu-ray data discs: K3b isn't packaged for
RHEL 10 and Brasero is abandoned. Phosphor Burn is a small two-pane app that does one job:
pick files, see how much of the disc they take, press Burn, and check the result.

**Status: early (0.1.3).** Two full dual-layer M-DISCs (about 46 GB each) read back perfectly:
one burned at 4x with 0.0.5, one at 6x with 0.1.2. The first burn, of the same size at the
drive's full speed, did not: one file of eight could not be read just after the disc's second
layer begins. That points to full speed as the cause, which is why 4x is the default, but it is
one disc per speed, not proof (see [what is tested](#what-is-tested) and
[decision D18](docs/DECISIONS.md)). Installs and passes its tests on Rocky Linux 10.3, Debian 13
and Arch; only Rocky has burned a real disc. Windows readability is untested.

## What it does

- **Two panes.** Your files on the left, with a Places list of every drive (mounted or not),
  a path bar, Back and Up. The disc on the right. Drag across, double-click, or right-click and
  choose Add to disc.
- **Fill meter.** Shows how much of the disc the burn will use, measured against the exact size
  the drive reports for the inserted disc. Green below 75%, amber to 92%, red above, and the
  bar above it says how much to remove if it will not fit.
- **UDF discs.** The disc is UDF 2.60 with ISO 9660 and Rock Ridge beside it, so Linux reads it
  and Windows should. Files over 4 GiB (model files, video) work.
- **Checksums on the disc.** A `SHA256SUMS` file goes on every disc. After the burn, *Verify
  disc* reads every file back and compares. A file the drive can't read is reported as unreadable
  (a disc or drive problem), separately from a file whose checksum differs.
- **Knows what is in the drive.** Shows the media type, says plainly when a disc is write-once
  (BD-R, M-DISC), and asks you to tick that you understand, in the confirm dialog, before it will
  burn one. Burn speed is a setting, 4x by default.
- **Guards the write.** Before writing it reads the disc again, so a disc swapped since it was
  checked is never touched. Every file is checked again as it goes into the disc image, so a
  file that changed while you were working stops the build instead of reaching the disc. The
  window stays locked, and can't be closed, while a burn runs.
- **Warns about secrets.** A disc is permanent and anyone can read it. Files that look like
  secrets (`.env`, private keys, `.ssh`, password databases, a folder named `keys`) are listed
  in the confirm dialog, so you can take them off first.
- **Always says what's next.** A bar above the meter tells you the next step or what is in the
  way (no disc, a disc that already has data, too much to fit), with a button that fixes it where
  it can (Check disc now, Eject disc). It notices a disc going in by itself.
- **Looks like Phosphor.** `modern` and `crt` looks, with the same colours.
- **Command line** for scripts, with `--json`.
- **Test mode.** `phosphor-burn --test-mode` runs the whole thing against a file, so you can
  try it without a disc.

Data discs only for now. Playable Blu-ray video, menus and chatting with a local model to
drive the app are on the [roadmap](docs/ROADMAP.md).

## Install

### The AppImage (easiest)

One file with its own Python and Qt. Nothing else is installed. It needs a 64-bit Intel or AMD
Linux with glibc 2.34 or newer (Rocky/RHEL 9+, Fedora 35+, Debian 12+, Ubuntu 22.04+, current
Arch), and xorriso from your distro.

Rocky Linux, RHEL, Fedora:

```
sudo dnf install xorriso
```

Debian, Ubuntu:

```
sudo apt install xorriso
```

Arch:

```
sudo pacman -S libisoburn
```

Then download the newest AppImage, make it runnable, and start it:

```
mkdir -p ~/Applications && cd ~/Applications && curl -fLO https://github.com/The-Cate-Tech/phosphor-burn/releases/latest/download/Phosphor-Burn-x86_64.AppImage && chmod +x Phosphor-Burn-x86_64.AppImage && ./Phosphor-Burn-x86_64.AppImage
```

Each [release](https://github.com/The-Cate-Tech/phosphor-burn/releases) also lists a `SHA256SUMS`
file to check the download against, and the source of everything inside the AppImage. The
licences of everything inside are listed in [THIRD-PARTY.md](THIRD-PARTY.md#inside-the-appimage).

**Icon and app grid:** run straight from a download, the AppImage shows an **Add to app grid**
button at the top. One click puts Phosphor Burn in your app grid and menu with its icon, so the
dock shows it too. It writes only to your own `~/.local/share`, and
`./Phosphor-Burn-x86_64.AppImage --remove-from-app-grid` takes it out again. AppImage managers
such as Gear Lever do the same job and find the icon on their own.

**Updating:** the AppImage carries update information. AppImageUpdate, and other tools that read
it, replace it with the newest release and download only the parts that changed. Or download the
link above again. The app itself never checks for updates or contacts the internet.

### From source

Install xorriso and Python's venv with one of these.

Rocky Linux, RHEL, Fedora:

```
sudo dnf install xorriso python3
```

Debian, Ubuntu:

```
sudo apt install xorriso python3-venv eject udisks2
```

Arch:

```
sudo pacman -S libisoburn python udisks2
```

Then get Phosphor Burn and install it:

```
git clone https://github.com/The-Cate-Tech/phosphor-burn.git
```
```
cd phosphor-burn && bash scripts/dev-install.sh
```

This makes a private environment in `~/.local/share/phosphor-burn`, puts `phosphor-burn` in
`~/.local/bin`, and adds an app-grid launcher with its icon. It needs no root. Remove it with
`bash scripts/uninstall.sh`.

Flathub is planned but not soon: see [decision D20](docs/DECISIONS.md).

## Use

Open Phosphor Burn from the app grid, or run `phosphor-burn`.

1. Drag files or folders from the left onto the disc on the right (or right-click, Add to disc).
2. Put a **blank** disc in the drive. The app notices it and the size follows the disc. The bar
   above the meter says what to do if anything is in the way.
3. Set a label if you want one (letters, digits, `_` and `-`).
4. Press **Burn** and confirm. The disc ejects when it is done.
5. Put the disc back in and press **Verify disc**.

Try it first without a disc:

```
phosphor-burn --test-mode
```

### Command line

```
phosphor-burn info
```
```
phosphor-burn plan --preset "BD-R DL 50 GB" ~/models
```
```
phosphor-burn build -o /tmp/disc.img --label MODELS_01 ~/models
```
```
phosphor-burn burn --yes-burn-this-disc /tmp/disc.img
```
```
phosphor-burn verify /dev/sr0
```

`info`, `plan`, `build` and `verify` never write a disc. `burn` refuses to run unless you
type `--yes-burn-this-disc`.

## Read this before burning

- **A burn cannot be undone,** and M-DISC is permanent. Test on a rewritable BD-RE first.
  M-DISC is only sold as write-once BD-R, so there is no rewritable M-DISC to practise on.
- **Always run Verify.** Reading the disc back is the only proof it worked. On the author's first
  burn it found a file the drive could not read, which mounting and browsing the disc never showed.
- **Nothing is encrypted.** Anyone with the disc can read everything on it. Keep keys, tokens,
  `.env` files and password stores off it unless you have encrypted them yourself.
- **Only blank discs are written.** Adding to a used disc (multisession) isn't supported yet.
- **A full disc needs free space while it builds.** The image is written to
  `~/.cache/phosphor-burn` first, up to a disc's worth, then burned, then deleted.
- **Symlinks, unreadable files and names with a backslash or newline are left out.** The window
  tells you when it skips something.

## How it works

1. The files are hashed (SHA-256) and listed in `SHA256SUMS`.
2. [pycdlib](https://github.com/clalancette/pycdlib) builds the disc image as a file, streaming
   the data, so a 40 GB disc uses about 30 MB of memory.
3. `xorriso` writes the image to the disc.
4. Verify mounts the disc as you (through udisks, no root) and checks every file.

The pieces are separate: [`core`](phosphor_burn/core) does the work, [`cli.py`](phosphor_burn/cli.py)
and [`ui`](phosphor_burn/ui) are thin. Only a person's confirmation can start a burn, so a
script or, later, a local model can plan but not write a disc
([decision D4](docs/DECISIONS.md)).

## What is tested

- 106 automated tests: parsing the drive's output, dependency licences and the AppImage's pins
  and notices, image building (including a file over 4 GiB, 600 files with a small open-file
  limit, and files that change or shrink while the image is built), what a burn may write to,
  burning to a file, verifying, the command line, and the window (including that a burn can't
  be unlocked, edited or closed half-way). They run on GitHub for every push.
- **Real disc, first burn:** Rocky Linux 10.3, kernel 6.12, ASUS BW-16D1X-U (firmware A105),
  Verbatim M-DISC BD-R DL 50 GB, burned at the drive's default (maximum) speed. The disc mounts as
  UDF and 7 of 8 files (about 30 GiB) matched their checksums. One 7 GiB file, which straddles the
  point where the disc switches layers, has unreadable patches of 32 to 64 blocks within about
  3,000 blocks after that point. Two spots failed on every read and others varied between reads.
  See [decision D18](docs/DECISIONS.md).
- **Real disc, second burn (0.0.5):** same machine and drive, a new M-DISC BD-R DL from the same
  spindle, three GGUF files totalling about 46 GB, burned at 4x. That is nearly the whole disc, so
  the data crosses the layer switch where the first burn failed. Verify passed, and
  `sha256sum -c SHA256SUMS` run with coreutils on the mounted disc reported every file OK (reported
  by the author).
- **Real disc, third burn (0.1.2):** same machine and drive, another M-DISC BD-R DL from the same
  spindle, about 46 GB, burned at 6x with 0.1.2, which added the second read of the
  disc before writing and the in-build file check. Verify passed (reported by the author).
- **Debian 13 and Arch Linux:** in clean containers, the install script and all 106 tests pass,
  including burning an image to a file with the distro's own xorriso and verifying it. The
  0.1.2 AppImage opens its window on a real X11 display (Xvfb) on both, on Debian without the
  system's libxcb-cursor. No real drive or disc was used on either.
- **Not tested:** more than one disc at each speed, a second drive reading the first disc, Windows and macOS reading a disc, other burners, 25 GB and 100 GB discs,
  BD-RE, a real drive on Debian or Arch, a Wayland-only session. There is no way to cancel a
  burn once it starts.

Run the tests from a clone with `pip install -e ".[dev]"` and then `python -m pytest -q`. The
burn tests need xorriso; on a machine with no display, set `QT_QPA_PLATFORM=offscreen` for the
window tests.

## Licence

GPL-3.0-or-later. See [LICENSE](LICENSE). The reasoning, including the one library that needed
care (pycdlib, LGPL-2.1-only), is in [docs/LICENSING.md](docs/LICENSING.md); what it uses is in
[THIRD-PARTY.md](THIRD-PARTY.md). The names and icon are covered by
[TRADEMARKS.md](TRADEMARKS.md): forks welcome, under another name.

Phosphor Burn is written with an AI programming assistant (Claude) and says so. Contributions
are welcome: see [CONTRIBUTING.md](CONTRIBUTING.md), and sign your commits (`git commit -s`).

Decisions are written down in [docs/DECISIONS.md](docs/DECISIONS.md), the plan is in
[docs/ROADMAP.md](docs/ROADMAP.md), every test and the real-disc log in
[docs/TESTING.md](docs/TESTING.md), and changes in [CHANGELOG.md](CHANGELOG.md).
