<p align="center">
  <img src="assets/banner.svg" alt="TDM — Terminal Download Manager" width="100%">
</p>

<p align="center">
  <a href="#install"><img alt="Version" src="https://img.shields.io/badge/version-1.1.0-22d3ee?style=for-the-badge"></a>
  <a href="#requirements"><img alt="Python" src="https://img.shields.io/badge/python-3.9%2B-2dd4bf?style=for-the-badge"></a>
  <a href="#license"><img alt="License: MIT" src="https://img.shields.io/badge/license-MIT-34d399?style=for-the-badge"></a>
  <a href="#requirements"><img alt="Platform: Linux" src="https://img.shields.io/badge/platform-Linux-fbbf24?style=for-the-badge&color=0b0f14"></a>
  <a href="https://github.com/yt-dlp/yt-dlp"><img alt="Powered by yt-dlp" src="https://img.shields.io/badge/powered%20by-yt--dlp-e6edf3?style=for-the-badge&color=182231"></a>
</p>

<p align="center"><b>Paste. Pick. Download.</b><br>
A fast, beautiful, terminal-native download manager for Linux — built on
<a href="https://github.com/yt-dlp/yt-dlp">yt-dlp</a>, so it speaks <b>1000+ sites</b>
out of the box, and gets out of your way everywhere else.</p>

---

## Contents

- [Who is this for?](#who-is-this-for)
- [Requirements](#requirements)
- [Install](#install)
  - [One-line install (recommended)](#one-line-install-recommended)
  - [Install from source](#install-from-source)
  - [Manual pipx / pip install](#manual-pipx--pip-install)
  - [Standalone (no install)](#standalone-no-install)
- [Uninstall](#uninstall)
- [Quick start](#quick-start)
- [The interface, explained](#the-interface-explained)
- [Keyboard shortcuts](#keyboard-shortcuts)
- [Command-line options](#command-line-options)
- [Settings, field by field](#settings-field-by-field)
- [Where your files go](#where-your-files-go)
- [YouTube notes (JS runtime & ffmpeg)](#youtube-notes-js-runtime--ffmpeg)
- [Troubleshooting](#troubleshooting)
- [Project layout](#project-layout)
- [Development](#development)
- [License & disclaimer](#license--disclaimer)

---

## Who is this for?

**TDM is for you if** you live in the terminal on Linux and want to save
videos, audio, or images from the web without opening a browser, juggling
half a dozen download tools, or memorizing `yt-dlp` flags. You paste links,
pick exactly the formats you want (per item, across as many links as you
like), and watch live progress — speed, ETA, and the exact saved path —
right in one clean workspace.

**TDM is probably not for you if:**

- You are not on **Linux** (TDM checks the platform and exits elsewhere).
- You need a GUI, mouse-driven windowing, or a mobile/desktop app experience.
- You want to download content you don't have the rights to. TDM is a
  general-purpose fetcher like `curl` or `wget`: **only download content
  you own or that is licensed for you to save**, and respect each site's
  terms of service and local law.
- You expect it to defeat paywalls, DRM, or login walls. It doesn't —
  if a site requires credentials or paid access, the download will fail
  with the site's own error, which TDM surfaces verbatim.

---

## Requirements

| Requirement | Why | Notes |
|---|---|---|
| **Linux** | TDM is Linux-only by design | Any modern distro; no root needed |
| **Python 3.9+** | Runs the app | 3.10+ recommended |
| **pipx** (or pip) | Installs TDM in an isolated venv | The installer bootstraps pipx for you |
| **yt-dlp** | Does the actual fetching | Bundled automatically (see Install) |
| **ffmpeg** | Merging separate video+audio streams into one file | Strongly recommended; most distros ship it |
| **Node.js or Deno** | YouTube's JS challenge solver (see [YouTube notes](#youtube-notes-js-runtime--ffmpeg)) | Only needed for YouTube; absence degrades YouTube formats |

Network access is required for probing and downloading (obviously), and a
terminal that can run a TUI — if yours can't, TDM automatically falls back
to a simple, scriptable Rich interface.

---

## Install

### One-line install (recommended)

```bash
curl -fsSL https://raw.githubusercontent.com/tdm-project/tdm/main/install.sh | bash
```

This installs TDM (and `yt-dlp`, including the `yt-dlp-ejs` JavaScript
challenge solver YouTube now requires) into an isolated
[pipx](https://pipx.pypa.io) environment — no root, no polluting your
system Python. It also makes sure `~/.local/bin` is on your `PATH`
(updates `~/.bashrc`/`~/.zshrc` if needed).

Then restart your shell (or `source ~/.bashrc`) and run:

```bash
tdm
```

### Install from source

Best if you want to hack on TDM or pin a specific checkout:

```bash
git clone https://github.com/tdm-project/tdm.git
cd tdm
./install.sh
```

### Manual pipx / pip install

```bash
# pipx (recommended — isolated, updates cleanly):
pipx install tdm-terminal-download-manager
pipx inject tdm-terminal-download-manager yt-dlp yt-dlp-ejs   # if not pulled in as deps

# …or plain pip into your user site-packages:
python3 -m pip install --user -U "tdm-terminal-download-manager"
python3 -m pip install --user -U yt-dlp yt-dlp-ejs
```

> **Editable/developer install** (changes take effect immediately):
> `pipx install --force --editable .` from a cloned checkout.

### Standalone (no install)

No venv, no `$PATH` fiddling — run straight from the checkout:

```bash
pip install --user yt-dlp yt-dlp-ejs rich textual   # if you don't have them yet
python3 tdm-standalone.py URL1 URL2
python3 tdm-standalone.py            # interactive welcome screen
```

---

## Uninstall

Pick the row matching how you installed:

| Install method | Remove the app | Clean up leftovers |
|---|---|---|
| **pipx** | `pipx uninstall tdm-terminal-download-manager` | `rm -rf ~/.config/tdm` (settings) |
| **pip --user** | `python3 -m pip uninstall tdm-terminal-download-manager yt-dlp yt-dlp-ejs` | `rm -rf ~/.config/tdm` |
| **Standalone / source** | Delete the project folder | `rm -rf ~/.config/tdm`; remove `textual`/`rich`/`yt-dlp` only if you installed them solely for TDM |

Notes:

- Your **downloaded files are never touched** by uninstalling — they live in
  `~/Downloads/TDM/` (or wherever you set the download folder) and stay put.
- If the installer added a `PATH` line to `~/.bashrc`/`~/.zshrc`, that one
  commented block (`# TDM … export PATH=…`) is harmless to leave, or delete
  it manually.
- Settings live at `~/.config/tdm/config.json`. Deleting that folder makes
  TDM recreate defaults on next launch.

---

## Quick start

```bash
tdm                                        # animated welcome screen — paste links there
tdm https://youtu.be/dQw4w9WgXcQ           # probe a link immediately
tdm URL1 URL2 URL3                         # queue up several at once
tdm --settings                             # edit settings without opening the TUI
```

**The 30-second tour:** launch `tdm` → paste one link per line →
`ctrl+enter` → click a found item → pick formats with `space`
(or press `Enter` for the best automatic format) → `d` to download →
watch progress, then copy the saved path straight from the row.

---

## The interface, explained

<p align="center">
  <img src="assets/screenshot-main.png" alt="TDM main workspace: queue pane, found-media cards, stats bar" width="92%">
</p>

**Welcome screen** (`tdm` with no arguments) — a calm landing page with a
multi-line paste box (one link per line, live “n link(s) ready” counter),
capability cards, and your current save folder. Press `ctrl+enter` or the
**Start** button to continue.

**Main workspace** — two panes, always in sync:

- **Top bar** — live stats: queued count, probed count, how many items you
  have picked, and where files will be saved.
- **Toolbar** — Add links · Probe · Download · Settings · Clear · Help.
  Buttons disable themselves when an action doesn't make sense (e.g. no
  Download with nothing picked).
- **Queue pane (left)** — every link you added, with its state:
  `○` waiting, `✓` probed, `✗` couldn't be read. Click a link to jump to it.
- **Workspace (right)** — swaps between three views:
  1. *Empty state* with the next action to take,
  2. *Found media* cards (uploader · duration · format/image counts;
     `✓ n picked` badge once you choose formats), and
  3. *Live downloads* — one card per file with spinner, status pill, a real
     progress bar, speed + ETA, and the exact saved path when done, plus an
     **Overall** progress bar for the batch.

**Format picker** — click a found item (or `Enter` on it) to choose exactly
what to fetch for that item: video, audio, and image formats are grouped,
the strongest video format is badged `[BEST]`, and a live line tells you
either “N format(s) picked” or that the **best automatic format** will be
used if you pick nothing. Picks **accumulate across links** — pick formats
for three videos, then press `d` once. Picking a lone video-only format
automatically merges it with the best audio track, so you never get a
silent movie. Playlists ask for one confirmation, then queue every entry.

**Settings screen** — grouped, labelled controls (see the
[field-by-field reference](#settings-field-by-field)): text fields for
paths/formats/numbers, a real switch for booleans, and a dropdown for the
accent colour, which re-themes the whole UI the moment you save.

---

## Keyboard shortcuts

### Main workspace

| Key | Action |
|---|---|
| `a` | Add links (multi-line paste dialog) |
| `r` | Probe / re-probe all queued links |
| `d` | Start downloading your picks |
| `c` | Clear the queue |
| `s` | Open settings |
| `?` | Shortcut help overlay |
| `↑` `↓` + `Enter` | Navigate found-media cards, open the picker |
| `q` | Quit (asks first if a download is running) |

### Format picker

| Key | Action |
|---|---|
| `↑` `↓` | Move between formats |
| `space` | Toggle the focused format |
| `a` / `n` | Select all / none |
| `Enter` | Download picks (or best automatic format, if nothing picked) |
| `esc` | Cancel |

### Dialogs

| Key | Action |
|---|---|
| `ctrl+enter` | Submit the welcome / add-links box |
| `esc` | Cancel / close dialog |
| `Tab` | Next field (settings) |
| `Enter` | Save (settings) |

In a terminal without full TUI support, TDM falls back to a simple
interface: a format table, a format-ID prompt (blank = best), and a live
progress bar.

---

## Command-line options

```text
tdm [OPTIONS] [URL ...]
```

| Option | What it does |
|---|---|
| `URL …` (positional) | One or more media links to queue immediately, skipping the welcome screen |
| `--settings` | Open the settings editor and exit (works in any terminal; no TUI needed) |
| `--version` | Print `tdm 1.1.0` and exit |
| `--no-check` | Skip the “is yt-dlp installed?” check/install offer |
| `-h`, `--help` | Show usage help |

Examples:

```bash
tdm https://youtu.be/dQw4w9WgXcQ https://vimeo.com/123456789
tdm --settings
tdm --version
```

Behaviour worth knowing:

- With **no URLs**, you get the welcome screen instead of an error.
- If `yt-dlp` is missing, TDM offers to install it for you (pipx or pip).
- If stdin/stdout isn't a TTY (pipes, scripts, CI), TDM automatically
  uses the simple fallback interface — safe to script.
- Exit code: `tdm` returns `0` on a clean run, `1` on bad usage
  (e.g. no links in fallback mode, or a non-Linux platform).

---

## Settings, field by field

Open settings any of three ways: press **`s`** in the TUI, run
**`tdm --settings`** (plain-terminal editor), or edit the JSON file
directly — `~/.config/tdm/config.json` — and relaunch. Every field below
lives in that file under exactly this key name.

| Field (JSON key) | Default | What it controls |
|---|---|---|
| `download_dir` | `~/Downloads/TDM` | Folder finished files are saved to. Created automatically. `~` is expanded. |
| `video_format` | `bv*+ba/b` | yt-dlp format selector used for video/auto downloads: “best video + best audio, else best single”. Edit if you prefer e.g. `bv*[height<=720]+ba/b` for ≤720p. |
| `audio_format` | `best` | Container/format used when extracting audio (`-x --audio-format`). |
| `merge_format` | `mp4` | Container produced when merging separate video+audio streams. `mp4` is the most compatible choice. |
| `concurrent_fragments` | `8` | Parallel fragment downloads per file. Higher = faster on good networks, harder on flaky ones. |
| `retries` | `5` | yt-dlp retries for a failed download. |
| `fragment_retries` | `5` | Retries per fragment (helps on unstable connections). |
| `socket_timeout` | `15` | Seconds before a stalled connection times out (and is retried). |
| `throttled_rate` | `100K` | If a download slows below this, yt-dlp tries to un-throttle it. Clear the field to disable (the flag is omitted). |
| `write_subtitles` | `false` | Download subtitles alongside media (switch in the settings UI). |
| `subtitle_langs` | `en.*` | Subtitle language patterns passed to yt-dlp (e.g. `en.*,fr.*`). |
| `theme_accent` | `cyan` | UI accent colour: `cyan`, `teal`, `green`, `blue`, `violet`, `amber`, or `rose`. Applied instantly on save. |

Tips:

- **Reset to defaults** — the TUI settings screen has a *Reset defaults*
  button (loads values; press **Save** to apply), or delete
  `~/.config/tdm/config.json` and relaunch.
- Invalid numbers are rejected inline in the TUI (nothing is saved);
  unknown keys in a hand-edited JSON are ignored, missing keys fall back
  to the defaults above.
- `tdm --settings` walks the same fields in order — just press `Enter`
  to keep the current value.

---

## Where your files go

- Default folder: **`~/Downloads/TDM/`** (change it in Settings).
- Filenames follow yt-dlp's sanitized title plus the media ID:
  `Some Title [dQw4w9WgXcQ].mp4` — collisions get a `-1`, `-2`, … suffix
  instead of overwriting.
- Partial downloads resume automatically (`--continue`), and the TUI shows
  the **exact final path** on each completed row.
- Storyboard sprite-sheet formats (`sb*`, `.mhtml`) are filtered out of the
  picker entirely — they're thumbnails-in-disguise, not media.

---

## YouTube notes (JS runtime & ffmpeg)

YouTube now protects its media behind a JavaScript “challenge”:

- **You need Node.js or Deno installed** for full YouTube format lists and
  downloadable media URLs. TDM auto-detects Deno first, then Node, and
  passes `--js-runtimes` for you — nothing to configure. Without either,
  YouTube formats may 403 or be missing.
- The **`yt-dlp-ejs`** package (installed with TDM) provides the solver
  scripts yt-dlp runs under that runtime.
- **ffmpeg** is required to merge separate video+audio streams (that's
  how HD YouTube is served). TDM merges automatically when you pick a
  video-only format; if ffmpeg is missing, those downloads fail with
  ffmpeg's error — install it with your distro's package manager
  (`sudo apt install ffmpeg`, `sudo dnf install ffmpeg`, …).

---

## Troubleshooting

| Symptom | Likely cause & fix |
|---|---|
| `HTTP Error 403: Forbidden` on YouTube | JS runtime/solvers missing — install Node.js or Deno, then reinstall TDM so `yt-dlp-ejs` is present (see [YouTube notes](#youtube-notes-js-runtime--ffmpeg)). |
| “Requested format is not available” | That format needs a JS runtime or is genuinely unavailable for this video — pick **Best (auto)** instead of a specific format. |
| Merge fails / silent video | ffmpeg missing — install it. TDM merges a picked video-only format with the best audio automatically. |
| TUI won't start / looks broken | TDM auto-falls-back to the simple interface. For the full TUI use a terminal ≥ ~60×20 with UTF-8; `TERM` should not be `dumb`. |
| Downloaded file is a `.mhtml` storyboard | Old build — storyboards are filtered out since v1.1.0; update. |
| Everything downloads to the wrong folder | Check `download_dir` in Settings (`s` in the TUI, or `tdm --settings`). |
| Settings seem ignored | Edits apply on save — or relaunch after hand-editing the JSON. To factory-reset, delete `~/.config/tdm/config.json`. |
| A link “couldn't be read” | The site may be down, region-locked, login-walled, or unsupported by the installed yt-dlp — update yt-dlp (`pipx runpip tdm-terminal-download-manager install -U yt-dlp` for pipx installs). The site's own error is shown on the queue item. |
| Downloads crawl | Raise `concurrent_fragments`, lower `retries`/`fragment_retries`, or clear `throttled_rate` in Settings. |

---

## Project layout

```text
tdm/
├── README.md                 ← you are here
├── LICENSE                   ← MIT
├── pyproject.toml            ← packaging, dependencies, `tdm` entry point
├── install.sh                ← one-line installer (pipx-based)
├── tdm-standalone.py         ← run without installing
├── assets/
│   ├── banner.svg            ← README artwork
│   ├── screenshot-main.png
│   └── screenshot-welcome.png
├── tdm/
│   ├── cli.py                ← entry point, --settings editor, fallback UI
│   ├── core.py               ← yt-dlp probing, format model, download engine
│   ├── settings.py           ← persistent config (~/.config/tdm/config.json)
│   ├── theme.py              ← the shared design system (palette + CSS)
│   ├── welcome.py            ← landing screen
│   ├── tui.py                ← main workspace, picker, download rows
│   └── settings_ui.py        ← grouped settings screen
└── tests/
    ├── test_core_formats.py  ← format filtering / merge command / path capture
    └── test_tui.py           ← Textual pilot tests (mocked yt-dlp)
```

Design notes for the curious: one theme module feeds every screen through
Textual CSS variables, so the UI can never drift into clashing colours;
the workspace is a queue pane + swappable views (empty → found →
downloading); and all network/process work runs off the UI thread with
progress handed back via `call_from_thread`.

---

## Development

```bash
git clone https://github.com/tdm-project/tdm.git
cd tdm
python3 -m venv .venv && source .venv/bin/activate
pip install -e ".[dev]"          # installs yt-dlp, yt-dlp-ejs, rich, textual, pytest
tdm                              # run the TUI (editable — edits apply live)
python3 -m pytest                # run the test suite
```

The test suite pilots the real Textual app (welcome → probe → picker →
download, settings widgets, narrow 60×24 terminal) with yt-dlp mocked,
plus unit tests for format filtering, merge-command construction, and
saved-path capture. Contributions welcome — open an issue or PR with a
clear reproduction (URL + expected vs actual) for bugs.

---

## License & disclaimer

Released under the **MIT License** — see [`LICENSE`](LICENSE). Use, copy,
modify, and redistribute freely, attribution appreciated.

*TDM is an independent open-source project and is not affiliated with
YouTube, Google, or the yt-dlp project. All trademarks belong to their
owners. You are responsible for how you use this tool: only download
content you have the legal right to save, and respect each platform's
terms of service and applicable law.*
# TDM
