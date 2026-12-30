# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dennis Godowsky
"""`phosphor-burn` opens the window; `phosphor-burn FILE...` opens it with those files on the disc
list; `phosphor-burn info|plan|build|burn|verify|discs` is the CLI.

From an AppImage, `--add-to-app-grid` and `--remove-from-app-grid` add or remove its menu entry
and icon for this user (D24)."""

from __future__ import annotations

import os
import sys


CLI = {"info", "plan", "build", "burn", "verify", "discs", "-h", "--help", "--version"}
GUI_FLAGS = ("--look", "--test-mode", "--add")


def opens_window(argv: list[str]) -> bool:
    """No arguments, a window option, or files to put on the disc: another app's "Send to Phosphor
    Burn", or "Open with" in a file manager. A command's name always means the command."""
    if not argv:
        return True
    first = argv[0]
    if first in CLI:
        return False
    return first.split("=", 1)[0] in GUI_FLAGS or first.startswith(("/", "~", "./", "../", "file://")) \
        or os.path.exists(first)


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
    if argv[:1] == ["--selftest"]:
        from .selftest import run as selftest
        return selftest()
    if argv[:1] == ["--tool-schema"]:
        import json

        from .core.bus import TOOLS
        print(json.dumps(TOOLS, indent=2))
        return 0
    if opens_window(argv):
        from .ui.app import run
        return run(argv)
    from .cli import main as cli_main
    return cli_main(argv)


if __name__ == "__main__":
    raise SystemExit(main())
