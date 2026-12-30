#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dennis Godowsky
# Wrap the portable tarball (from build-appimage.sh) as an .rpm, a .deb and a PKGBUILD (D25). The same
# files are in each.
#
#   scripts/build-packages.sh dist/phosphor-burn-VERSION-x86_64.tar.gz [OUTPUT_FOLDER]
#
# Writes what the tools on this machine can make: the .rpm needs rpmbuild (build it on Rocky 10 so
# its name says el10), the .deb needs dpkg-deb. ONLY=rpm, deb or arch makes just that one, and fails
# if it can't.
set -euo pipefail

SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
[ $# -ge 1 ] || { sed -n '4,13p' "$0"; exit 2; }
TARBALL="$(cd "$(dirname "$1")" && pwd)/$(basename "$1")"
OUT="${2:-$(dirname "$TARBALL")}"
mkdir -p "$OUT"
OUT="$(cd "$OUT" && pwd)"
ONLY="${ONLY:-}"
ID="io.github.the_cate_tech.PhosphorBurn"
VERSION="$(sed -n 's/^__version__ = "\(.*\)"/\1/p' "$SRC/phosphor_burn/__init__.py")"
[ "$(basename "$TARBALL")" = "phosphor-burn-$VERSION-x86_64.tar.gz" ] \
    || { echo "expected phosphor-burn-$VERSION-x86_64.tar.gz, got $(basename "$TARBALL")" >&2; exit 1; }
WORK="$(mktemp -d -t phosphor-burn-pkg.XXXXXX)"
trap 'rm -rf "${WORK:?}"' EXIT
say() { printf '\033[1;32m==>\033[0m %s\n' "$*"; }
want() {  # want KIND TOOL
    if [ -n "$ONLY" ] && [ "$ONLY" != "$1" ]; then return 1; fi
    if [ -z "$2" ] || command -v "$2" >/dev/null; then return 0; fi
    if [ -n "$ONLY" ]; then echo "$2 is missing, so the $1 can't be made" >&2; exit 1; fi
    echo "skipped the $1: $2 is not on this machine"
    return 1
}

tar xzf "$TARBALL" -C "$WORK"
TREE="$WORK/phosphor-burn"
[ -x "$TREE/phosphor-burn" ] || { echo "the tarball has no phosphor-burn/phosphor-burn launcher" >&2; exit 1; }

if want rpm rpmbuild; then
    say "rpm"
    # Every library the bundle needs from the system, worked out from the files themselves.
    "$SRC/scripts/check-libs.sh" "$TREE" > "$WORK/libs"
    if grep -E '^(text relocations|executable stack)' "$WORK/libs"; then exit 1; fi
    # Left out: libc's own parts, and GTK, used only by a theme plugin that is skipped without it.
    awk '/^lib/ {print $1}' "$WORK/libs" \
        | grep -Ev '^lib(c|m|dl|rt|pthread|util|crypt|resolv)\.so|^lib(gtk-3|gdk-3|pango|pangocairo|cairo|gdk_pixbuf|atk|gobject|gio|harfbuzz)' \
        | sed 's/.*/Requires:       &()(64bit)/' > "$WORK/requires"
    sed -e "/^@REQUIRES@/r $WORK/requires" -e '/^@REQUIRES@/d' "$SRC/packaging/rpm/phosphor-burn.spec" > "$WORK/phosphor-burn.spec"
    rpmbuild -bb --quiet --define "_topdir $WORK/rpm" --define "pb_version $VERSION" \
        --define "pb_tree $TREE" --define "pb_src $SRC" "$WORK/phosphor-burn.spec"
    cp "$WORK"/rpm/RPMS/x86_64/*.rpm "$OUT/"
fi

if want deb dpkg-deb; then
    say "deb"
    ROOT="$WORK/deb"
    LIB="$ROOT/usr/lib/phosphor-burn"
    mkdir -p "$ROOT/DEBIAN" "$LIB" "$ROOT/usr/bin" "$ROOT/usr/share/doc/phosphor-burn"
    "$SRC/scripts/install-data.sh" "$ROOT/usr/share" "$TREE/usr/share/icons/hicolor"
    tar cf - -C "$TREE" --exclude="./$ID.desktop" --exclude="./$ID.png" --exclude=./usr/share/icons \
        --exclude=./usr/share/applications --exclude=./usr/share/metainfo . | tar xf - -C "$LIB"
    printf '#!/bin/sh\nexport PHOSPHOR_PACKAGE=deb\nexec /usr/lib/phosphor-burn/phosphor-burn "$@"\n' > "$ROOT/usr/bin/phosphor-burn"
    chmod 755 "$ROOT/usr/bin/phosphor-burn"
    {
        echo "Format: https://www.debian.org/doc/packaging-manuals/copyright-format/1.0/"
        echo "Upstream-Name: Phosphor Burn"
        echo "Source: https://github.com/The-Cate-Tech/phosphor-burn"
        echo
        echo "Files: *"
        echo "Copyright: 2026 Dennis Godowsky"
        echo "License: GPL-3.0-or-later"
        echo " Bundled components and their licences: /usr/lib/phosphor-burn/usr/share/doc/phosphor-burn/"
        echo " The full GPL-3.0 text: /usr/share/common-licenses/GPL-3"
    } > "$ROOT/usr/share/doc/phosphor-burn/copyright"
    size="$(du -sk --exclude=DEBIAN "$ROOT" | cut -f1)"
    sed -e "s/@VERSION@/$VERSION/" -e "s/@SIZE@/$size/" "$SRC/packaging/deb/control.in" > "$ROOT/DEBIAN/control"
    dpkg-deb --build --root-owner-group -Zxz "$ROOT" "$OUT/phosphor-burn_${VERSION}_amd64.deb" >/dev/null
fi

if want arch ""; then
    say "PKGBUILD (Arch: phosphor-burn-bin)"
    sha="$(sha256sum "$TARBALL" | cut -d' ' -f1)"
    sed -e "s/@VERSION@/$VERSION/" -e "s/@SHA256@/$sha/" "$SRC/packaging/arch/PKGBUILD.in" > "$OUT/PKGBUILD"
fi
say "Done:"
ls -la "$OUT"
