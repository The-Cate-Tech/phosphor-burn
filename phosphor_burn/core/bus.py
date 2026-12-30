# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dennis Godowsky
"""The Phosphor bus: lets Phosphor (or any local model that calls tools) ask about discs and suggest
what to burn. Off until switched on in the window (D27).

It is the suite's bus: one JSON object per line over a socket file, not a network connection, that
only your own account can open (0600). See docs/BUS.md.

The fence (D4). Nothing here can start, confirm or prepare a burn, and there is no tool that does.
A proposal opens a question in the window, and saying yes only puts the files in the disc list.
Paths are resolved first and must be in your home folder or on a mounted drive, and anything that
looks like a key or a password file is refused outright.
"""

from __future__ import annotations

import json
import os
import socket
import stat
import threading
from collections.abc import Callable
from pathlib import Path

from .. import APP_ID, __version__
from . import catalog
from .media import PRESETS, Media
from .project import ProjectError, estimate_image_bytes, looks_secret, scan_path, Scan

MAX_REQUEST = 1024 * 1024
MAX_CLIENTS = 4
MAX_PATHS = 200


def _tool(name: str, description: str, props: dict, required: list[str]) -> dict:
    return {"type": "function", "function": {"name": name, "description": description, "parameters": {
        "type": "object", "properties": props, "required": required}}}


_PATHS = {"type": "array", "items": {"type": "string"}, "description": "Full paths of files or folders"}
TOOLS = [
    _tool("drive_info", "What disc is in the drive: its type, whether it is blank, and the room on it. "
          "This is what the window last saw; the drive is not touched.", {}, []),
    _tool("check_fit", "Whether files and folders fit on the disc in the drive, or on a disc of a named size.",
          {"paths": _PATHS, "disc": {"type": "string", "enum": sorted(PRESETS),
                                     "description": "Leave out to use the disc in the drive"}}, ["paths"]),
    _tool("find_on_discs", "Which burned disc a file is on. Searches the local disc list by words in the name.",
          {"query": {"type": "string"}}, ["query"]),
    _tool("propose_disc", "Suggest files for the next disc. The person sees the list and the reason and "
          "decides. Yes only adds them to the disc list; it does not burn. You can never start a burn.",
          {"paths": _PATHS, "reason": {"type": "string", "description": "One sentence, shown to the person"}},
          ["paths"]),
]


class BusError(Exception):
    pass


def socket_path() -> Path | None:
    """The Flatpak can only share the folder Flatpak made for it."""
    base = os.environ.get("XDG_RUNTIME_DIR")
    if not base or not os.path.isdir(base):
        return None
    folder = Path(base)
    if os.environ.get("FLATPAK_ID"):
        folder = folder / "app" / APP_ID
        if not folder.is_dir():
            return None
    return folder / "phosphor-burn.sock"


def fence(raw: object, home: Path | None = None) -> Path:
    """The real path behind what was asked for, or a refusal."""
    if not isinstance(raw, str) or not raw.startswith("/") or "\x00" in raw:
        raise BusError("each path must be a full path, starting with /")
    try:
        real = Path(raw).resolve(strict=True)
    except (OSError, RuntimeError) as exc:
        raise BusError(f"{raw} does not exist or can't be opened") from exc
    home = (home or Path.home()).resolve()
    if real == home:
        raise BusError("your whole home folder can't be suggested; name folders inside it")
    roots = [home, *(Path(r) for r in ("/run/media", "/media", "/mnt"))]
    if not any(real != r and real.is_relative_to(r) for r in roots):
        raise BusError(f"{raw} is outside your home folder and your drives")
    if any(looks_secret(part, True) for part in real.parts) or looks_secret(real.name, False):
        raise BusError(f"{raw} looks like keys or passwords, so it can only be added by hand")
    return real


class Bus:
    """media() returns what the window last read. propose(paths, reason) asks the person, from this
    thread, and returns "added", "dismissed" or why it could not ask."""

    def __init__(self, media: Callable[[], Media], propose: Callable[[list[str], str], str]) -> None:
        self._media, self._propose = media, propose
        self._sock: socket.socket | None = None
        self._path: Path | None = None
        self._slots = threading.BoundedSemaphore(MAX_CLIENTS)

    @property
    def running(self) -> bool:
        return self._sock is not None

    def start(self) -> str:
        """"" when it is listening, or the reason it isn't."""
        if self.running:
            return ""
        path = socket_path()
        if path is None:
            return "this session has no private folder for it (XDG_RUNTIME_DIR)"
        try:
            if os.path.lexists(path):
                if not stat.S_ISSOCK(path.lstat().st_mode):
                    return f"something else is using {path}"
                with socket.socket(socket.AF_UNIX, socket.SOCK_STREAM) as probe:
                    probe.settimeout(0.5)
                    try:
                        probe.connect(str(path))
                        return "another Phosphor Burn window already has it"
                    except OSError:
                        path.unlink()  # left behind by a crash
            sock = socket.socket(socket.AF_UNIX, socket.SOCK_STREAM)
            old = os.umask(0o177)
            try:
                sock.bind(str(path))
            finally:
                os.umask(old)
            sock.listen(MAX_CLIENTS)
        except OSError as exc:
            return exc.strerror or str(exc)
        self._sock, self._path = sock, path
        threading.Thread(target=self._accept, args=(sock,), daemon=True).start()
        return ""

    def stop(self) -> None:
        sock, path, self._sock, self._path = self._sock, self._path, None, None
        if sock is None or path is None:
            return
        try:
            sock.shutdown(socket.SHUT_RDWR)  # wakes the thread waiting in accept()
        except OSError:
            pass
        sock.close()
        path.unlink(missing_ok=True)

    def handle(self, request: object) -> dict:
        """One request in, one reply out. Never raises."""
        rid = request.get("id") if isinstance(request, dict) else None
        if not isinstance(rid, (str, int, type(None))):
            rid = None
        try:
            if not isinstance(request, dict):
                raise BusError("send one JSON object per line")
            args = request.get("args") or {}
            if not isinstance(args, dict):
                raise BusError("args must be an object")
            return {"id": rid, "ok": True, "result": self._do(request.get("tool"), args)}
        except (BusError, ProjectError) as exc:
            return {"id": rid, "ok": False, "error": str(exc)}
        except Exception as exc:
            return {"id": rid, "ok": False, "error": f"that did not work ({exc.__class__.__name__})"}

    def _do(self, tool: object, args: dict) -> dict:
        if tool == "drive_info":
            m = self._media()
            return {"text": m.describe(), "media_type": m.media_type, "status": m.status,
                    "write_once": m.write_once, "capacity_bytes": m.capacity_bytes}
        if tool == "check_fit":
            total = Scan()
            for p in self._paths(args):
                total += scan_path(p)
            need = estimate_image_bytes(total)
            name = args.get("disc")
            if name is not None and name not in PRESETS:
                raise BusError("disc must be one of: " + ", ".join(sorted(PRESETS)))
            m = self._media()
            cap = PRESETS[name] * 2048 if name else (m.capacity_bytes if m.is_blank else 0)
            if not cap:
                raise BusError("there is no blank disc in the drive; name a disc size instead")
            return {"files": total.files, "needs_bytes": need, "capacity_bytes": cap, "fits": need <= cap,
                    "left_out": len(total.skipped), "look_like_secrets": len(total.secrets)}
        if tool == "find_on_discs":
            q = args.get("query")
            if not isinstance(q, str) or not q.strip():
                raise BusError("query must be some words to look for")
            return {"discs": [{"label": d.label, "burned": d.burned, "last_check": d.last_check, "files": hits[:20]}
                              for d, hits in catalog.search(q)[:20]]}
        if tool == "propose_disc":
            paths = [str(p) for p in self._paths(args)]
            reason = args.get("reason")
            reason = " ".join(reason.split())[:300] if isinstance(reason, str) else ""
            return {"answer": self._propose(paths, reason), "burned": False}
        if tool in ("ping", "version"):
            return {"version": __version__}
        raise BusError("unknown tool. The tools are: " + ", ".join(t["function"]["name"] for t in TOOLS))

    @staticmethod
    def _paths(args: dict) -> list[Path]:
        paths = args.get("paths")
        if not isinstance(paths, list) or not 0 < len(paths) <= MAX_PATHS:
            raise BusError(f"paths must be a list of 1 to {MAX_PATHS} full paths")
        return [fence(p) for p in paths]

    def _accept(self, sock: socket.socket) -> None:
        while True:
            try:
                conn, _ = sock.accept()
            except OSError:
                return
            if not self._slots.acquire(blocking=False):
                conn.close()
                continue
            threading.Thread(target=self._serve, args=(conn,), daemon=True).start()

    def _serve(self, conn: socket.socket) -> None:
        try:
            with conn:
                conn.settimeout(60)
                buf = b""
                while chunk := conn.recv(65536):
                    buf += chunk
                    while b"\n" in buf:
                        line, buf = buf.split(b"\n", 1)
                        if not line.strip():
                            continue
                        try:
                            request = json.loads(line)
                        except (ValueError, RecursionError):
                            request = None
                        conn.sendall(json.dumps(self.handle(request)).encode() + b"\n")
                    if len(buf) > MAX_REQUEST:
                        return
        except OSError:
            pass
        finally:
            self._slots.release()
