# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dennis Godowsky
"""The work: detect the drive, build the image, burn it, verify it. No window code in here."""

from .burn import BurnError, ConfirmationRequired, burn_image, check_fits
from .image import ImageError, build_image, check_space, hash_project
from .media import PRESETS, Media, MediaError, detect, eject_disc, list_devices
from .places import Place, PlacesError, list_places, mount_device
from .project import DiscProject, ProjectError, Scan, estimate_image_bytes, looks_secret, scan_path
from .verify import VerifyError, VerifyResult, verify_device, verify_image, verify_tree

__all__ = [
    "PRESETS",
    "BurnError",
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
    "check_fits",
    "check_space",
    "detect",
    "eject_disc",
    "estimate_image_bytes",
    "hash_project",
    "list_devices",
    "list_places",
    "looks_secret",
    "mount_device",
    "scan_path",
    "verify_device",
    "verify_image",
    "verify_tree",
]
