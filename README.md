# tidyfiles

Organize a messy folder such as Downloads, preview every move first, and undo a run if you change your mind.

`tidyfiles` sorts files into category folders by extension. It never deletes or overwrites a file. Each applied run is recorded in a journal inside the target folder so the last run can be restored, including after a crash.

## Install

Python 3.9 or newer is required. These commands install from this GitHub repository:

```bash
python -m pip install "git+https://github.com/ZubinMehta1111111/tidyfiles.git"
```

Or with [pipx](https://pipx.pypa.io/):

```bash
pipx install "git+https://github.com/ZubinMehta1111111/tidyfiles.git"
```

From a clone:

```bash
git clone https://github.com/ZubinMehta1111111/tidyfiles.git
cd tidyfiles
python -m pip install -e .
```

After install, both of these work:

```bash
tidyfiles --help
python -m tidyfiles --help
```

## Before and after

Preview is the default. Nothing is moved until you pass `--apply`.

```text
Downloads/
  photo.jpg
  report.pdf
  notes.txt
  song.mp3
  archive.zip
  script.py
  setup.exe
  mystery.xyz
```

```bash
tidyfiles ~/Downloads
```

```text
Preview: /home/you/Downloads

Would move 8 files by category:

  archive.zip  ->  Archives/archive.zip
  mystery.xyz  ->  Other/mystery.xyz
  notes.txt    ->  Documents/notes.txt
  photo.jpg    ->  Images/photo.jpg
  report.pdf   ->  Documents/report.pdf
  script.py    ->  Code/script.py
  setup.exe    ->  Installers/setup.exe
  song.mp3     ->  Audio/song.mp3

Run again with --apply to move these files.
```

```bash
tidyfiles --apply ~/Downloads
```

```text
Downloads/
  Audio/song.mp3
  Archives/archive.zip
  Code/script.py
  Documents/notes.txt
  Documents/report.pdf
  Images/photo.jpg
  Installers/setup.exe
  Other/mystery.xyz
  .tidyfiles/          # journal used by undo and history
```

Undo the last run:

```bash
tidyfiles undo ~/Downloads
```

## Commands

If you omit the directory, tidyfiles uses the current folder.

| Command | What it does |
| --- | --- |
| `tidyfiles [DIR]` | Preview planned moves. Does not change the folder. |
| `tidyfiles --apply [DIR]` | Move files and write a journal for this run. |
| `tidyfiles --by-month [DIR]` | Preview grouping into `YYYY-MM` folders by modification time. |
| `tidyfiles --apply --by-month [DIR]` | Apply month grouping. |
| `tidyfiles --config PATH [DIR]` | Use a custom category file for this run. |
| `tidyfiles undo [DIR]` | Restore the last applied run. |
| `tidyfiles history [DIR]` | List recorded runs, newest first. |
| `tidyfiles --help` | Show help. |
| `tidyfiles --version` | Show the version. |

### Options

- `--apply` — perform the planned moves. Without this flag, tidyfiles only prints the plan.
- `--by-month` — group by month modified (`2026-03/`) instead of by category.
- `--config PATH` — JSON file with custom categories. If omitted, tidyfiles looks for a user config (see below) and otherwise uses the built-in map.

## Categories

Default folders:

| Folder | Examples |
| --- | --- |
| Images | `.jpg`, `.png`, `.gif`, `.webp`, `.heic`, `.svg` |
| Documents | `.pdf`, `.docx`, `.txt`, `.md`, `.xlsx`, `.csv`, `.pptx`, `.epub` |
| Videos | `.mp4`, `.mkv`, `.mov`, `.webm`, `.avi` |
| Audio | `.mp3`, `.wav`, `.flac`, `.aac`, `.ogg`, `.m4a` |
| Archives | `.zip`, `.tar`, `.gz`, `.7z`, `.rar`, `.iso` |
| Code | `.py`, `.js`, `.ts`, `.json`, `.html`, `.css`, `.sh`, `.yml` |
| Installers | `.exe`, `.msi`, `.dmg`, `.pkg`, `.deb`, `.rpm`, `.apk` |
| Other | any extension that is not listed |

Matching uses the last extension only, so `archive.tar.gz` is treated as `.gz` and goes to Archives.

## User config

Optional JSON file. User categories are merged over the defaults: listed extensions move to the named folder, and everything else keeps the default mapping.

Default locations:

- Linux and macOS: `~/.config/tidyfiles/config.json` (or `$XDG_CONFIG_HOME/tidyfiles/config.json`)
- Windows: `%APPDATA%\tidyfiles\config.json`

Example:

```json
{
  "categories": {
    "Books": [".epub", ".mobi"],
    "Screenshots": [".png"]
  }
}
```

```bash
tidyfiles --config ./my-categories.json ~/Downloads
```

Category names must be plain folder names (no path separators). Extensions may be written with or without a leading dot.

## Safety guarantees

- **Preview first.** A normal run only prints planned moves. Files move only with `--apply`.
- **No deletes.** tidyfiles never deletes your files.
- **No overwrites.** If `Documents/report.pdf` already exists, the incoming file becomes `Documents/report (1).pdf`, then `(2)`, and so on.
- **Skipped by default.** Hidden files, symbolic links, subfolders, and in-progress downloads (`.crdownload`, `.part`, `.tmp`) stay where they are. Only the top level of the target folder is organized.
- **Refused paths.** tidyfiles will not operate on the filesystem root or on your home directory itself. Point it at a folder such as Downloads.
- **Crash-safe journal.** Before moving files, tidyfiles writes a journal under `.tidyfiles/runs/` in the target folder and appends each move as it happens. `tidyfiles undo` can restore a run that stopped halfway.
- **Careful undo.** Undo will not overwrite a file that now sits at the original path. It reports files that were moved, deleted, or changed since the run. Category folders created by that run are removed only if they are empty.

## Exit codes

| Code | Meaning |
| --- | --- |
| `0` | Success |
| `1` | Error, refused path, or undo that could not restore every file |
| `2` | Invalid command-line usage |

## Development

```bash
python -m pip install -e .
python -m unittest discover -s tests -v
```

See [CONTRIBUTING.md](CONTRIBUTING.md).

## License

MIT. Copyright (c) 2026 Zubin Mehta. See [LICENSE](LICENSE).
