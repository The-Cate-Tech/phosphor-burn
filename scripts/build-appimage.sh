#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dennis Godowsky
# Build Phosphor Burn as one AppImage: its own Python, Qt and Phosphor Burn in a single file
# that runs on x86_64 Linux without installing anything into the system.
#
#   scripts/build-appimage.sh [OUTPUT_FOLDER]      (default: dist/ in the source folder)
#
# Inside: CPython from python-build-standalone (fetched with uv), PySide6-Essentials (Qt Core,
# GUI, Widgets), pycdlib, and Phosphor Burn. Not inside: xorriso, udisks, lsblk and eject. Those
# talk to the drive, belong to the system, and every distro packages them; the app names the
# install command for the distro when one is missing (D21).
#
# Updates: the AppImage carries GitHub-release update information, and the build writes a
# .zsync file beside it. AppImageUpdate, Gear Lever and similar tools use these to download only
# the changed parts of a newer release. Nothing in the app itself checks for updates.
#
# It also writes Phosphor-Burn-VERSION-sources.tar: Phosphor Burn's source, the source packages
# of the LGPL parts inside (pycdlib, PySide6, shiboken6), and SOURCES.txt naming the version and
# source of everything else. Publish it beside the AppImage (docs/LICENSING.md).
#
# Needs: bash, curl, python3, zsyncmake (package zsync) for the update file, about 1 GB free.
# Offline or behind a proxy: PB_PYTHON_DIR=<an unpacked python-build-standalone cpython-3.12
# folder> skips uv, APPIMAGETOOL=<appimagetool binary> skips its download.
# UPDATE_INFO="" builds without update information (for a local test build).
set -euo pipefail

SRC="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
OUT="${1:-$SRC/dist}"
mkdir -p "$OUT"
OUT="$(cd "$OUT" && pwd)"  # absolute: the packing step runs inside $OUT (0.1.1's CI build failed on this)
PY="3.12"
ARCH="x86_64"
NAME="Phosphor-Burn"
TOOL_URL="https://github.com/AppImage/appimagetool/releases/download/continuous/appimagetool-x86_64.AppImage"
VERSION="$(sed -n 's/^__version__ = "\(.*\)"/\1/p' "$SRC/phosphor_burn/__init__.py")"
UPDATE_INFO="${UPDATE_INFO-gh-releases-zsync|The-Cate-Tech|phosphor-burn|latest|$NAME-*-$ARCH.AppImage.zsync}"
WORK="$(mktemp -d -t phosphor-burn-appimage.XXXXXX)"
trap 'rm -rf "$WORK"' EXIT
APPDIR="$WORK/$NAME.AppDir"

say() { printf '\033[1;32m==>\033[0m %s\n' "$*"; }

say "Phosphor Burn $VERSION: a relocatable Python $PY"
if [ -n "${PB_PYTHON_DIR:-}" ]; then
    PYSRC="$PB_PYTHON_DIR"
else
    python3 -m venv "$WORK/tools"
    "$WORK/tools/bin/pip" install --quiet uv
    UV_PYTHON_INSTALL_DIR="$WORK/pythons" UV_PYTHON_BIN_DIR="$WORK/bin" UV_CACHE_DIR="$WORK/cache" \
        "$WORK/tools/bin/uv" python install "$PY" >/dev/null
    PYSRC="$(ls -d "$WORK"/pythons/cpython-"$PY".*-linux-"$ARCH"-gnu | head -1)"
fi
mkdir -p "$APPDIR/usr"
cp -a "$PYSRC" "$APPDIR/usr/python"
PYBIN="$APPDIR/usr/python/bin/python3"
rm -f "$APPDIR/usr/python/lib/python$PY/EXTERNALLY-MANAGED"

say "Phosphor Burn and what it needs"
export PIP_ROOT_USER_ACTION=ignore PIP_DISABLE_PIP_VERSION_CHECK=1
"$PYBIN" -m pip install --quiet --no-cache-dir --upgrade pip
"$PYBIN" -m pip install --quiet --no-cache-dir "PySide6-Essentials>=6.7" "pycdlib>=1.14"
"$PYBIN" -m pip install --quiet --no-cache-dir --no-deps "$SRC"
"$PYBIN" -I -c "import PySide6.QtWidgets, pycdlib, phosphor_burn"

say "Trimming"
LIB="$APPDIR/usr/python/lib/python$PY"
rm -rf "$LIB/test" "$LIB/idlelib" "$LIB/tkinter" "$LIB/turtledemo" "$LIB/ensurepip" \
       "$APPDIR/usr/python/lib/libtcl"* "$APPDIR/usr/python/lib/libtk"* \
       "$APPDIR/usr/python/lib/tcl"* "$APPDIR/usr/python/lib/tk"* \
       "$APPDIR/usr/python/share" "$APPDIR/usr/python/include"
find "$APPDIR/usr/python" -name __pycache__ -prune -exec rm -rf {} +
rm -rf "$LIB/site-packages/PySide6/"{assistant,designer,linguist,lrelease,lupdate,qmllint,qmlformat,qmlls,qmlsc,qsb,balsam,balsamui,svgtoqml}* 2>/dev/null || true
rm -rf "$LIB/site-packages/PySide6/include" "$LIB/site-packages/PySide6/typesystems" \
       "$LIB/site-packages/PySide6/glue" "$LIB/site-packages/PySide6/scripts" 2>/dev/null || true
"$PYBIN" -I -m compileall -q -j 0 "$LIB" >/dev/null 2>&1 || true

say "libxcb-cursor for Qt's X11 window"
# Qt 6.5+ needs libxcb-cursor to open a window on X11, and some Debian and Ubuntu installs
# lack it. It is small and MIT, and goes beside Qt's libraries, where the xcb plugin looks first.
QTLIB="$LIB/site-packages/PySide6/Qt/lib"
cursor=""
for c in /usr/lib/x86_64-linux-gnu/libxcb-cursor.so.0 /usr/lib64/libxcb-cursor.so.0 \
         /usr/lib/libxcb-cursor.so.0; do
    if [ -e "$c" ]; then cursor="$c"; break; fi
done
if [ -n "$cursor" ]; then
    cp -L "$cursor" "$QTLIB/libxcb-cursor.so.0"
    mkdir -p "$APPDIR/usr/share/doc/phosphor-burn/licenses/libxcb-cursor"
    for c in /usr/share/doc/libxcb-cursor0/copyright /usr/share/licenses/xcb-util-cursor/COPYING; do
        if [ -f "$c" ]; then cp "$c" "$APPDIR/usr/share/doc/phosphor-burn/licenses/libxcb-cursor/"; break; fi
    done
    echo "bundled $cursor"
else
    echo "libxcb-cursor isn't on this build machine: the AppImage will need the system's"
fi

say "Licences, notices and the source package"
DOC="$APPDIR/usr/share/doc/phosphor-burn"
mkdir -p "$DOC"
cp "$SRC/LICENSE" "$SRC/THIRD-PARTY.md" "$SRC/TRADEMARKS.md" "$DOC/"
cp "$SRC/LICENSE" "$APPDIR/LICENSE"
SOURCES="$WORK/$NAME-$VERSION-sources"
mkdir -p "$SOURCES"
"$PYBIN" -I - "$DOC" "$SOURCES" "$VERSION" <<'PYEOF'
import importlib.metadata as md, json, shutil, sys, urllib.request
from pathlib import Path
doc, sources, version = Path(sys.argv[1]), Path(sys.argv[2]), sys.argv[3]
lines = [f"Phosphor Burn {version}: what is inside this AppImage and where its source is.",
         f"Phosphor Burn's own source: Phosphor-Burn-{version}-source.tar.gz in this archive.", ""]
for d in sorted(md.distributions(), key=lambda d: d.metadata["Name"].lower()):
    m = d.metadata
    name = m["Name"]
    lic = m.get("License-Expression") or (m.get("License") or "").split("\n")[0][:80] or \
        "; ".join(c.split("::")[-1].strip() for c in m.get_all("Classifier") or []
                  if c.startswith("License"))
    url = m.get("Home-page") or next((u.split(",", 1)[1].strip() for u in
                                      m.get_all("Project-URL") or []), "")
    lines.append(f"{name} {d.version}\n  licence: {lic}\n  source: {url}\n"
                 f"  pypi:   https://pypi.org/project/{name}/{d.version}/")
    for f in d.files or []:
        if any(k in f.name.upper() for k in ("LICEN", "COPYING", "NOTICE")):
            dest = doc / "licenses" / "python" / name / f.name
            dest.parent.mkdir(parents=True, exist_ok=True)
            try:
                shutil.copyfile(d.locate_file(f), dest)
            except OSError:
                pass
lines += ["", "Inside PySide6-Essentials: Qt 6 (LGPL-3.0). Source: https://download.qt.io/"
          "official_releases/qt/ (the version above), and PySide6's at "
          "https://download.qt.io/official_releases/QtForPython/pyside6/",
          "CPython: https://www.python.org/downloads/source/ (python-build-standalone: "
          "https://github.com/astral-sh/python-build-standalone)",
          "", "Not inside, used from the system: xorriso, udisks2, lsblk, eject.",
          "", "Written offer: THIRD-PARTY.md."]
(doc / "SOURCES.txt").write_text("\n".join(lines) + "\n")
shutil.copyfile(doc / "SOURCES.txt", sources / "SOURCES.txt")
# Source packages of the LGPL parts. PySide6's wheels have no sdist on PyPI; its source is at
# download.qt.io as listed above.
for spec in ("pycdlib",):
    try:
        ver = md.version(spec)
        info = json.load(urllib.request.urlopen(
            f"https://pypi.org/pypi/{spec}/{ver}/json", timeout=60))
        sd = next(u for u in info["urls"] if u["packagetype"] == "sdist")
        with urllib.request.urlopen(sd["url"], timeout=300) as r, \
                open(sources / sd["filename"], "wb") as out:
            shutil.copyfileobj(r, out)
        print(f"  source: {sd['filename']}")
    except Exception as exc:  # say so: the release needs it
        print(f"  WARNING: no source package for {spec}: {exc}", file=sys.stderr)
PYEOF
if git -C "$SRC" rev-parse --git-dir >/dev/null 2>&1; then
    git -C "$SRC" archive --format=tar.gz --prefix="phosphor-burn-$VERSION/" \
        -o "$SOURCES/$NAME-$VERSION-source.tar.gz" HEAD
else
    tar czf "$SOURCES/$NAME-$VERSION-source.tar.gz" -C "$(dirname "$SRC")" \
        --exclude=.venv --exclude=build --exclude=dist --exclude=__pycache__ \
        --transform "s,^$(basename "$SRC"),phosphor-burn-$VERSION," "$(basename "$SRC")"
fi

say "Launcher, menu entry and icon"
cat > "$APPDIR/AppRun" <<'EOF'
#!/bin/sh
# Phosphor Burn's own Python, isolated from anything installed on this computer (-I).
HERE="$(dirname "$(readlink -f "$0")")"
unset PYTHONHOME PYTHONPATH PYTHONSTARTUP
exec "$HERE/usr/python/bin/python3" -I -m phosphor_burn "$@"
EOF
chmod 755 "$APPDIR/AppRun"
sed -e "s|^Exec=.*|Exec=phosphor-burn|" "$SRC/data/phosphor-burn.desktop" > "$APPDIR/phosphor-burn.desktop"
grep -q '^X-AppImage-Version=' "$APPDIR/phosphor-burn.desktop" \
    || echo "X-AppImage-Version=$VERSION" >> "$APPDIR/phosphor-burn.desktop"
cp "$SRC/data/phosphor-burn-256.png" "$APPDIR/phosphor-burn.png"
ln -s phosphor-burn.png "$APPDIR/.DirIcon"

say "Packing"
if [ -n "${APPIMAGETOOL:-}" ]; then
    cp "$APPIMAGETOOL" "$WORK/appimagetool"
else
    curl -fsSL -o "$WORK/appimagetool" "$TOOL_URL"
fi
chmod 755 "$WORK/appimagetool"
mkdir -p "$OUT"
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
