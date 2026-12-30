# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dennis Godowsky
"""The work: detect the drive, build the image, burn it, verify it. No window code in here."""

from . import catalog
from .burn import BurnError, ConfirmationRequired, burn_image, check_fits
from .image import ImageError, build_image, check_space, hash_project
from .host import keep_awake
from .media import PRESETS, Media, MediaError, detect, drives, eject_disc, list_devices, look
from .places import Place, PlacesError, list_places, mount_device
from .project import DiscProject, ProjectError, Scan, estimate_image_bytes, looks_secret, scan_path
from .util import Cancelled
from .verify import VerifyError, VerifyResult, verify_device, verify_image, verify_tree

__all__ = [
    "PRESETS",
    "BurnError",
    "Cancelled",
    "ConfirmationRequired",
    "DiscProject",
    "ImageError",
    "Media",
    "MediaError",
    "Place",
    "PlacesError",
    "ProjectError",
    "Scan",
    "VerifyError",
    "VerifyResult",
    "build_image",
    "burn_image",
    "catalog",
    "check_fits",
    "check_space",
    "detect",
    "drives",
    "eject_disc",
    "estimate_image_bytes",
    "hash_project",
    "keep_awake",
    "list_devices",
    "list_places",
    "look",
    "looks_secret",
    "mount_device",
    "scan_path",
    "verify_device",
    "verify_image",
    "verify_tree",
]
