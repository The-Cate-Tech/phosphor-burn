#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dennis Godowsky
set -euo pipefail
share="${XDG_DATA_HOME:-$HOME/.local/share}"
rm -rf "$share/phosphor-burn"
rm -f "$HOME/.local/bin/phosphor-burn" "$share/applications/phosphor-burn.desktop" \
      "$share/icons/hicolor/scalable/apps/phosphor-burn.svg" \
      "$share/icons/hicolor/256x256/apps/phosphor-burn.png" \
      "$share/icons/hicolor/48x48/apps/phosphor-burn.png"
gtk-update-icon-cache -f -t "$share/icons/hicolor" >/dev/null 2>&1 || true
update-desktop-database "$share/applications" >/dev/null 2>&1 || true
echo "Removed."
