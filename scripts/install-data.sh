#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dennis Godowsky
# The menu entry, store listing and icons, the same in every package:
#   scripts/install-data.sh SHARE_FOLDER ICON_FOLDER
# ICON_FOLDER is the hicolor folder that build-appimage.sh drew.
set -euo pipefail
[ $# -eq 2 ] || { echo "usage: scripts/install-data.sh SHARE_FOLDER ICON_FOLDER" >&2; exit 2; }
SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
ID="io.github.the_cate_tech.PhosphorBurn"
install -Dm644 "$SRC/data/$ID.desktop" "$1/applications/$ID.desktop"
install -Dm644 "$SRC/data/$ID.metainfo.xml" "$1/metainfo/$ID.metainfo.xml"
( cd "$2" && find . -name "$ID.*" -type f ) | while read -r f; do
    install -Dm644 "$2/$f" "$1/icons/hicolor/$f"
done
