# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dennis Godowsky
import json

import pytest

from phosphor_burn.core import PlacesError, list_places, mount_device
from phosphor_burn.core.places import parse_lsblk

LSBLK = json.dumps({"blockdevices": [
    {"name": "nvme0n1", "path": "/dev/nvme0n1", "label": None, "fstype": None, "size": 1000204886016,
     "mountpoints": [None], "type": "disk", "rm": False, "hotplug": False, "children": [
        {"name": "nvme0n1p1", "path": "/dev/nvme0n1p1", "label": None, "fstype": "vfat", "size": 629145600,
         "mountpoints": ["/boot/efi"], "type": "part", "rm": False, "hotplug": False},
        {"name": "nvme0n1p2", "path": "/dev/nvme0n1p2", "label": None, "fstype": "xfs", "size": 1073741824,
         "mountpoints": ["/boot"], "type": "part", "rm": False, "hotplug": False},
        {"name": "nvme0n1p3", "path": "/dev/nvme0n1p3", "label": None, "fstype": "LVM2_member",
         "size": 900000000000, "mountpoints": [None], "type": "part", "rm": False, "hotplug": False,
         "children": [
            {"name": "rl-root", "path": "/dev/mapper/rl-root", "label": None, "fstype": "xfs",
             "size": 800000000000, "mountpoints": ["/"], "type": "lvm", "rm": False, "hotplug": False},
            {"name": "rl-swap", "path": "/dev/mapper/rl-swap", "label": None, "fstype": "swap",
             "size": 16000000000, "mountpoints": ["[SWAP]"], "type": "lvm", "rm": False, "hotplug": False}]}]},
    {"name": "sda", "path": "/dev/sda", "label": None, "fstype": None, "size": 4000787030016,
     "mountpoints": [None], "type": "disk", "rm": False, "hotplug": False, "children": [
        {"name": "sda1", "path": "/dev/sda1", "label": "LLMs", "fstype": "ext4", "size": 4000000000000,
         "mountpoints": [None], "type": "part", "rm": False, "hotplug": False}]},
    {"name": "sdb", "path": "/dev/sdb", "label": "static_storage", "fstype": "xfs", "size": 8001563222016,
     "mountpoints": ["/mnt/static_storage"], "type": "disk", "rm": False, "hotplug": False},
    {"name": "sdc", "path": "/dev/sdc", "label": None, "fstype": "crypto_LUKS", "size": 500000000000,
     "mountpoints": [None], "type": "disk", "rm": False, "hotplug": True},
    {"name": "sr0", "path": "/dev/sr0", "label": None, "fstype": None, "size": 1073741312,
     "mountpoints": [None], "type": "rom", "rm": True, "hotplug": True},
]})


def test_parse_hides_system_noise_and_keeps_data_drives():
    ps = parse_lsblk(LSBLK)
    names = [p.name for p in ps]
    assert names == ["Computer (system drive)", "static_storage", "LLMs"]
    assert ps[0].path == "/" and ps[1].path == "/mnt/static_storage"
    llms = ps[2]
    assert not llms.mounted and llms.device == "/dev/sda1" and "click to mount" in llms.subtitle()


def test_old_lsblk_single_mountpoint_field():
    old = json.dumps({"blockdevices": [{"name": "sdb", "path": "/dev/sdb", "label": "X", "fstype": "ext4",
                                        "size": 5, "mountpoint": "/mnt/x", "type": "disk"}]})
    assert parse_lsblk(old)[0].path == "/mnt/x"


def test_garbage_is_an_error():
    with pytest.raises(PlacesError):
        parse_lsblk("not json")


def test_standard_folders_first(tmp_path):
    (tmp_path / "Documents").mkdir()
    ps = list_places(runner=lambda a: (0, LSBLK), home=tmp_path)
    assert [p.name for p in ps[:2]] == ["Home", "Documents"]
    assert ps[0].path == str(tmp_path)


def test_mount_parses_udisks_output_and_refuses_unknown_devices():
    ps = parse_lsblk(LSBLK)
    ok = lambda a: (0, "Mounted /dev/sda1 at /run/media/workstation/LLMs.\n")
    assert mount_device("/dev/sda1", ps, runner=ok) == "/run/media/workstation/LLMs"
    already = lambda a: (1, "Error mounting /dev/sda1: GDBus.Error:org.freedesktop.UDisks2.Error.AlreadyMounted: Device /dev/sda1 is already mounted at `/run/media/workstation/LLMs'.\n")
    assert mount_device("/dev/sda1", ps, runner=already) == "/run/media/workstation/LLMs"
    with pytest.raises(PlacesError, match="not a drive"):
        mount_device("/dev/sdz9", ps, runner=ok)
    with pytest.raises(PlacesError, match="not a drive"):
        mount_device("-o evil", ps, runner=ok)
    with pytest.raises(PlacesError, match="could not mount"):
        mount_device("/dev/sda1", ps, runner=lambda a: (1, "Error: denied\n"))
