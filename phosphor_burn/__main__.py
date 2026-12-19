# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dennis Godowsky
"""`phosphor-burn` opens the window; `phosphor-burn info|plan|build|burn|verify` is the CLI.

From an AppImage, `--add-to-app-grid` and `--remove-from-app-grid` add or remove its menu entry
and icon for this user (D24)."""

from __future__ import annotations

import sys


def main(argv: list[str] | None = None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv[:1] in (["--add-to-app-grid"], ["--remove-from-app-grid"]):
        from . import desktop
        try:
            if argv[0] == "--add-to-app-grid":
                print(f"added: {desktop.install()}")
            else:
                print("removed" if desktop.remove() else "no app-grid entry made by the AppImage")
        except OSError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 1
        return 0
    if not argv or argv[0] in ("--look", "--test-mode"):
        from .ui.app import run
        return run(argv)
    from .cli import main as cli_main
    return cli_main(argv)


if __name__ == "__main__":
    raise SystemExit(main())
