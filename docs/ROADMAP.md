# Roadmap

What is planned, in order, and what is only an idea. The reasons behind each choice go in
DECISIONS.md.

## Now: first version (Rocky Linux 10.3)

1. **The UDF spike** (D5): prove one pipeline that writes a UDF disc image with a file over
   4 GB, mounts, and reads back on Linux and Windows. Nothing else starts until this passes.
2. **Core library and JSON CLI:** detect the drive, read the inserted media (type, blank or
   not, capacity), build the image, burn it, verify it.
3. **Window:** two panes, drag and drop both ways, the meter, the BURN button, the four
   Phosphor looks (modern first).
4. **Read an existing disc** into the right pane and copy files off it.
5. **Verify after every burn** against the SHA256SUMS on the disc.

## Next

- **Disc spanning:** split a large set across several discs and number them.
- **Repair data:** optional par2 files on the disc.
- **Encryption** before burning (age or gpg), so private files are not stored in the clear
  on a disc that lasts for decades.
- **Burn and save images:** burn an ISO or UDF image; save the project as an image.
- **Open discs (multisession):** add files to a disc later. Off by default, and never on
  M-DISC without a warning, because the media is write-once.
- **Where people install from:** the AppImage is done (0.1.1, D21). Then a local Flatpak build proven with a real burn, then Flathub, with the
  manifest and submission done by the author (D20).
- **Firm up D18:** full dual-layer burns at 4x and 6x passed; full speed failed. More discs, and
  a read in a second drive, would make it more than one disc per speed.

## Later

- **Playable Blu-ray video (BDMV):** author the folder structure a player needs, with
  scenes and menus. D8 keeps room for it: a disc project is a type, and data is only the
  first type.
- **Chat with a local model:** talk to the app through Phosphor's engine and tools. The
  model can look up the drive, check whether a folder fits, stage files and propose a
  burn. It can never start one. See D4.
- **Other distributions:** Debian 13 and Arch install and pass the tests in containers, and
  the AppImage opens on X11 on both (0.1.2). Still to do: a real burn on each.
- **CD and DVD** support in the same window.

## Ideas, not yet decided

- A shared `phosphor-ui` package for the themes, instead of a copy (D2).
- Disc labels and a catalog of what is on each disc, searchable offline.
- A drive health note from the drive's own error counters, if the drive reports them.

## Done in 0.0.1 and 0.0.2

- Core: drive and disc detection, image builder (UDF 2.60 + ISO 9660 + Rock Ridge), burn, verify.
- CLI: info, plan, build, burn (needs `--yes-burn-this-disc`), verify, all with `--json`.
- Window: two panes, drag and drop, fill meter, Check disc, Verify disc, Open disc in files, test mode.

## Known gaps in 0.0.1

- Real-media burn and read-back not yet run on the author's drive.
- Windows readability not yet tested.
- "Open disc in files" hands the mounted disc to the file manager; there is no in-app browser of a written disc yet.
- Cancel during a burn is not offered.

## Added in 0.0.2

- File picker works like a file manager: Places sidebar (home, standard folders, every drive), path bar,
  Back and Up, hidden-files toggle. Unmounted drives show "click to mount" and mount through udisks.

## Next for the picker

- Encrypted (LUKS) drives: unlock prompt. They are hidden for now.
- Network locations (SMB, SFTP) and a "recent" list.
- Search box over the current folder.

## Added in 0.0.3

- Disc size follows the disc: it is read when the app starts and when the window is focused again
  (at most every 15 seconds), and the size selector switches to "from the disc". Picking a size
  by hand stops it being overridden. Test mode now defaults to the 50 GB size.
- Right-click a file or folder: Add to disc, Open folder. Right-click on the disc: Remove, Clear.
- Dropping shows a dashed outline and a "Drop here" message; dragging shows a badge with the item count.

## Added in 0.0.4

- Burn speed, write-once acknowledgement, clearer unreadable-file reports. See D18.

## Open after the first real burn

- Find out whether a slower speed, formatting the BD-R, or a different drive gives a clean read of a
  file that crosses the layer change (D18).
- Offer to re-burn only the files that failed verification to a new disc.
- A read-back that records which blocks were unreadable, so the report names the damage.
