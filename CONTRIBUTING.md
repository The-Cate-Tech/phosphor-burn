# Contributing to Phosphor Burn

## Licence of what you send

Phosphor Burn is GPL-3.0-or-later. Anything you contribute comes in under the same
licence. Add the two-line header to any new source file:

```
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dennis Godowsky
```

## Sign off your commits (DCO)

Each commit carries a `Signed-off-by:` line (`git commit -s`). It means you agree to the
Developer Certificate of Origin: you wrote the change, or have the right to submit it under
the project's licence.

## Dependencies

Only code with a licence compatible with GPL-3.0 (MIT, BSD, ISC, Apache-2.0, MPL-2.0,
LGPL-2.1 or 3.0, GPL-3.0). `tests/test_licences.py` checks every installed dependency. Add each
new one to [THIRD-PARTY.md](THIRD-PARTY.md) and [docs/LICENSING.md](docs/LICENSING.md), with
where you read its licence. GPL-2.0-only code is refused: it can't join a GPL-3.0 program.

### The AppImage's pins

What goes into the AppImage is pinned in `packaging/appimage-requirements.txt` (with hashes) and
at the top of `scripts/build-appimage.sh` (Python and Qt). To update one: change the version and
its SHA-256 together, keep `QT_VERSION` equal to the PySide6 version, build, and read the notices
the build writes in `usr/share/doc/phosphor-burn/licenses/` before tagging (decision D23).

## AI-assisted work

This project is written with an AI programming assistant, and says so. If you use one,
say so in the commit with an `Assisted-by:` line, and make sure you understand and have
tested what you send. You answer for it, not the tool.

## Burning code needs extra care

A burn cannot be undone. Any change that touches the burn path must be tested against an
image file (`stdio:` target) and then against a BD-RE disc before it is tested on anything
else. Never test on M-DISC.

## Before you send it

```
python -m pytest -q
```

Add a line to [CHANGELOG.md](CHANGELOG.md) under "Unreleased", and an entry to
[docs/DECISIONS.md](docs/DECISIONS.md) if you chose between real alternatives.

## The name

Forks are welcome under the GPL. A fork you distribute needs its own name and icon
([TRADEMARKS.md](TRADEMARKS.md)).

AI-assisted work is welcome when it says so: see [AI-POLICY.md](AI-POLICY.md).
