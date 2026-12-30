#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dennis Godowsky
# Takes a source install off again. Your list of burned discs is kept unless you add --all.
set -euo pipefail
share="${XDG_DATA_HOME:-$HOME/.local/share}"
rm -rf "$share/phosphor-burn/venv"
if [ "${1:-}" = "--all" ]; then rm -rf "$share/phosphor-burn"; fi
rm -f "$HOME/.local/bin/phosphor-burn"
for id in io.github.the_cate_tech.PhosphorBurn phosphor-burn; do
    rm -f "$share/applications/$id.desktop" "$share"/icons/hicolor/*/apps/"$id".*
done
gtk-update-icon-cache -f -t "$share/icons/hicolor" >/dev/null 2>&1 || true
update-desktop-database "$share/applications" >/dev/null 2>&1 || true
echo "Removed."
[ -d "$share/phosphor-burn/discs" ] && echo "Kept: your disc list in $share/phosphor-burn/discs (uninstall.sh --all removes it too)."
exit 0
