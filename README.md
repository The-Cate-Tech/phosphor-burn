# Phosphor Burn

Drag, drop and burn data to Blu-ray and M-DISC on Linux. By [Cate-Tech](https://github.com/The-Cate-Tech).

![Phosphor Burn window: file browser on the left, the disc on the right, a fill meter below](docs/images/window.png)

*The window with sample files. The disc size and the fill meter come from the disc in the drive.*

Linux has had no simple, maintained burner for Blu-ray data discs: K3b isn't packaged for
RHEL 10 and Brasero is abandoned. Phosphor Burn is a small two-pane app that does one job:
pick files, see how much of the disc they take, press Burn, and check the result.

**Status: early (0.0.3).** It has burned and verified a disc on its author's machine (Rocky
Linux 10.3, ASUS BW-16D1X-U, 50 GB BD-R DL). Windows readability, other drives and other
distributions are untested. See [what is tested](#what-is-tested).

## What it does

- **Two panes.** Your files on the left, with a Places list of every drive (mounted or not),
  a path bar, Back and Up. The disc on the right. Drag across, double-click, or right-click and
  choose Add to disc.
- **Fill meter.** Shows how much of the disc the burn will use, measured against the exact size
  the drive reports for the inserted disc. Green below 75%, amber to 92%, red above, and the
  Burn button stays off if it won't fit.
- **UDF discs.** The disc is UDF 2.60 with ISO 9660 and Rock Ridge beside it, so Linux reads it
  and Windows should. Files over 4 GiB (model files, video) work.
- **Checksums on the disc.** A `SHA256SUMS` file goes on every disc. After the burn, *Verify
  disc* reads every file back and compares.
- **Looks like Phosphor.** `modern` and `crt` looks, with the same colours.
- **Command line** for scripts, with `--json`.
- **Test mode.** `phosphor-burn --test-mode` runs the whole thing against a file, so you can
  try it without a disc.

Data discs only for now. Playable Blu-ray video, menus and chatting with a local model to
drive the app are on the [roadmap](docs/ROADMAP.md).

## Install

Needs Python 3.11 or newer and xorriso. Built and tested on Rocky Linux 10.3 with GNOME.

```
sudo dnf install xorriso
```
```
git clone https://github.com/The-Cate-Tech/phosphor-burn.git
```
```
cd phosphor-burn && bash scripts/dev-install.sh
```

This makes a private environment in `~/.local/share/phosphor-burn`, puts `phosphor-burn` in
`~/.local/bin`, and adds an app-grid launcher with its icon. It needs no root. Remove it with
`bash scripts/uninstall.sh`.

An AppImage is planned.

## Use

Open Phosphor Burn from the app grid, or run `phosphor-burn`.

1. Put a **blank** disc in the drive and click **Check disc**. The size follows the disc.
2. Add files or folders.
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

- 56 automated tests: parsing the drive's output, dependency licences, image building (including a file over 4 GiB
  and 600 files with a small open-file limit), burning to a file, verifying, the command line,
  and the window.
- **Real disc:** burned and read back with matching checksums on Rocky Linux 10.3, kernel
  6.12, ASUS BW-16D1X-U (firmware A105), 50 GB BD-R DL, read as UDF.
- **Not tested:** Windows and macOS reading the disc, other burners, 25 GB and 100 GB discs,
  BD-RE, other distributions, Wayland-versus-X11 differences, cancelling a burn.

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
[docs/ROADMAP.md](docs/ROADMAP.md), and changes in [CHANGELOG.md](CHANGELOG.md).
