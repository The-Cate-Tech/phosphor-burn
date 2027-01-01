# Phosphor Burn

Drag, drop and burn data to Blu-ray and M-DISC on Linux. By [Cate-Tech](https://github.com/The-Cate-Tech).

![Phosphor Burn window: file browser on the left, the disc on the right, a fill meter below](docs/images/window.png)

*The window with sample files. The disc size and the fill meter come from the disc in the drive.*

Linux has had no simple, maintained burner for Blu-ray data discs: K3b isn't packaged for
RHEL 10 and Brasero is abandoned. Phosphor Burn is a small two-pane app that does one job:
pick files, see how much of the disc they take, press Burn, and check the result.

**Status: 0.2.0, in real use by its author.** 50 GB M-DISCs have been burned successfully at every
speed setting on Rocky Linux 10.3 (ASUS BW-16D1X-U), at least once each and several times at 6x. The
very first disc had one unreadable file; the cause was never proven ([decision D18](docs/DECISIONS.md)).
The new parts of 0.2.0 were tested on virtual machines and image files, not yet on a real burn. No
other burner, and no Windows or macOS computer, has been tried ([what is tested](#what-is-tested)).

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
- **Protects a running burn.** It asks the computer not to sleep, and if the window crashes or a
  terminal closes, the burn carries on by itself. Before writing starts, *Cancel* stops the job.
- **My discs.** Which disc is that file on, and when did it last pass a check? A list you can search
  with no disc in the drive. It never leaves your computer. Older discs join it when you verify them.
- **Disc images.** Save the disc as an `.iso` to burn later or more than once, and burn image files.
- **Takes files from other apps.** `phosphor-burn FILE...` opens with those files on the list. With a
  switch that is off by default, a local model in Phosphor can suggest files; it can never burn.
  See [how it connects](docs/CONNECTIONS.md).
- **Looks like Phosphor.** `modern` and `crt` looks, with the same colours.
- **Command line** for scripts, with `--json`.
- **Test mode.** `phosphor-burn --test-mode` runs the whole thing against a file, so you can
  try it without a disc.

Data discs only for now. Playable Blu-ray video and disc spanning are on the
[roadmap](docs/ROADMAP.md).

## Install

Everything is on the [releases page](https://github.com/The-Cate-Tech/phosphor-burn/releases), with a
`SHA256SUMS` to check downloads against. All of it is for 64-bit Intel or AMD.

| Your system | Download | Install it with |
|---|---|---|
| Rocky, RHEL, Alma 10, Fedora | `phosphor-burn-0.2.0-1.el10.x86_64.rpm` | `sudo dnf install ./phosphor-burn-0.2.0-1.el10.x86_64.rpm` |
| Debian 13, Ubuntu 24.04 | `phosphor-burn_0.2.0_amd64.deb` | `sudo apt install ./phosphor-burn_0.2.0_amd64.deb` |
| Arch | `PKGBUILD` | `makepkg -si`, in the folder with the file |
| Any, one file | `Phosphor-Burn-0.2.0-x86_64.AppImage` | make it executable and run it |
| Any, Flatpak | `Phosphor-Burn-0.2.0.flatpak` | `flatpak install --user ./Phosphor-Burn-0.2.0.flatpak` |
| Any, as a folder | `phosphor-burn-0.2.0-x86_64.tar.gz` | unpack it, run `phosphor-burn/phosphor-burn` |

The RPM, .deb and Arch package bring in xorriso, which does the writing. The Flatpak has its own. The
AppImage and the folder need it from your distro:

- Rocky, RHEL, Fedora: `sudo dnf install xorriso`
- Debian, Ubuntu: `sudo apt install xorriso`
- Arch: `sudo pacman -S libisoburn`

**About the Flatpak's sandbox:** a disc burner needs your files and the drive, and Flatpak can only
allow all devices or none. So it is allowed all your files and all devices, and the sandbox protects
little. It has no network access. If you can use the RPM or .deb, do.

**The AppImage's icon:** run straight from a download, it shows an **Add to app grid** button. One
click puts it in your app grid, for your account only; `--remove-from-app-grid` takes it out again.
Do that before you switch to the RPM, or the old entry hides the new one.

**Updates:** *More* > *Check for updates*. In the RPM it asks your system's `dnf` for a newer version
and opens GNOME Software if there is one. In the others it says how to update. Phosphor Burn has no
network code of its own and never checks by itself.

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
`bash scripts/uninstall.sh`. Your list of discs is kept unless you add `--all`.

Flathub is planned but not soon: see [decision D20](docs/DECISIONS.md).

## Use

Open Phosphor Burn from the app grid, or run `phosphor-burn`.

1. Drag files or folders from the left onto the disc on the right (or right-click, Add to disc).
2. Put a **blank** disc in the drive. The app notices it and the size follows the disc. The bar
   above the meter says what to do if anything is in the way.
3. Set a label if you want one (letters, digits, `_` and `-`).
4. Press **Burn** and confirm. The disc ejects when it is done.
5. Put the disc back in and press **Verify disc**. The result is kept in *More* > *My discs*.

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
```
phosphor-burn discs holiday
```

`info`, `plan`, `build`, `verify` and `discs` never write a disc. `burn` refuses to run unless you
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
- **Some things can't go on a disc:** symlinks, files you may not read, names that are too long (over
  253 letters, or 126 in most non-Western scripts), and names with a backslash or control characters.
  They are listed in the question before the burn.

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

The full record, with the by-hand checklist, is in [docs/TESTING.md](docs/TESTING.md).

- **171 automated tests**, on GitHub for every push, and `phosphor-burn --selftest` in every package,
  also with the network cut off.
- **Real discs, by the author:** Verbatim M-DISC BD-R DL 50 GB in an ASUS BW-16D1X-U on Rocky Linux
  10.3. Every speed setting has worked at least once, 6x several times. One early disc had one bad file.
- **Virtual machines** with a virtual disc drive: Rocky Linux 10.3 with SELinux enforcing, Debian 13
  and Arch. Reading, mounting, verifying, ejecting and staying awake all passed. A virtual drive
  can't burn, so nothing was burned there.
- **Clean containers:** the packages install and work on Rocky 10, the RHEL 10 base image, Alma 10,
  Fedora 45, Debian 13, Ubuntu 24.04 and Arch.
- **Not tested:** a real burn with 0.2.0, other burners, a second drive reading the discs, 25 GB,
  100 GB and rewritable discs, Windows or macOS reading a disc, a full RHEL desktop, and a burner on
  Debian or Arch.

## AI assistance

Written with AI assistance (Claude, by Anthropic). Dennis Godowsky decides what it does and answers for it. Details: [AI-POLICY.md](AI-POLICY.md).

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
