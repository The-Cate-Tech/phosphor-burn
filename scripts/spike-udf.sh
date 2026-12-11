#!/usr/bin/env bash
# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dennis Godowsky
# Decision D5 spike: can this machine build a UDF image holding a file over 4 GiB?
# Writes only to a temp folder. Touches no disc. Needs about 10 GiB free in /tmp.

set -u
work=$(mktemp -d /tmp/pburn-spike.XXXXXX)
trap 'sudo umount "$work/mnt" 2>/dev/null; rm -rf "$work"' EXIT
mkdir -p "$work/src" "$work/mnt"

echo "hello" > "$work/src/small.txt"
truncate -s 4400M "$work/src/big.bin"
want=$(stat -c %s "$work/src/big.bin")

echo "== tools"
for t in xorriso mkudffs genisoimage udfinfo; do
  if command -v "$t" >/dev/null 2>&1; then echo "have    $t"; else echo "missing $t"; fi
done

check_image() {
  local img=$1 name=$2
  if sudo mount -o loop,ro -t udf "$img" "$work/mnt" 2>"$work/err"; then
    got=$(stat -c %s "$work/mnt/big.bin" 2>/dev/null || echo none)
    if [ "$got" = "$want" ]; then echo "PASS $name: big.bin is $got bytes through UDF"
    else echo "FAIL $name: big.bin is $got, wanted $want"; fi
    ls "$work/mnt"
    sudo umount "$work/mnt"
  else
    echo "FAIL $name: could not mount as UDF"; cat "$work/err"
  fi
}

echo "== path A: genisoimage -udf"
if command -v genisoimage >/dev/null 2>&1; then
  if genisoimage -r -J -udf -allow-limited-size -V SPIKE_A -o "$work/a.img" "$work/src" 2>"$work/err"; then
    ls -lh "$work/a.img"
    check_image "$work/a.img" "genisoimage"
  else
    echo "FAIL genisoimage build"; tail -5 "$work/err"
  fi
else
  echo "skipped"
fi

echo "== path B: mkudffs"
if command -v mkudffs >/dev/null 2>&1; then
  truncate -s 4800M "$work/b.img"
  if mkudffs --media-type=hd --udfrev=2.01 --lvid=SPIKE_B "$work/b.img" 2>"$work/err"; then
    sudo mount -o loop -t udf "$work/b.img" "$work/mnt" \
      && sudo cp "$work/src/small.txt" "$work/src/big.bin" "$work/mnt/" \
      && sudo umount "$work/mnt"
    check_image "$work/b.img" "mkudffs"
  else
    echo "FAIL mkudffs build"; tail -5 "$work/err"
  fi
else
  echo "skipped"
fi

echo "== path C: pycdlib (pure Python, no system UDF tool)"
if python3 -m venv "$work/venv" 2>"$work/err" && "$work/venv/bin/pip" install -q pycdlib 2>>"$work/err"; then
  "$work/venv/bin/python" -I - "$work/src" "$work/c.img" <<'PY'
import os, sys, pycdlib
src, out = sys.argv[1], sys.argv[2]
iso = pycdlib.PyCdlib()
iso.new(interchange_level=4, udf="2.60", vol_ident="SPIKE_C")
handles = []
for name in sorted(os.listdir(src)):
    path = os.path.join(src, name)
    fh = open(path, "rb")
    handles.append(fh)
    iso.add_fp(fh, os.path.getsize(path), "/" + name.upper() + ";1", udf_path="/" + name)
iso.write(out)
iso.close()
for fh in handles:
    fh.close()
PY
  if [ -f "$work/c.img" ]; then
    ls -lh "$work/c.img"
    check_image "$work/c.img" "pycdlib"
  else
    echo "FAIL pycdlib build"
  fi
else
  echo "FAIL could not create venv or install pycdlib"; tail -5 "$work/err"
fi

echo "== done"
