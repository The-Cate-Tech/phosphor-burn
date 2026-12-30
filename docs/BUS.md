# The Phosphor bus

How Phosphor, or another program of yours, can ask Phosphor Burn about discs and suggest what to burn.
**Off by default:** *More* > *Let Phosphor suggest files*.

It is a socket file on this computer, not a network connection. Only your own account can open it
(mode 0600). While it is on, any program running as you can use it.

| Installed as | Socket |
|---|---|
| RPM, .deb, Arch, AppImage, tarball | `$XDG_RUNTIME_DIR/phosphor-burn.sock` |
| Flatpak | `$XDG_RUNTIME_DIR/app/io.github.the_cate_tech.PhosphorBurn/phosphor-burn.sock` |

One JSON object per line in, one per line out, in order. A request may be 1 MiB; four programs can be
connected at once.

```json
{"id": 1, "tool": "check_fit", "args": {"paths": ["/home/me/Videos"], "disc": "BD-R DL 50 GB"}}
{"id": 1, "ok": true, "result": {"files": 12, "needs_bytes": 41234567890, "capacity_bytes": 50050629632, "fits": true, "left_out": 0, "look_like_secrets": 0}}
```

A refusal is `{"id": 1, "ok": false, "error": "a sentence a person can read"}`.

| Tool | Arguments | Does |
|---|---|---|
| `drive_info` | none | what the window last saw in the drive. The drive is not touched |
| `check_fit` | `paths`; optional `disc` (a named size) | measures the files and says whether they fit |
| `find_on_discs` | `query` | which burned disc a file is on, from My discs |
| `propose_disc` | `paths`; optional `reason` | asks you. Yes adds the files to the disc list. Answers when you do, or after 10 minutes |

`phosphor-burn --tool-schema` prints these as function definitions for a language model.

## The fence

- **There is no tool that burns**, confirms, cancels, ejects or deletes. That is deliberate (D4, D27).
- Paths are resolved, links followed, and must be inside your home folder or under `/run/media`,
  `/media` or `/mnt`. The whole home folder can't be suggested.
- Anything that looks like keys or passwords is refused; it can only be added by hand.
- File names from My discs are given out by `find_on_discs`. File contents never are.

## Who uses it today

Nobody yet. Burn's side is built and tested; Phosphor has to learn to look for it.
