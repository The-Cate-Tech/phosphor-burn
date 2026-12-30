# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dennis Godowsky
"""Asking the desktop's own services for three things, over D-Bus, never as root (D27, D29):

- keep_awake(): the computer must not go to sleep in the middle of a burn. logind holds a "do not
  sleep" lock for as long as this program keeps it open, and lets go by itself if it dies.
- udisks_mount() and udisks_unmount(): for the Flatpak, which has no udisksctl.

jeepney (MIT, pure Python) speaks D-Bus. Nothing here opens a network connection.
"""

from __future__ import annotations

import contextlib
import fcntl
import os
import re
from collections.abc import Iterator

CDROMEJECT = 0x5309  # linux/cdrom.h
CDROM_DRIVE_STATUS = 0x5326
TRAY = {1: "empty", 2: "open", 3: "loading", 4: "disc"}


class HostError(Exception):
    pass


def _call(address, method: str, signature: str, body: tuple, timeout: float, fds: bool = False):
    """One call on the system bus. Returns (connection, reply body); the caller closes it."""
    try:
        from jeepney import MessageType, new_method_call
        from jeepney.io.blocking import open_dbus_connection
    except ImportError as exc:
        raise HostError("the jeepney module is missing") from exc
    try:
        conn = open_dbus_connection(bus="SYSTEM", enable_fds=fds)
    except Exception as exc:  # no bus here (a container), refused, no address
        raise HostError(f"the system bus did not answer ({exc})") from exc
    try:
        reply = conn.send_and_get_reply(new_method_call(address, method, signature, body), timeout=timeout)
    except Exception as exc:
        conn.close()
        raise HostError(str(exc) or exc.__class__.__name__) from exc
    if reply.header.message_type is MessageType.error:
        conn.close()
        raise HostError(str(reply.body[0]) if reply.body else "refused")
    return conn, reply.body


@contextlib.contextmanager
def keep_awake(why: str) -> Iterator[bool]:
    """No sleep, idle suspend or lid suspend while this is open. Yields False if the system would
    not promise that (no logind, or no permission): the caller says so, and the burn goes on."""
    held = []
    conns = []
    try:
        from jeepney import DBusAddress
        addr = DBusAddress("/org/freedesktop/login1", "org.freedesktop.login1",
                           "org.freedesktop.login1.Manager")
        # Asked for one by one: a system may allow some of them and not others.
        for what in ("sleep", "idle", "shutdown"):
            try:
                conn, body = _call(addr, "Inhibit", "ssss", (what, "Phosphor Burn", why, "block"),
                                   10, fds=True)
            except HostError:
                continue
            conns.append(conn)
            held.append((what, body[0]))
    except ImportError:
        pass
    try:
        yield any(what == "sleep" for what, _fd in held)
    finally:
        for _what, fd in held:
            with contextlib.suppress(Exception):
                fd.close()
        for conn in conns:
            with contextlib.suppress(Exception):
                conn.close()


def _object_path(device: str) -> str:
    """/dev/sr0 -> the name udisks gives it. Anything but letters and digits is _xx in hex."""
    name = os.path.basename(os.path.realpath(device))
    safe = re.sub(rb"[^A-Za-z0-9]", lambda m: b"_%02x" % m.group(0)[0], name.encode()).decode()
    return "/org/freedesktop/UDisks2/block_devices/" + safe


def _filesystem(device: str, method: str, timeout: float) -> tuple:
    try:
        from jeepney import DBusAddress
    except ImportError as exc:
        raise HostError("the jeepney module is missing") from exc
    addr = DBusAddress(_object_path(device), "org.freedesktop.UDisks2",
                       "org.freedesktop.UDisks2.Filesystem")
    conn, body = _call(addr, method, "a{sv}", ({},), timeout)
    conn.close()
    return body


def udisks_mount(device: str) -> str:
    try:
        return _filesystem(device, "Mount", 120)[0]
    except HostError as exc:
        m = re.search(r"already mounted at [`'\"]?(.+?)[`'\"]?\.?$", str(exc))
        if m:
            return m.group(1)
        if "No such interface" in str(exc) or "doesn't exist" in str(exc) or "No such object" in str(exc):
            raise HostError("there is no readable disc in the drive") from exc
        raise


def udisks_drives() -> list[dict]:
    """Every filesystem udisks knows, in the shape lsblk -J gives. For the Flatpak, where lsblk can see
    the drives but not what is on them."""
    try:
        from jeepney import DBusAddress
    except ImportError as exc:
        raise HostError("the jeepney module is missing") from exc
    addr = DBusAddress("/org/freedesktop/UDisks2", "org.freedesktop.UDisks2",
                       "org.freedesktop.DBus.ObjectManager")
    conn, body = _call(addr, "GetManagedObjects", "", (), 30)
    conn.close()
    return parse_objects(body[0])


def parse_objects(objects: dict) -> list[dict]:
    out = []
    for ifaces in objects.values():
        block = ifaces.get("org.freedesktop.UDisks2.Block")
        fs = ifaces.get("org.freedesktop.UDisks2.Filesystem")
        if not block or not fs:
            continue

        def get(props: dict, key: str, default):
            return props.get(key, ("", default))[1]
        dev = _path(get(block, "PreferredDevice", b"") or get(block, "Device", b""))
        out.append({"path": dev, "name": dev.rpartition("/")[2], "label": get(block, "IdLabel", ""),
                    "fstype": get(block, "IdType", ""), "size": get(block, "Size", 0),
                    "mountpoints": [_path(m) for m in get(fs, "MountPoints", [])],
                    "type": "rom" if re.match(r"/dev/sr[0-9]", dev) else
                            "loop" if dev.startswith("/dev/loop") else "part"})
    return out


def _path(raw) -> str:
    """udisks sends paths as bytes with a NUL at the end."""
    return os.fsdecode(bytes(raw)).rstrip("\0")


def udisks_unmount(device: str) -> None:
    _filesystem(device, "Unmount", 30)


def tray(device: str) -> str:
    """"empty", "open", "loading" or "disc", asked of the kernel, which moves nothing. "" when it can't
    say. xorriso can't be asked this: it pulls an open tray shut to look (D26)."""
    try:
        fd = os.open(device, os.O_RDONLY | os.O_NONBLOCK)
    except OSError:
        return ""
    try:
        return TRAY.get(fcntl.ioctl(fd, CDROM_DRIVE_STATUS, 0), "")
    except OSError:
        return ""
    finally:
        os.close(fd)


def open_tray(device: str) -> None:
    """The kernel's own eject, for a system without the eject program."""
    try:
        fd = os.open(device, os.O_RDONLY | os.O_NONBLOCK)
    except OSError as exc:
        raise HostError(f"{device}: {exc.strerror}") from exc
    try:
        fcntl.ioctl(fd, CDROMEJECT)
    except OSError as exc:
        raise HostError(f"{device}: {exc.strerror}") from exc
    finally:
        os.close(fd)
