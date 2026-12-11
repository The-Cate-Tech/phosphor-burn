# Changelog

## Unreleased

## 0.0.3 (2026-12-11)

- The disc size is read from the disc and the meter follows it, instead of assuming 25 GB.
- Right-click a file or folder: Add to disc. Right-click on the disc: Remove, Clear.
- Dashed outline and message while dragging over the disc pane; a badge shows the item count
  while dragging from the file pane.

## 0.0.2

- File picker is a small file manager: Places sidebar, every drive (mounted or not), path bar,
  Back, Up, Hidden toggle. Unmounted drives mount through udisks as the normal user.

## 0.0.1

- First working version: detect the drive and disc, build a UDF 2.60 + ISO 9660 + Rock Ridge
  image with pycdlib, burn it with xorriso, verify it against SHA256SUMS. Command line with
  `--json`, two-pane window with a fill meter, a test mode that burns to a file.
- Verified on Rocky Linux 10.3 with an ASUS BW-16D1X-U on a 50 GB BD-R DL disc.
