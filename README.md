# Exshoutify

A command-line audio downloader for **Spotify tracks/albums/playlists** and **YouTube videos/playlists**, built for Termux and desktop Linux/macOS. It uses `spotdl`, `yt-dlp`, and FFmpeg. Only download audio you have permission to save, and follow each service's terms and local law.

## Highlights

- MP3 (128/192/256/320 kbps) or FLAC output, with embedded metadata and available cover art.
- Batch files with comment lines, optional parallel downloads, and configurable worker count.
- Flat or `Artist/Album/Track` folders, plus a custom output directory.
- Dry-run URL checks and a dependency diagnostic, no network download required.
- Isolated temporary workspaces and collision-safe filenames: repeated titles won't overwrite existing music.
- Bounded retries/timeouts for external downloader tools, and clearer partial-failure reporting.

> FLAC is a lossless container, but converting a lossy YouTube source to FLAC does not restore lost audio quality.

## Install

### Termux

```bash
pkg update
pkg install python ffmpeg git
git clone https://github.com/Shoushudou/Exshoutify.git
cd Exshoutify
bash install.sh
```

If you prefer a manual install, use Python 3.8 or newer, install FFmpeg with your system package manager, then run:

```bash
python -m pip install -r requirements.txt
python main.py --check
```

The Termux installer creates a project-local `.venv`, leaves system Python packages alone, and provides the `exshoutify` shell command. Spotify support additionally requires `spotdl`; YouTube support requires `yt-dlp`. `--check` reports which tools are available. Desktop users can follow the manual installation steps above.

## Quick start

```bash
# Track/video
exshoutify "https://open.spotify.com/track/3n3Ppam7vgaVa1iaRUc9Lp"
exshoutify "https://youtu.be/dQw4w9WgXcQ"

# Collection
exshoutify "https://open.spotify.com/album/3T4tUhGYeRz9D2ObvXZnVJ" --organize
exshoutify "https://www.youtube.com/playlist?list=YOUR_PLAYLIST_ID" --format flac

# Preview links before downloading
exshoutify --batch urls.txt --dry-run

# Parallel batch, four simultaneous URLs
exshoutify --batch urls.txt --parallel --workers 4 --output ~/Music/Inbox
```

By default, downloads go to `~/Music/Downloads`; `--organize` selects `~/Music/Organized`. `--output PATH` overrides either default.

## Batch files

Put one URL per line. Empty lines and lines beginning with `#` are ignored:

```text
# Mix of supported sources
https://open.spotify.com/track/3n3Ppam7vgaVa1iaRUc9Lp
https://www.youtube.com/watch?v=dQw4w9WgXcQ
```

```bash
exshoutify --batch urls.txt
exshoutify --batch urls.txt --parallel --workers 3 --quality 192 --organize
```

The command exits non-zero if any input URL is invalid or any URL fails, even when other downloads succeeded. Parallel results are reported in the same order as the batch file.

## Options

```text
--format {mp3,flac}       Audio container (default: mp3)
--quality {128,192,256,320}  MP3 bitrate in kbps (default: 320; ignored for FLAC)
--organize                Save to Artist/Album folders
--output PATH             Choose a destination folder
--batch FILE              Read URLs from a batch file
--parallel                Download batch URLs concurrently
--workers N               Concurrent URLs, from 1 to 16 (default: 3)
--dry-run                 Validate and classify URLs without downloading
--check                   Show FFmpeg, spotdl, and yt-dlp availability
--version                 Show the application version
```

## Troubleshooting

- `FFmpeg is required`: install it with `pkg install ffmpeg` on Termux, `sudo apt install ffmpeg` on Debian/Ubuntu, or your platform's package manager.
- Missing Spotify support: install/update with `python -m pip install --upgrade spotdl`.
- Missing YouTube support: install/update with `python -m pip install --upgrade yt-dlp`.
- Inspect `~/.exshoutify/logs/exshoutify.log` for detailed diagnostics.
- Run `python -m unittest discover -v` from the project directory for the offline test suite.

## Legal and source notes

Spotify links are resolved by `spotdl` using its supported matching workflow; this project does not bypass DRM or subscription access controls. YouTube downloads must comply with the applicable service terms and copyright rules. Keep your account credentials private and never put them in batch files.
