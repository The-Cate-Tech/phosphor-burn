# SPDX-License-Identifier: GPL-3.0-or-later
# Copyright (C) 2026 Dennis Godowsky
"""The work: detect the drive, build the image, burn it, verify it. No window code in here."""

from .burn import BurnError, ConfirmationRequired, burn_image, check_fits
from .image import ImageError, build_image, check_space, hash_project
from .media import PRESETS, Media, MediaError, detect, eject_disc, list_devices
from .places import Place, PlacesError, list_places, mount_device
from .project import DiscProject, ProjectError, Scan, estimate_image_bytes, scan_path
from .verify import VerifyError, VerifyResult, verify_device, verify_image, verify_tree

__all__ = [
    "BurnError", "ConfirmationRequired", "burn_image", "check_fits",
    "ImageError", "build_image", "check_space", "hash_project",
    "Place", "PlacesError", "list_places", "mount_device",
    "PRESETS", "Media", "MediaError", "detect", "eject_disc", "list_devices",
    "DiscProject", "ProjectError", "Scan", "estimate_image_bytes", "scan_path",
    "VerifyError", "VerifyResult", "verify_device", "verify_image", "verify_tree",
]
