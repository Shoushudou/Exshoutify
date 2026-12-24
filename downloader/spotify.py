"""Spotify downloader backed by the spotdl command-line tool."""
import subprocess
from pathlib import Path
from typing import List, Optional

from utils.config import BATCH_CONFIG
from utils.logger import logger


class SpotifyDownloader:
    """Download Spotify tracks, albums, and playlists through spotdl."""

    @staticmethod
    def check_spotdl() -> bool:
        try:
            result = subprocess.run(
                ["spotdl", "--version"], capture_output=True, timeout=10, check=False
            )
            return result.returncode == 0
        except (OSError, subprocess.SubprocessError):
            return False

    @staticmethod
    def _download(url: str, output_dir: Path, audio_format: str, audio_quality: int) -> List[Path]:
        output_dir.mkdir(parents=True, exist_ok=True)
        audio_format = audio_format.lower()
        before = set(output_dir.glob(f"*.{audio_format}"))
        cmd = ["spotdl", "download", url, "--output", str(output_dir), "--format", audio_format]
        if audio_format == "mp3":
            cmd.extend(["--bitrate", f"{audio_quality}k"])
        try:
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                timeout=BATCH_CONFIG.get("timeout_per_track", 300),
                check=False,
            )
        except subprocess.TimeoutExpired:
            logger.error("spotdl timed out after %s seconds", BATCH_CONFIG.get("timeout_per_track", 300))
            return []
        except OSError as exc:
            logger.error("Could not run spotdl: %s. Install it with: python -m pip install spotdl", exc)
            return []
        except subprocess.SubprocessError as exc:
            logger.error("spotdl process failed: %s", exc)
            return []

        if result.returncode != 0:
            logger.error("spotdl failed: %s", (result.stderr or result.stdout or "no details").strip())
            return []
        return sorted((path for path in output_dir.glob(f"*.{audio_format}") if path not in before), key=lambda p: p.name.casefold())

    @staticmethod
    def download_track(url: str, output_dir: Path, audio_format: str = "mp3", audio_quality: int = 320) -> Optional[Path]:
        files = SpotifyDownloader._download(url, output_dir, audio_format, audio_quality)
        return files[0] if files else None

    @staticmethod
    def download_album(url: str, output_dir: Path, audio_format: str = "mp3", audio_quality: int = 320) -> List[Path]:
        return SpotifyDownloader._download(url, output_dir, audio_format, audio_quality)

    @staticmethod
    def download_playlist(url: str, output_dir: Path, audio_format: str = "mp3", audio_quality: int = 320) -> List[Path]:
        return SpotifyDownloader._download(url, output_dir, audio_format, audio_quality)
