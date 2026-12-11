# Licensing: what Phosphor Burn is, what it stands on

Written for 0.0.3 on 2026-12-11. It is a careful reading of each project's own licence, done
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
- Re-read the licences before each release.

## Not checked

- Whether Rocky's own xorriso and udisks2 RPMs declare the same licences as Debian's. They are
  not linked, so this doesn't change the result.
- Whether a Flatpak or AppImage bundle of Qt needs more notices. It will be looked at when
  those are built.
