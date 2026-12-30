#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dennis Godowsky
# Build the Flatpak bundle (D25). It carries the same Qt as the portable tarball, so it takes the
# licence notices that build-appimage.sh generated for it from there.
#
#   scripts/build-flatpak.sh dist/phosphor-burn-VERSION-x86_64.tar.gz [OUTPUT_FOLDER]
#
# Needs flatpak, flatpak-builder, and gdk-pixbuf's SVG loader (Debian/Ubuntu: librsvg2-common).
set -euo pipefail
SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
[ $# -ge 1 ] || { sed -n '4,9p' "$0"; exit 2; }
TARBALL="$(cd "$(dirname "$1")" && pwd)/$(basename "$1")"
OUT="${2:-$(dirname "$TARBALL")}"
mkdir -p "$OUT"
OUT="$(cd "$OUT" && pwd)"
ID="io.github.the_cate_tech.PhosphorBurn"
VERSION="$(sed -n 's/^__version__ = "\(.*\)"/\1/p' "$SRC/phosphor_burn/__init__.py")"
cd "$SRC"
mkdir -p build-notices
tar xzf "$TARBALL" -C build-notices --strip-components=5 phosphor-burn/usr/share/doc/phosphor-burn
[ -f build-notices/licenses/qt/ATTRIBUTIONS.txt ] || { echo "no Qt notices in $TARBALL" >&2; exit 1; }
flatpak remote-add --user --if-not-exists flathub https://dl.flathub.org/repo/flathub.flatpakrepo
flatpak-builder --user --install-deps-from=flathub --disable-rofiles-fuse --force-clean --repo=repo build \
    "packaging/flatpak/$ID.yml"
flatpak build-bundle --runtime-repo=https://dl.flathub.org/repo/flathub.flatpakrepo \
    repo "$OUT/Phosphor-Burn-$VERSION.flatpak" "$ID"
ls -la "$OUT/Phosphor-Burn-$VERSION.flatpak"
