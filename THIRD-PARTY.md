# Third-party software

What Phosphor Burn installs, runs or draws on, under which licence, and where that was read.
Reasoning: [docs/LICENSING.md](docs/LICENSING.md). Last checked 2026-12-12, f## Python packages (installed with the app)

| package | licence | how it is used | read from |
|---|---|---|---|
| PySide6-Essentials, shiboken6 (Qt 6: Core, Gui, Widgets) | LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only | the window; used under LGPL-3.0-only | package metadata `License-Expression` and the SBOMs in the wheels, version 6.12.1 |
| pycdlib | LGPL-2.1-only | builds the UDF and ISO 9660 image | package metadata and the `COPYING` file in the wheel, version 1.23.0 |

Only `PySide6-Essentials` is needed. The full `PySide6` package also installs PySide6-Addons
(WebEngine, PDF and more), which Phosphor Burn never imports; it depended on that before 0.1.2.

## Inside the AppImage

The AppImage carries its own Python and Qt. Everything in it is pinned by version and SHA-256
(`packaging/appimage-requirements.txt`, `scripts/build-appimage.sh`), and what the app never
loads is removed before packing (decision D23). The notices for what is left are generated
from each project's own records at build time and shipped in
`usr/share/doc/phosphor-burn/licenses/`, with an index in its `README.txt`.

| part | licence | notices come from |
|---|---|---|
| Phosphor Burn | GPL-3.0-or-later | `LICENSE` |
| Qt 6.12.1: QtCore, QtGui, QtWidgets, QtDBus, QtSvg, QtOpenGL, QtXcbQpa, QtWaylandClient, QtWlShellIntegration, and their plugins for X11, Wayland, themes, input methods, icons and images | LGPL-3.0-only (with GPL-3.0 text) | Qt's own `LICENSES/` folder at that version |
| third-party code inside Qt (HarfBuzz, FreeType, PCRE2, libpng, libjpeg, zlib, double-conversion, Wayland protocols and others) | MIT, BSD, FTL, Libpng, IJG, Zlib and others, one by one | Qt's `qt_attribution.json` files at that version: `qt/ATTRIBUTIONS.txt` |
| PySide6, shiboken6 6.12.1 | LGPL-3.0-only | as Qt |
| ICU (`libicu*.so`, shipped with PySide6) | Unicode-3.0 | Qt's `LICENSES/Unicode-3.0.txt` |
| libxcb-cursor (so Qt can open an X11 window on systems without it) | MIT | the build machine's package (`/usr/share/doc/libxcb-cursor0/copyright`) |
| pycdlib 1.23.0 | LGPL-2.1-only | its `COPYING` |
| CPython 3.12.16, from python-build-standalone 20261211 | PSF-2.0 | python-build-standalone's licence files and `PYTHON.json` |
| compiled into that Python: OpenSSL 3 (Apache-2.0), libffi and expat (MIT), zlib and zlib-ng (Zlib), bzip2 (bzip2-1.0.6), xz (0BSD), mpdecimal (BSD-2-Clause), libuuid (BSD-3-Clause), SQLite (public domain) | as listed | the same, for each module actually left in the AppImage |

Removed from the AppImage because nothing uses them, and their licences with them: pip, Tcl/Tk
and the X11 libraries built into Python's `tkinter`, Berkeley DB (Sleepycat), ncurses and
libedit (`readline`, `curses`), Qt Quick and QML, Qt's developer tools, and Qt's network, SQL,
printing, PDF and virtual-keyboard plugins.

**Source and the written offer.** Each release publishes `Phosphor-Burn-VERSION-sources.tar`
beside the AppImage: Phosphor Burn's source, pycdlib's source, every licence text, and
`SOURCES.txt`, which says exactly where the source of each part above is. For three years from
each release, Dennis Godowsky will provide the complete corresponding source of the LGPL parts
(Qt, PySide6, shiboken6, pycdlib) for no more than the cost of providing it, to anyone who asks
by opening an issue at https://github.com/The-Cate-Tech/phosphor-burn/issues.

ort them.

## Programs run as separate processes (not linked, not shipped)

| program | licence | how it is used |
|---|---|---|
| xorriso (libisoburn, libburnia) | GPL-2.0-or-later | writes the image to the disc and reads disc information. Installed from your distribution (`dnf`, `apt` or `pacman`) |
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
