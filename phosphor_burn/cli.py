# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dennis Godowsky
"""Command line for scripts and, later, a local model's tools (D4).

Everything that only reads (info, plan, verify) is free to run. `burn` writes a disc that
cannot be changed afterwards, so it needs the long flag below, typed on purpose.
"""

from __future__ import annotations

import argparse
import contextlib
import json
import signal
import sys
from pathlib import Path

from . import __version__
from .core import catalog, keep_awake
from .core import (PRESETS, BurnError, DiscProject, ImageError, MediaError, ProjectError,
                   VerifyError, build_image, burn_image, check_fits, check_space, detect,
                   estimate_image_bytes, hash_project, look, verify_device, verify_image, verify_tree)
from .core.util import fmt_bytes

CONFIRM_FLAG = "--yes-burn-this-disc"


def _emit(args, data: dict, text: str) -> None:
    print(json.dumps(data, indent=2) if args.json else text)


def _progress(args):
    if args.json or not sys.stderr.isatty():
        return lambda s, d, t: None
    last = {"pct": -1}

    def cb(stage: str, done: int, total: int) -> None:
        pct = int(done * 100 / total) if total else 100
        if pct != last["pct"]:
            last["pct"] = pct
            end = "\n" if pct >= 100 else "\r"
            print(f"{stage:>7} {pct:3d}%", end=end, file=sys.stderr, flush=True)
    return cb


def _project(paths: list[str], label: str) -> DiscProject:
    p = DiscProject(label)
    for path in paths:
        p.add(path)
    return p


def cmd_info(args) -> int:
    m = look(args.device)
    _emit(args, {"device": m.device, "drive": m.drive, "media_type": m.media_type,
                 "status": m.status, "capacity_bytes": m.capacity_bytes, "product": m.product},
          m.describe())
    return 0


def cmd_plan(args) -> int:
    p = _project(args.paths, args.label)
    sc = p.scan()
    est = estimate_image_bytes(sc)
    if args.preset:
        cap, source = PRESETS[args.preset] * 2048, args.preset
    else:
        m = look(args.device)
        cap, source = m.capacity_bytes, m.describe()
    fits = 0 < est <= cap
    _emit(args, {"files": sc.files, "folders": sc.dirs, "data_bytes": sc.bytes,
                 "image_estimate_bytes": est, "capacity_bytes": cap, "capacity_from": source,
                 "fits": fits, "skipped": sc.skipped, "looks_secret": sc.secrets},
          f"{sc.files} files, {sc.dirs} folders, {fmt_bytes(sc.bytes)} of data\n"
          f"image about {fmt_bytes(est)} of {fmt_bytes(cap)} ({source}): "
          f"{'fits' if fits else 'DOES NOT FIT'}"
          + "".join(f"\nskipped: {s}" for s in sc.skipped)
          + "".join(f"\nlooks secret (a disc is permanent and NOT encrypted): {s}"
                    for s in sc.secrets))
    return 0 if fits else 1


def cmd_build(args) -> int:
    p = _project(args.paths, args.label)
    out = Path(args.output).expanduser().absolute()
    if not out.parent.is_dir():
        raise ImageError(f"the folder {out.parent} does not exist")
    check_space(out.parent, estimate_image_bytes(p.scan()))
    cb = _progress(args)
    info = build_image(p, out, hashes=hash_project(p, cb), progress=cb)
    _emit(args, {"image": str(info.path), "bytes": info.bytes, "files": info.files},
          f"wrote {info.path} ({fmt_bytes(info.bytes)}, {info.files} files)")
    return 0


def cmd_burn(args) -> int:
    if not args.yes_burn_this_disc:
        print(f"refusing: a burn cannot be undone. Add {CONFIRM_FLAG} to go ahead.",
              file=sys.stderr)
        return 3
    if not args.device.startswith("stdio:"):
        check_fits(args.image, detect(args.device))
    # From here the disc is being written. Ctrl+C or a closed terminal must not stop that half-way.
    def not_now(_sig, _frame) -> None:
        with contextlib.suppress(OSError):
            print("\nThe burn keeps going: stopping now would ruin the disc.", file=sys.stderr, flush=True)
    old = {s: signal.signal(s, not_now) for s in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP)}
    try:
        with keep_awake("Burning a disc") as awake:
            if not awake and not args.device.startswith("stdio:"):
                print("note: the system would not promise to stay awake. Keep it from sleeping.", file=sys.stderr)
            note = burn_image(args.image, args.device, confirmed=True, eject=not args.no_eject,
                              speed=args.speed, progress=_progress(args))
    finally:
        for s, h in old.items():
            signal.signal(s, h)
    _emit(args, {"burned": str(args.image), "device": args.device, "note": note},
          f"burned {args.image}" + (f"\n{note}" if note else ""))
    return 0


def cmd_discs(args) -> int:
    found = catalog.search(" ".join(args.words))
    lines = []
    for d, hits in found:
        lines.append(f"{d.label or '(no label)'}  burned {d.burned or 'elsewhere'}  {d.media}  "
                     f"{len(d.files)} files  {d.last_check}")
        lines += [f"    {h}" for h in hits]
    _emit(args, {"discs": [{"id": d.id, "label": d.label, "burned": d.burned, "media": d.media, "files": len(d.files),
                            "last_check": d.last_check, "matches": hits} for d, hits in found]},
          "\n".join(lines) or "no discs found")
    return 0


def cmd_verify(args) -> int:
    t = args.target
    cb = _progress(args)
    if t.startswith("/dev/"):
        res = verify_device(t, cb)
    elif Path(t).is_dir():
        res = verify_tree(t, cb)
    else:
        res = verify_image(t, cb)
    if t.startswith("/dev/") and res.disc_id:
        with contextlib.suppress(OSError, ValueError):
            catalog.record_check(res.disc_id, res.ok, res.bad, res.label, res.files)
    _emit(args, {"ok": res.ok, "checked": res.checked, "bad": res.bad, "fstype": res.fstype},
          res.summary())
    return 0 if res.ok else 2


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="phosphor-burn",
                                 description="Burn data to Blu-ray and M-DISC. No arguments opens the window.")
    ap.add_argument("--version", action="version", version=f"phosphor-burn {__version__}")
    sub = ap.add_subparsers(dest="cmd")

    def common(sp, device=True):
        sp.add_argument("--json", action="store_true", help="machine-readable output")
        if device:
            sp.add_argument("--device", default="/dev/sr0")

    sp = sub.add_parser("info", help="show the drive and the disc in it")
    common(sp)
    sp.set_defaults(fn=cmd_info)

    sp = sub.add_parser("plan", help="will these files fit on the disc?")
    common(sp)
    sp.add_argument("paths", nargs="+")
    sp.add_argument("--label", default="ARCHIVE_01")
    sp.add_argument("--preset", choices=sorted(PRESETS), help="use a named size instead of the drive")
    sp.set_defaults(fn=cmd_plan)

    sp = sub.add_parser("build", help="build the disc image file, burn nothing")
    common(sp, device=False)
    sp.add_argument("paths", nargs="+")
    sp.add_argument("-o", "--output", required=True)
    sp.add_argument("--label", default="ARCHIVE_01")
    sp.set_defaults(fn=cmd_build)

    sp = sub.add_parser("burn", help="write an image to a blank disc (cannot be undone)")
    common(sp)
    sp.add_argument("image")
    sp.add_argument(CONFIRM_FLAG, dest="yes_burn_this_disc", action="store_true")
    sp.add_argument("--no-eject", action="store_true")
    sp.add_argument("--speed", default="auto",
                    help="auto, or Blu-ray speed such as 4b (the drive may treat it as a hint)")
    sp.set_defaults(fn=cmd_burn)

    sp = sub.add_parser("verify", help="check a disc, mounted folder or image against SHA256SUMS")
    common(sp, device=False)
    sp.add_argument("target", help="/dev/sr0, a folder, or an image file")
    sp.set_defaults(fn=cmd_verify)

    sp = sub.add_parser("discs", help="search the list of discs you burned or checked")
    common(sp, device=False)
    sp.add_argument("words", nargs="*", help="words in a file name or label; none lists every disc")
    sp.set_defaults(fn=cmd_discs)
    return ap


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if not getattr(args, "fn", None):
        build_parser().print_help()
        return 0
    try:
        return args.fn(args)
    except (MediaError, ProjectError, ImageError, BurnError, VerifyError, OSError) as exc:
        if isinstance(exc, OSError) and exc.filename:
            exc = OSError(f"{exc.filename}: {exc.strerror}")
        if getattr(args, "json", False):
            print(json.dumps({"error": str(exc)}))
        else:
            print(f"error: {exc}", file=sys.stderr)
        return 1
    except KeyboardInterrupt:
        print("\nstopped. Nothing was burned.", file=sys.stderr)
        return 130
