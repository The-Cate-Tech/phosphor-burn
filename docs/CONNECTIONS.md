# How Phosphor Burn connects to the other Phosphor apps

What each connection does, why it exists, and whether it is real today. Phosphor Burn works fully with
none of them.

| App | What happens | Why | Today |
|---|---|---|---|
| **Phosphor** (local models) | A model asks what fits, finds a file on your discs, or suggests files. You approve. It can't burn. | "Put last year's photos on a disc" in plain words, with a person holding the match. | Burn's side works ([BUS.md](BUS.md)). Phosphor doesn't call it yet. |
| **Phosphor Files** | "Send to Phosphor Burn" on a right click | Files are chosen in a file manager. | Burn's side works: `phosphor-burn FILE...`. The menu item in Files is not built yet. Until then: Open With, for disc images. |
| **Phosphor Film** | Its "Blu-ray archive" export is a file sized for a 25, 50 or 100 GB disc. Add it and burn. | A finished film deserves a copy that lasts. | Works by hand: Film writes the file, Burn burns it. A playable disc with menus is on both roadmaps. |
| **Phosphor Photo** | Exported photos go on a disc like any files | As above | Works by hand. |
| **Phosphor Vault** and **Rewind** | A disc is the offline copy in a 3-2-1 backup. My discs knows which exist and when each last passed. | Discs can't be encrypted by ransomware or deleted by mistake. | Not connected. Both can read My discs' files (below). |
| **Phosphor Petra Installer** | Installs Burn with its "creator" choice | A new machine gets it from the start. | In the installer's plan. |

## For whoever writes the other side

- Hand over files: run `phosphor-burn` with full paths. The window opens with them on the list.
- In a script: `phosphor-burn plan --json`, `build`, `verify --json`, `discs --json`. `burn` needs
  `--yes-burn-this-disc`, which only a person may type (D4).
- My discs: `~/.local/share/phosphor-burn/discs/ID.json`, with `label`, `burned`, `media`, `speed`,
  `bytes`, `files` and `checks` (`when`, `ok`, `bad`). Read it; don't write it.
