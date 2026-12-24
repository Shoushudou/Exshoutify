"""YouTube audio downloader backed by yt-dlp."""
from pathlib import Path
from typing import List, Optional

from utils.config import BATCH_CONFIG
from utils.logger import logger


class YouTubeDownloader:
    """Download YouTube videos and playlists as tagged audio files."""

    @staticmethod
    def check_ytdlp() -> bool:
        try:
            import yt_dlp  # noqa: F401
            return True
        except Exception:
            return False

    @staticmethod
    def _options(output_dir: Path, audio_format: str, audio_quality: int, *, playlist: bool) -> dict:
        options = {
            "format": "bestaudio/best",
            "outtmpl": str(output_dir / "%(title)s.%(ext)s"),
            "writethumbnail": True,
            "postprocessors": [
                {"key": "FFmpegExtractAudio", "preferredcodec": audio_format.lower(),
                 "preferredquality": str(audio_quality)},
                {"key": "FFmpegMetadata", "add_metadata": True},
                {"key": "EmbedThumbnail"},
            ],
            "quiet": True,
            "no_warnings": True,
            "noplaylist": not playlist,
            "socket_timeout": 30,
            "retries": 3,
            "fragment_retries": 3,
            "extractor_retries": 2,
        }
        return options

    @staticmethod
    def _download(url: str, output_dir: Path, audio_format: str, audio_quality: int, *, playlist: bool) -> List[Path]:
        output_dir.mkdir(parents=True, exist_ok=True)
        audio_format = audio_format.lower()
        before = set(output_dir.glob(f"*.{audio_format}"))
        try:
            import yt_dlp
            options = YouTubeDownloader._options(output_dir, audio_format, audio_quality, playlist=playlist)
            with yt_dlp.YoutubeDL(options) as ydl:
                ydl.download([url])
        except ImportError:
            logger.error("yt-dlp is not installed. Install it with: python -m pip install yt-dlp")
            return []
        except Exception as exc:
            logger.error("yt-dlp download failed: %s", exc)
            return []
        return sorted((path for path in output_dir.glob(f"*.{audio_format}") if path not in before), key=lambda p: p.name.casefold())

    @staticmethod
    def download_video(url: str, output_dir: Path, audio_format: str = "mp3", audio_quality: int = 320) -> Optional[Path]:
        files = YouTubeDownloader._download(url, output_dir, audio_format, audio_quality, playlist=False)
        return files[0] if files else None

    @staticmethod
    def download_playlist(url: str, output_dir: Path, audio_format: str = "mp3", audio_quality: int = 320) -> List[Path]:
        return YouTubeDownloader._download(url, output_dir, audio_format, audio_quality, playlist=True)
