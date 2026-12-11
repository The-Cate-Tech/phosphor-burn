# Third-party software

What Phosphor Burn installs, runs or draws on, under which licence, and where that was read.
Reasoning: [docs/LICENSING.md](docs/LICENSING.md). Last checked 2026-12-11.

## Python packages (installed with the app)

| package | licence | how it is used | read from |
|---|---|---|---|
| PySide6, PySide6-Essentials, PySide6-Addons, shiboken6 (Qt 6) | LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only | the window; used under LGPL-3.0 (or GPL-3.0) | package metadata, `License-Expression`, version 6.12.1 |
| pycdlib | LGPL-2.1-only | builds the UDF and ISO 9660 image | package metadata, `License` field, version 1.23.0. The wheel ships no licence file |

`PySide6` pulls in a few more PySide6 sub-packages (for example `pyside6-webengine` and
`pyside6-pdf`) with the same three-way licence. Phosphor Burn does not import them.

## Programs run as separate processes (not linked, not shipped)

| program | licence | how it is used |
|---|---|---|
| xorriso (libisoburn, libburnia) | GPL-2.0-or-later | writes the image to the disc and reads disc information. Installed from your distribution (`sudo dnf install xorriso`) |
| udisks2 (`udisksctl`) | GPL-2.0-or-later and LGPL-2.0-or-later | mounts drives for the file picker and for verifying a disc, as the normal user |
| util-linux (`lsblk`, `findmnt`) | GPL-2.0-or-later and others | lists drives and finds where a disc is mounted |

Licences for the three programs are from Debian's packaging in the build workspace
(`/usr/share/doc/xorriso/copyright` for xorriso) and from upstream's own statements, not read
again from Rocky's RPMs. They matter little here: running a program and reading its output is
not linking to it. `rpm -qi xorriso` on Rocky shows what that package declares.

## Not included

- No fonts are shipped. The window asks for Inter and falls back to whatever the system has.
- No telemetry, network access or update checks of any kind.

## Artwork

The icon (`data/phosphor-burn.svg` and the PNGs made from it) is original to this project and
is covered by the GPL like the code. The name and the icon as a mark belong to Dennis
Godowsky, see [TRADEMARKS.md](TRADEMARKS.md).
