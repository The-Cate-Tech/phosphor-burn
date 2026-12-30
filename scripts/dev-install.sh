#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dennis Godowsky
# Installs Phosphor Burn for the current user. No root needed except for xorriso itself.
# Run from the project folder:  bash scripts/dev-install.sh
set -euo pipefail

here="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
share="${XDG_DATA_HOME:-$HOME/.local/share}"
venv="$share/phosphor-burn/venv"
bin="$HOME/.local/bin"
id="io.github.the_cate_tech.PhosphorBurn"

# The install command for this system's package manager (Rocky/Fedora, Debian/Ubuntu, Arch).
need() {
    if command -v dnf >/dev/null; then echo "sudo dnf install $1"
    elif command -v apt-get >/dev/null; then echo "sudo apt install $2"
    elif command -v pacman >/dev/null; then echo "sudo pacman -S $3"
    else echo "install $1 with your package manager"; fi
}

if ! command -v xorriso >/dev/null; then
    echo "xorriso is missing. Install it with:  $(need xorriso xorriso libisoburn)" >&2
    exit 1
fi
command -v python3 >/dev/null || { echo "python3 is missing. Install it with:  $(need python3 python3 python)" >&2; exit 1; }
python3 -c 'import sys; sys.exit(sys.version_info < (3, 11))' || { echo "Python 3.11 or newer is needed" >&2; exit 1; }
python3 -c 'import venv, ensurepip' 2>/dev/null || {
    echo "Python's venv module is missing. Install it with:  $(need python3 python3-venv python)" >&2; exit 1; }

python3 -m venv "$venv"
"$venv/bin/pip" install --quiet --upgrade pip
"$venv/bin/pip" install --quiet --upgrade "$here"

mkdir -p "$bin"
ln -sf "$venv/bin/phosphor-burn" "$bin/phosphor-burn"

mkdir -p "$share/icons/hicolor/scalable/apps" "$share/icons/hicolor/256x256/apps" \
         "$share/icons/hicolor/48x48/apps" "$share/applications"
cp "$here/data/phosphor-burn.svg" "$share/icons/hicolor/scalable/apps/$id.svg"
cp "$here/data/phosphor-burn-256.png" "$share/icons/hicolor/256x256/apps/$id.png"
cp "$here/data/phosphor-burn-48.png" "$share/icons/hicolor/48x48/apps/$id.png"
sed "s|^Exec=.*|Exec=\"$bin/phosphor-burn\" %F|" "$here/data/$id.desktop" > "$share/applications/$id.desktop"
# 0.1.x used other names; without this there would be two entries.
rm -f "$share/applications/phosphor-burn.desktop" "$share"/icons/hicolor/*/apps/phosphor-burn.*

gtk-update-icon-cache -f -t "$share/icons/hicolor" >/dev/null 2>&1 || true
update-desktop-database "$share/applications" >/dev/null 2>&1 || true

echo "Installed. Open Phosphor Burn from the app grid, or run:  phosphor-burn"
echo "Safe practice run that writes a file instead of a disc:  phosphor-burn --test-mode"
