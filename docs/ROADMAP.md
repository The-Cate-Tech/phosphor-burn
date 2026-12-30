# Roadmap

What is planned, in order, and what is only an idea. What is done is in [CHANGELOG.md](../CHANGELOG.md);
the reasons behind choices are in [DECISIONS.md](DECISIONS.md).

## Next

- **Into the Phosphor repository**, so it installs and updates through GNOME Software and `dnf`.
- **"Send to Phosphor Burn" in Phosphor Files**, and Phosphor learning to use the bus. Burn's side of
  both is done ([CONNECTIONS.md](CONNECTIONS.md)).
- **Verify by itself after a burn:** close the tray, read everything back, then open it.
- **Disc spanning:** split a large set across several discs, number them, and list them in My discs.
- **Re-burn only what failed** Verify, onto a new disc.

## Later

- **Encryption** before burning (age or gpg), so private files aren't readable by whoever holds the
  disc for the next decades.
- **Repair data:** optional par2 files, so a few damaged spots can be repaired.
- **A damage report** that says which parts of a disc can't be read.
- **Playable Blu-ray video (BDMV)** with scenes and menus, with Phosphor Film. D8 keeps room for it.
- **Open discs (multisession):** add files to a disc later. Off by default.
- **CD and DVD** in the same window. They may already work; nobody has tried.
- **The file picker:** unlock LUKS drives, network places, a search box.

## Ideas, not yet decided

- A shared `phosphor-ui` package for the themes instead of a copy (D2), and the suite's green accent.
- A drive health note from the drive's own error counters, if it reports them.
- Flathub, only with a manifest and submission written by the author (D20).
- arm64 packages.

## Known gaps

- Windows and macOS have not been tried reading a disc. Two names in one folder that differ only in
  capitals ("Mixed" and "mixed") will confuse Windows.
- A burn can't be cancelled once writing starts. That is deliberate (D26).
- A network drive that has gone away can freeze the file browser until the system gives up on it.
- The two panes don't show what is inside a disc that is already burned; *Open disc in files* does.
