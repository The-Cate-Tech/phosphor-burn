# Licensing: what Phosphor Burn is, what it stands on

Written for 0.0.3 on 2026-12-11; the AppImage section added for 0.1.2 on 2026-12-12. It is a careful reading of each project's own licence, done
in the open so anyone can check it. It is not legal advice: nobody involved is a lawyer.
It follows the approach in Phosphor's own `docs/LICENSING.md`.

## The decision

**Phosphor Burn is GPL-3.0-or-later.** Copyright (C) 2026 Dennis Godowsky. Every source file
says so in its first two lines. `tests/test_licences.py` fails if one doesn't.

Why:

1. **It matches its sibling.** Phosphor is GPL-3.0-or-later, and this app shares its look,
   its folder conventions and, later, its local-model tools.
2. **The libraries allow it.** Qt for Python (PySide6) is offered as LGPL-3.0-only, GPL-2.0-only
   or GPL-3.0-only, at your choice. Phosphor Burn uses it under LGPL-3.0, which a GPL-3.0
   program may do. pycdlib is LGPL-2.1-only, see below.
3. **The GPL keeps it open.** A tool that writes people's permanent archives should stay
   inspectable. Nobody can take it closed.
4. **"Or later"** lets it follow the FSF if a GPL-4 ever fixes something.

## The one that needed care: pycdlib

pycdlib is **LGPL-2.1-only**, not "or later". LGPL-3.0 and GPL-3.0 programs can't always take
a "2.1 only" library. This one can, because LGPL-2.1 section 3 says anyone may, for a given
copy of the library, choose "the ordinary GNU General Public License" instead, and the ordinary
GPL there is "version 2 of the GNU GPL, **or any later version**". So Phosphor Burn applies
that choice to its copy of pycdlib, and the combined program is GPL-3.0-or-later.

What this relies on, checked by reading the library's metadata:

- pycdlib says LGPL-2.1-only, not GPL-2.0-only (which would block it).
- It is a separate package imported at run time. Phosphor Burn does not copy its code in,
  and does not modify it.

Fallback if that reading is ever challenged: build the image with xorriso as ISO 9660 plus
Rock Ridge (decision D5). That loses UDF, so Windows and large-file support suffer, and the
app would stay Linux-only. It would take a day or two.

## The AppImage (0.1.2 onward)

An AppImage is not just Phosphor Burn: it carries copies of Python, Qt, PySide6 and pycdlib,
which is distributing them. Each licence asks for something when you do that, and here is how
each is met. The full list is in [THIRD-PARTY.md](../THIRD-PARTY.md#inside-the-appimage).

- **Qt, PySide6, shiboken6 (LGPL-3.0-only).** The LGPL-3.0 and GPL-3.0 texts ship in the
  AppImage. Qt's libraries are separate `.so` files, loaded at run time, so anyone can swap in
  their own build: `--appimage-extract`, replace them, run the extracted copy (LGPL-3.0 section
  4(d)). Nothing in Phosphor Burn stops that. The source: the release's `SOURCES.txt` points to
  the exact Qt and PySide6 version at Qt's own archive and on GitHub (GPL-3.0 section 6(d)), and
  a written offer stands behind it for three years in case those ever go away.
- **Third-party code inside Qt** (MIT, BSD, FTL, Zlib, Libpng, IJG and more). These need their
  copyright lines and licence texts. They come from Qt's own `qt_attribution.json` files at the
  same version, so they are Qt's record, not a guess.
- **pycdlib (LGPL-2.1-only).** Its `COPYING` ships, and its source package is in the release's
  sources archive. How a GPL-3.0 program may use it is explained above.
- **CPython and what is compiled into it** (PSF, Apache-2.0 for OpenSSL, MIT, BSD, Zlib and
  others). python-build-standalone records every module's licences in `PYTHON.json`, and the
  build copies the texts for exactly the modules left in the AppImage.
- **libxcb-cursor (MIT)**, added so the window opens on X11 systems that lack it, ships with
  its notice from the build machine's package.

Less inside means less to honour: the build removes what the app never loads (pip, Tk, Berkeley
DB, ncurses and libedit, Qt Quick and QML, Qt's tools, and Qt's network, SQL, printing and PDF
plugins) before it writes the notices, so their licences are not part of the bundle at all.

Every input is pinned by version and SHA-256, so the notices describe exactly what ships. The
build fails if a notice it needs is missing, and `tests/test_packaging.py` checks the pins agree
with each other and that the notice writer cannot skip a missing licence.

## The RPM, .deb, Arch package, tarball and Flatpak (0.2.0 onward)

- **RPM, .deb, Arch, tarball:** the same files as the AppImage, so the same notices, the same
  `SOURCES.txt` and the same written offer. The RPM's `License:` field names every licence inside.
- **jeepney (MIT)** joined in 0.2.0. MIT code may be part of a GPL-3.0 program; its notice ships.
- **Flatpak:** the same Python packages and notices, plus GNU xorriso, which is GPL-3.0-or-later.
  Here we do hand out a copy, so its licence and copyright files are inside, and its exact source
  is the pinned archive on ftp.gnu.org named in the manifest.
- **The store listing** (`data/*.metainfo.xml`) is CC0-1.0, because stores copy and combine listings.
  The pictures in it show only this app with made-up files (`scripts/screenshots.py`).

## What is not code

- **xorriso, udisks, util-linux** are programs the app runs, and not linked. Their
  licences are GPL-2.0-or-later (and others), compatible with running them from a GPL-3.0 app.
  See [THIRD-PARTY.md](../THIRD-PARTY.md).
- **The icon** is original to the project. **The names** are in [TRADEMARKS.md](../TRADEMARKS.md).
- **Fonts**: none shipped.

## Contributions

They come in under the same licence, signed off with the Developer Certificate of Origin
([CONTRIBUTING.md](../CONTRIBUTING.md)).

## Keeping it true

- A new dependency must pass `tests/test_licences.py` and be written up in THIRD-PARTY.md.
- A dependency that is GPL-2.0-only, proprietary, or has no licence in its metadata is refused.
- Re-read the licences before each release, and read the notices the AppImage build writes
  whenever a pinned version changes.

## Not checked

- Whether Rocky's own xorriso and udisks2 RPMs declare the same licences as Debian's. They are
  not linked, so this doesn't change the result.
- That every entry in Qt's attribution list is actually compiled into the Linux libraries. The
  list errs on the side of including a notice that isn't needed.
