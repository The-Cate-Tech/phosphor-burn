#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dennis Godowsky
# Build Phosphor Burn as one AppImage, and the same files as a portable tarball: its own Python, Qt
# and Phosphor Burn, for x86_64 Linux with glibc 2.34 or newer, without installing anything. The
# .rpm, .deb and Arch package are made from that tarball by scripts/build-packages.sh (D25).
#
#   scripts/build-appimage.sh [OUTPUT_FOLDER]      (default: dist/ in the source folder)
#
# Everything that goes in is pinned and checked (D23):
#   CPython        python-build-standalone release PBS_RELEASE below, by SHA-256
#   PySide6, shiboken6, pycdlib, jeepney   packaging/appimage-requirements.txt, by SHA-256 (pip --require-hashes)
#   Qt's notices   Qt's own source at QT_VERSION, which must match the PySide6 that was installed
# Not inside: xorriso, udisks, lsblk and eject. Those talk to the drive, belong to the system,
# and every distro packages them (D21).
#
# Then it removes what the app never loads (scripts/appimage_trim.py), writes the licence
# notices for exactly what is left (scripts/appimage_notices.py, which fails the build if one is
# missing), and starts the app to prove the trimmed copy still works.
#
# Updates: the AppImage carries GitHub-release update information and the build writes a .zsync
# file beside it, for AppImageUpdate and similar tools. The app itself never checks for updates.
#
# It also writes Phosphor-Burn-VERSION-sources.tar: Phosphor Burn's source, pycdlib's source,
# and SOURCES.txt saying exactly where the source of everything else is. Publish it beside the
# AppImage.
#
# Needs: bash, curl, git, python3, tar with zstd, readelf (binutils), zsyncmake (zsync), ~2 GB.
# Offline: PB_PYTHON_ARCHIVE and PB_PYTHON_FULL_ARCHIVE (the two python-build-standalone files),
# QT_SRC_DIR (a folder holding qtbase/ and qtsvg/ checkouts), APPIMAGETOOL (the tool), and a
# pip that can reach the wheels. UPDATE_INFO="" builds without update information.
set -euo pipefail

SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
OUT="${1:-$SRC/dist}"
mkdir -p "$OUT"
OUT="$(cd "$OUT" && pwd)"  # absolute: the packing step runs inside $OUT (0.1.1's CI build failed on this)

PY="3.12"
PY_FULL="3.12.16"
PBS_RELEASE="20261211"
PBS_SHA_INSTALL="cd959f38722c05b785b263c2514ef9fae32ee0f216de415986e673d6af73dda7"
PBS_SHA_FULL="92d5f5b5020b6e55685ed5893cd5d8701ee948a4da940cfaac7f9532214dd861"
QT_VERSION="6.12.1"
ARCH="x86_64"
NAME="Phosphor-Burn"
ID="io.github.the_cate_tech.PhosphorBurn"
PBS_URL="https://github.com/astral-sh/python-build-standalone/releases/download/$PBS_RELEASE"
PBS_BASE="cpython-$PY_FULL+$PBS_RELEASE-$ARCH-unknown-linux-gnu"
TOOL_URL="https://github.com/AppImage/appimagetool/releases/download/continuous/appimagetool-x86_64.AppImage"
VERSION="$(sed -n 's/^__version__ = "\(.*\)"/\1/p' "$SRC/phosphor_burn/__init__.py")"
UPDATE_INFO="${UPDATE_INFO-gh-releases-zsync|The-Cate-Tech|phosphor-burn|latest|$NAME-*-$ARCH.AppImage.zsync}"
WORK="$(mktemp -d -t phosphor-burn-appimage.XXXXXX)"
trap 'rm -rf "$WORK"' EXIT
APPDIR="$WORK/$NAME.AppDir"

say() { printf '\033[1;32m==>\033[0m %s\n' "$*"; }
fetch() {  # fetch URL FILE SHA256: download unless given, then check the hash
    local url="$1" file="$2" sha="$3"
    [ -f "$file" ] || curl -fsSL --retry 3 -o "$file" "$url"
    echo "$sha  $file" | sha256sum -c --quiet - || { echo "checksum mismatch: $url" >&2; exit 1; }
}

say "Phosphor Burn $VERSION: CPython $PY_FULL (python-build-standalone $PBS_RELEASE)"
PA="${PB_PYTHON_ARCHIVE:-$WORK/python.tar.gz}"
PF="${PB_PYTHON_FULL_ARCHIVE:-$WORK/python-full.tar.zst}"
fetch "$PBS_URL/${PBS_BASE//+/%2B}-install_only.tar.gz" "$PA" "$PBS_SHA_INSTALL"
fetch "$PBS_URL/${PBS_BASE//+/%2B}-pgo%2Blto-full.tar.zst" "$PF" "$PBS_SHA_FULL"
mkdir -p "$APPDIR/usr" "$WORK/pbs"
tar xzf "$PA" -C "$APPDIR/usr"                                   # -> usr/python
tar --zstd -xf "$PF" -C "$WORK/pbs" python/PYTHON.json python/licenses   # notices only
PYBIN="$APPDIR/usr/python/bin/python3"
rm -f "$APPDIR/usr/python/lib/python$PY/EXTERNALLY-MANAGED"
"$PYBIN" -I -c "import sys; assert sys.version.startswith('$PY_FULL'), sys.version"

say "PySide6, pycdlib, jeepney and Phosphor Burn (pinned, hash-checked)"
export PIP_ROOT_USER_ACTION=ignore PIP_DISABLE_PIP_VERSION_CHECK=1
"$PYBIN" -I -m pip install --quiet --no-cache-dir --only-binary=:all: --require-hashes \
    -r "$SRC/packaging/appimage-requirements.txt"
"$PYBIN" -I -m pip install --quiet --no-cache-dir --no-deps --no-build-isolation "$SRC" 2>/dev/null \
    || "$PYBIN" -I -m pip install --quiet --no-cache-dir --no-deps "$SRC"
got_qt="$("$PYBIN" -I -c 'from PySide6.QtCore import qVersion; print(qVersion())')"
[ "$got_qt" = "$QT_VERSION" ] || { echo "PySide6 brought Qt $got_qt, QT_VERSION says $QT_VERSION" >&2; exit 1; }

say "libxcb-cursor for Qt's X11 window"
# Qt needs libxcb-cursor to open a window on X11. Some Debian and Ubuntu installs lack it and the
# PySide6 wheel does not ship it, so it goes beside Qt's libraries with its MIT notice.
QTLIB="$APPDIR/usr/python/lib/python$PY/site-packages/PySide6/Qt/lib"
cursor="" cursor_lic=""
for c in /usr/lib/x86_64-linux-gnu/libxcb-cursor.so.0 /usr/lib64/libxcb-cursor.so.0 /usr/lib/libxcb-cursor.so.0; do
    if [ -e "$c" ]; then cursor="$c"; break; fi
done
for c in /usr/share/doc/libxcb-cursor0/copyright /usr/share/licenses/xcb-util-cursor/COPYING \
         /usr/share/licenses/xcb-util-cursor/LICENSE /usr/share/doc/xcb-util-cursor/COPYING; do
    if [ -f "$c" ]; then cursor_lic="$c"; break; fi
done
if [ -n "$cursor" ]; then
    [ -n "$cursor_lic" ] || { echo "found $cursor but not its licence file" >&2; exit 1; }
    cp -L "$cursor" "$QTLIB/libxcb-cursor.so.0"
    echo "bundled $cursor"
elif [ -n "${REQUIRE_XCB_CURSOR:-}" ]; then
    echo "libxcb-cursor is not on this build machine (REQUIRE_XCB_CURSOR is set)" >&2; exit 1
else
    echo "WARNING: libxcb-cursor is not on this build machine; the AppImage will need the system's" >&2
fi

say "Removing what the app never loads"
python3 "$SRC/scripts/appimage_trim.py" "$APPDIR"
find "$APPDIR/usr/python" -name __pycache__ -prune -exec rm -rf {} +
# unchecked-hash: the files are read-only once installed, so Python must never want to redo these.
"$PYBIN" -I -m compileall -q -j 0 --invalidation-mode unchecked-hash -s "$APPDIR/usr" -p /phosphor-burn \
    "$APPDIR/usr/python/lib/python$PY" >/dev/null 2>&1 || true

say "Qt's attributions at $QT_VERSION"
QTS="${QT_SRC_DIR:-$WORK/qt}"
for mod in qtbase qtsvg; do
    if [ ! -d "$QTS/$mod" ]; then
        git clone -q --depth 1 --branch "v$QT_VERSION" --filter=blob:none --sparse \
            "https://github.com/qt/$mod.git" "$QTS/$mod" 2>/dev/null
        git -C "$QTS/$mod" sparse-checkout set --no-cone '**/qt_attribution.json' \
            '**/3rdparty/**/LICENSE*' '**/3rdparty/**/COPYING*' '**/3rdparty/**/*LICENSE*' '/LICENSES/'
    fi
done

say "Licences and notices"
DOC="$APPDIR/usr/share/doc/phosphor-burn"
mkdir -p "$DOC"
cp "$SRC/LICENSE" "$SRC/THIRD-PARTY.md" "$SRC/TRADEMARKS.md" "$DOC/"
cp "$SRC/LICENSE" "$APPDIR/LICENSE"
if [ -n "$cursor" ]; then
    mkdir -p "$DOC/licenses/libxcb-cursor"
    cp "$cursor_lic" "$DOC/licenses/libxcb-cursor/$(basename "$cursor_lic")"
fi
PBS_RELEASE="$PBS_RELEASE" python3 "$SRC/scripts/appimage_notices.py" "$APPDIR" "$DOC" "$WORK/pbs/python" "$QTS/qtbase" "$QTS/qtsvg"

SOURCES="$WORK/$NAME-$VERSION-sources"
mkdir -p "$SOURCES"
cat > "$DOC/SOURCES.txt" <<EOF
Phosphor Burn $VERSION: where the source of everything in this AppImage, RPM, .deb,
Arch package and tarball is.

Phosphor Burn (GPL-3.0-or-later)
  Phosphor-Burn-$VERSION-source.tar.gz in Phosphor-Burn-$VERSION-sources.tar, published with
  it at https://github.com/The-Cate-Tech/phosphor-burn/releases/tag/v$VERSION
  and in git at https://github.com/The-Cate-Tech/phosphor-burn (tag v$VERSION)

pycdlib 1.23.0 (LGPL-2.1-only)
  pycdlib-1.23.0.tar.gz in the same sources archive, and https://pypi.org/project/pycdlib/1.23.0/

jeepney 0.9.0 (MIT)
  https://pypi.org/project/jeepney/0.9.0/

Qt $QT_VERSION (LGPL-3.0-only): the qtbase and qtsvg modules
  https://download.qt.io/archive/qt/${QT_VERSION%.*}/$QT_VERSION/submodules/
  https://github.com/qt/qtbase/tree/v$QT_VERSION  and  https://github.com/qt/qtsvg/tree/v$QT_VERSION

Qt for Python $QT_VERSION: PySide6 and shiboken6 (LGPL-3.0-only)
  https://download.qt.io/official_releases/QtForPython/pyside6/
  https://code.qt.io/cgit/pyside/pyside-setup.git/tag/?h=v$QT_VERSION

ICU (Unicode-3.0), shipped inside the PySide6 wheel
  https://github.com/unicode-org/icu/releases

CPython $PY_FULL and the libraries compiled into it (OpenSSL, libffi, expat, zlib, bzip2, xz,
SQLite, mpdecimal, libuuid): python-build-standalone release $PBS_RELEASE
  https://github.com/astral-sh/python-build-standalone/releases/tag/$PBS_RELEASE
  (each library's version and source are listed in that release's PYTHON.json)

Written offer: for three years from the date of this release, Dennis Godowsky will provide the
complete corresponding source code of the LGPL parts above (Qt, PySide6, shiboken6, pycdlib),
for no more than the cost of providing it, to anyone who asks by opening an issue at
https://github.com/The-Cate-Tech/phosphor-burn/issues

Not inside, used from the system: xorriso, udisks2, util-linux (lsblk, findmnt, eject).
EOF
cp "$DOC/SOURCES.txt" "$SOURCES/SOURCES.txt"
cp -r "$DOC/licenses" "$SOURCES/licenses"
fetch "https://files.pythonhosted.org/packages/11/60/dabeabf9dd3f04f4db5cf2d3929a54de64fedbe8ca83eae29909ec83c1cd/pycdlib-1.23.0.tar.gz" \
    "$SOURCES/pycdlib-1.23.0.tar.gz" "b187faacc92b0f49af14c49a9bdd039f3195b9e79269850f0f990547e0a38c79"
if git -C "$SRC" rev-parse --git-dir >/dev/null 2>&1; then
    git -C "$SRC" archive --format=tar.gz --prefix="phosphor-burn-$VERSION/" \
        -o "$SOURCES/$NAME-$VERSION-source.tar.gz" HEAD
else
    tar czf "$SOURCES/$NAME-$VERSION-source.tar.gz" -C "$(dirname "$SRC")" \
        --exclude=.venv --exclude=build --exclude=dist --exclude=__pycache__ \
        --transform "s,^$(basename "$SRC"),phosphor-burn-$VERSION," "$(basename "$SRC")"
fi
# Nothing in the AppImage installs packages, so pip must not be in it.
[ ! -d "$APPDIR/usr/python/lib/python$PY/site-packages/pip" ] || { echo "pip was not removed" >&2; exit 1; }

say "Launcher, menu entry and icon"
cat > "$APPDIR/AppRun" <<'EOF'
#!/bin/sh
# Phosphor Burn's own Python, isolated from anything installed on this computer (-I).
HERE="$(dirname "$(readlink -f "$0")")"
unset PYTHONHOME PYTHONPATH PYTHONSTARTUP
exec "$HERE/usr/python/bin/python3" -I -m phosphor_burn "$@"
EOF
chmod 755 "$APPDIR/AppRun"
cp "$SRC/data/$ID.desktop" "$APPDIR/$ID.desktop"
echo "X-AppImage-Version=$VERSION" >> "$APPDIR/$ID.desktop"
cp "$SRC/data/phosphor-burn-256.png" "$APPDIR/$ID.png"
ln -s "$ID.png" "$APPDIR/.DirIcon"
# The full icon set and menu entry inside the AppImage, where AppImage managers (Gear Lever,
# AppImageLauncher) look for them. The in-between sizes are drawn from the SVG by the AppImage's
# own Qt, so every size is the same design (D24).
HI="$APPDIR/usr/share/icons/hicolor"
mkdir -p "$HI/scalable/apps" "$APPDIR/usr/share/applications"
cp "$SRC/data/phosphor-burn.svg" "$HI/scalable/apps/$ID.svg"
install -Dm644 "$SRC/data/$ID.metainfo.xml" "$APPDIR/usr/share/metainfo/$ID.metainfo.xml"
cp "$APPDIR/$ID.desktop" "$APPDIR/usr/share/applications/$ID.desktop"
QT_QPA_PLATFORM=offscreen "$APPDIR/usr/python/bin/python3" -I - "$SRC/data" "$HI" "$ID" <<'PYEOF' 2>&1 | grep -v "^QStandardPaths"
import shutil, sys
from pathlib import Path
from PySide6.QtCore import Qt
from PySide6.QtGui import QGuiApplication, QImage, QPainter
from PySide6.QtGui import QIcon
app = QGuiApplication(sys.argv[:1])
data, hi = Path(sys.argv[1]), Path(sys.argv[2])
icon = QIcon(str(data / "phosphor-burn.svg"))
assert not icon.isNull(), "the SVG icon could not be read"
for n in (16, 22, 24, 32, 48, 64, 128, 256, 512):
    out = hi / f"{n}x{n}" / "apps" / f"{sys.argv[3]}.png"
    out.parent.mkdir(parents=True, exist_ok=True)
    if n in (48, 256) and (data / f"phosphor-burn-{n}.png").is_file():
        shutil.copyfile(data / f"phosphor-burn-{n}.png", out)  # the hand-made sizes
        continue
    img = QImage(n, n, QImage.Format.Format_ARGB32_Premultiplied)
    img.fill(Qt.GlobalColor.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform)
    icon.paint(p, 0, 0, n, n)
    p.end()
    assert img.save(str(out)), out
print("icons: " + " ".join(sorted(d.name for d in hi.iterdir())))
PYEOF

say "Does the trimmed copy still work?"
"$APPDIR/AppRun" --version
"$APPDIR/AppRun" --selftest

say "Portable tarball"
PORT="$WORK/port/phosphor-burn"
mkdir -p "$PORT"
tar cf - -C "$APPDIR" --exclude=./.DirIcon --exclude=./AppRun . | tar xf - -C "$PORT"
# The folder's launcher says which package it is in, so "Check for updates" gives the right answer.
sed 's|^exec |export PHOSPHOR_PACKAGE="${PHOSPHOR_PACKAGE:-tarball}"\nexec |' "$APPDIR/AppRun" > "$PORT/phosphor-burn"
chmod 755 "$PORT/phosphor-burn"
tar czf "$OUT/phosphor-burn-$VERSION-$ARCH.tar.gz" --owner=0 --group=0 -C "$WORK/port" phosphor-burn

say "Packing"
if [ -n "${APPIMAGETOOL:-}" ]; then
    cp "$APPIMAGETOOL" "$WORK/appimagetool"
else
    curl -fsSL --retry 3 -o "$WORK/appimagetool" "$TOOL_URL"
fi
chmod 755 "$WORK/appimagetool"
TARGET="$OUT/$NAME-$VERSION-$ARCH.AppImage"
UPD=()
if [ -n "$UPDATE_INFO" ]; then
    command -v zsyncmake >/dev/null || { echo "zsyncmake is missing (package zsync); or set UPDATE_INFO=\"\"" >&2; exit 1; }
    UPD=(-u "$UPDATE_INFO")
fi
( cd "$OUT" && APPIMAGE_EXTRACT_AND_RUN=1 ARCH="$ARCH" "$WORK/appimagetool" --no-appstream \
    "${UPD[@]}" --comp zstd "$APPDIR" "$TARGET" )
tar cf "$OUT/$NAME-$VERSION-sources.tar" -C "$WORK" "$NAME-$VERSION-sources"
say "Done: $TARGET ($(du -h "$TARGET" | cut -f1))"
echo "    chmod +x $(basename "$TARGET") && ./$(basename "$TARGET")"
