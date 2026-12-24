"""Exshoutify: a resilient command-line music downloader for Spotify and YouTube."""
import argparse
import os
import shutil
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import List, Optional, Union

from detector import Platform, URLDetector
from downloader.spotify import SpotifyDownloader
from downloader.youtube import YouTubeDownloader
from processor.converter import AudioConverter
from processor.metadata import MetadataProcessor
from utils.config import BATCH_CONFIG, DOWNLOAD_DIR, ORGANIZED_DOWNLOAD_DIR
from utils.logger import logger
from utils.sanitizer import sanitize_filename, sanitize_path_part

DownloadResult = Union[Path, List[Path], None]


class MusicDownloader:
    """Coordinate per-URL downloads, metadata processing, and safe output placement."""

    def __init__(self, quality: int = 320, audio_format: str = "mp3", organize: bool = False,
                 output_dir: Optional[Path] = None, check_dependencies: bool = True):
        if quality not in (128, 192, 256, 320):
            raise ValueError("MP3 quality must be one of 128, 192, 256, or 320 kbps")
        if audio_format.lower() not in {"mp3", "flac"}:
            raise ValueError("Audio format must be mp3 or flac")

        self.quality = quality
        self.audio_format = audio_format.lower()
        self.organize = organize
        self.output_dir = Path(output_dir) if output_dir else (ORGANIZED_DOWNLOAD_DIR if organize else DOWNLOAD_DIR)
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.last_batch_total = 0
        self.last_batch_succeeded = 0
        self.last_batch_failed = 0
        if check_dependencies:
            self._check_dependencies()

    @staticmethod
    def dependency_status() -> dict:
        """Return installed status for required tools and both download backends."""
        return {
            "ffmpeg": AudioConverter.check_ffmpeg(),
            "spotdl": SpotifyDownloader.check_spotdl(),
            "yt-dlp": YouTubeDownloader.check_ytdlp(),
        }

    def _check_dependencies(self) -> None:
        status = self.dependency_status()
        if not status["ffmpeg"]:
            raise RuntimeError("FFmpeg is required. Install it with 'pkg install ffmpeg' (Termux) or your OS package manager.")
        if not status["spotdl"]:
            logger.warning("spotdl is missing; Spotify downloads will be unavailable")
        if not status["yt-dlp"]:
            logger.warning("yt-dlp is missing; YouTube downloads will be unavailable")

    def download_single(self, url: str) -> DownloadResult:
        """Download one URL, returning a path for one item, a list for collections, or None."""
        platform, content_type = URLDetector.detect(url)
        if platform == Platform.UNKNOWN or content_type is None:
            logger.error("Unsupported or malformed URL: %s", url)
            return None
        logger.info("Processing %s %s", platform.value, content_type)

        if platform == Platform.SPOTIFY:
            return self._download_spotify(url, content_type)
        return self._download_youtube(url, content_type)

    def _process_many(self, files: List[Path]) -> List[Path]:
        results = []
        for file_path in files:
            result = self._process_downloaded_file(file_path)
            if result:
                results.append(result)
        return results

    def _download_spotify(self, url: str, content_type: str) -> DownloadResult:
        with tempfile.TemporaryDirectory(prefix=".exshoutify-", dir=str(self.output_dir)) as tmp:
            temp_dir = Path(tmp)
            if content_type == "track":
                file_path = SpotifyDownloader.download_track(url, temp_dir, self.audio_format, self.quality)
                return self._process_downloaded_file(file_path)
            if content_type == "album":
                files = SpotifyDownloader.download_album(url, temp_dir, self.audio_format, self.quality)
                return self._process_many(files)
            if content_type == "playlist":
                files = SpotifyDownloader.download_playlist(url, temp_dir, self.audio_format, self.quality)
                return self._process_many(files)
        return None

    def _download_youtube(self, url: str, content_type: str) -> DownloadResult:
        with tempfile.TemporaryDirectory(prefix=".exshoutify-", dir=str(self.output_dir)) as tmp:
            temp_dir = Path(tmp)
            if content_type == "video":
                file_path = YouTubeDownloader.download_video(url, temp_dir, self.audio_format, self.quality)
                return self._process_downloaded_file(file_path)
            if content_type == "playlist":
                files = YouTubeDownloader.download_playlist(url, temp_dir, self.audio_format, self.quality)
                return self._process_many(files)
        return None

    @staticmethod
    def _reserve_unique_path(path: Path) -> Path:
        """Atomically reserve a non-existing destination so concurrent jobs never clobber."""
        index = 1
        while True:
            suffix = "" if index == 1 else " ({})".format(index)
            candidate = path.with_name("{}{}{}".format(path.stem, suffix, path.suffix))
            try:
                descriptor = os.open(str(candidate), os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o666)
            except FileExistsError:
                index += 1
            else:
                os.close(descriptor)
                return candidate

    def _process_downloaded_file(self, file_path: Optional[Path]) -> Optional[Path]:
        if not file_path or not Path(file_path).is_file():
            logger.error("Downloaded file not found")
            return None
        file_path = Path(file_path)
        reserved_path = None
        moved = False
        try:
            logger.info("Processing: %s", file_path.name)
            metadata = MetadataProcessor.extract_metadata(file_path)
            title = sanitize_filename(metadata.get("title") or file_path.stem, max_length=240)
            extension = "." + self.audio_format
            if self.organize:
                artist = sanitize_path_part(metadata.get("artist") or "Unknown Artist")
                album = sanitize_path_part(metadata.get("album") or "Unknown Album")
                target = self.output_dir / artist / album / (title + extension)
            else:
                target = self.output_dir / (title + extension)
            target.parent.mkdir(parents=True, exist_ok=True)

            reserved_path = self._reserve_unique_path(target)
            shutil.move(str(file_path), str(reserved_path))
            moved = True
            MetadataProcessor.embed_metadata(reserved_path, metadata)
            logger.info("Saved: %s", reserved_path)
            return reserved_path
        except Exception as exc:
            if reserved_path is not None and not moved:
                try:
                    reserved_path.unlink(missing_ok=True)
                except OSError:
                    pass
            logger.error("Could not process %s: %s", file_path.name, exc)
            return None

    @staticmethod
    def _as_paths(result: DownloadResult) -> List[Path]:
        if isinstance(result, Path):
            return [result]
        if isinstance(result, list):
            return [path for path in result if isinstance(path, Path) and path.is_file()]
        return []

    def download_batch(self, urls: List[str], parallel: bool = False, workers: Optional[int] = None) -> List[Path]:
        """Download URLs and preserve input order in the returned file list."""
        clean_urls = [url.strip() for url in urls if url and url.strip()]
        self.last_batch_total = len(clean_urls)
        self.last_batch_succeeded = 0
        self.last_batch_failed = 0
        results_by_index = {}

        if parallel and clean_urls:
            worker_count = workers if workers is not None else BATCH_CONFIG.get("max_workers", 3)
            if worker_count < 1 or worker_count > 16:
                raise ValueError("workers must be between 1 and 16")
            logger.info("Starting %d URLs with %d workers", len(clean_urls), worker_count)
            with ThreadPoolExecutor(max_workers=worker_count) as executor:
                futures = {executor.submit(self.download_single, url): (index, url)
                           for index, url in enumerate(clean_urls)}
                for future in as_completed(futures):
                    index, url = futures[future]
                    try:
                        results_by_index[index] = self._as_paths(future.result())
                    except Exception as exc:
                        logger.error("Download failed for %s: %s", url, exc)
                        results_by_index[index] = []
        else:
            for index, url in enumerate(clean_urls):
                logger.info("[%d/%d] Downloading", index + 1, len(clean_urls))
                try:
                    results_by_index[index] = self._as_paths(self.download_single(url))
                except Exception as exc:
                    logger.error("Download failed for %s: %s", url, exc)
                    results_by_index[index] = []

        all_files = []
        for index in range(len(clean_urls)):
            paths = results_by_index.get(index, [])
            if paths:
                self.last_batch_succeeded += 1
                all_files.extend(paths)
            else:
                self.last_batch_failed += 1
        logger.info("Batch complete: %d/%d URL(s) succeeded, %d file(s) saved",
                    self.last_batch_succeeded, self.last_batch_total, len(all_files))
        return all_files


def _read_batch_file(batch_file: Path) -> List[str]:
    with batch_file.open("r", encoding="utf-8-sig") as stream:
        return [line.strip() for line in stream if line.strip() and not line.lstrip().startswith("#")]


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        description="Download and organize audio from Spotify and YouTube.",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="Examples:\n"
               "  exshoutify 'https://open.spotify.com/track/3n3Ppam7vgaVa1iaRUc9Lp'\n"
               "  exshoutify 'https://youtu.be/dQw4w9WgXcQ' --format flac\n"
               "  exshoutify --batch urls.txt --parallel --workers 4 --organize\n"
               "  exshoutify --check",
    )
    parser.add_argument("url", nargs="?", help="Spotify track/album/playlist or YouTube video/playlist URL")
    parser.add_argument("--batch", metavar="FILE", help="Read one URL per line; lines starting with # are ignored")
    parser.add_argument("--quality", type=int, choices=[128, 192, 256, 320], default=320,
                        help="MP3 bitrate in kbps (default: 320; ignored for FLAC)")
    parser.add_argument("--format", choices=["mp3", "flac"], default="mp3", help="Output audio format")
    parser.add_argument("--organize", action="store_true", help="Save under Artist/Album folders")
    parser.add_argument("--parallel", action="store_true", help="Download batch URLs concurrently")
    parser.add_argument("--workers", type=int, default=BATCH_CONFIG.get("max_workers", 3),
                        help="Concurrent URL downloads, 1–16 (default: %(default)s)")
    parser.add_argument("--output", type=Path, help="Destination folder (overrides the default)")
    parser.add_argument("--dry-run", action="store_true", help="Validate and classify URLs without downloading")
    parser.add_argument("--check", action="store_true", help="Check FFmpeg, spotdl, and yt-dlp, then exit")
    parser.add_argument("--version", action="version", version="Exshoutify 2.0.0")
    return parser


def main(argv: Optional[List[str]] = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)
    if args.check:
        if args.url or args.batch or args.dry_run:
            parser.error("--check cannot be combined with a URL, --batch, or --dry-run")
        status = MusicDownloader.dependency_status()
        for name, installed in status.items():
            logger.info("%s: %s", name, "available" if installed else "missing")
        if not status["ffmpeg"]:
            logger.error("Install FFmpeg to enable audio post-processing")
            return 1
        if not (status["spotdl"] or status["yt-dlp"]):
            logger.error("Install spotdl and/or yt-dlp to enable a download backend")
            return 1
        return 0

    if args.url and args.batch:
        parser.error("provide either a URL or --batch, not both")
    if args.parallel and not args.batch:
        parser.error("--parallel can only be used with --batch")
    if args.workers < 1 or args.workers > 16:
        parser.error("--workers must be between 1 and 16")

    urls = []
    if args.url:
        urls = [args.url]
    elif args.batch:
        batch_file = Path(args.batch)
        if not batch_file.is_file():
            logger.error("Batch file not found: %s", batch_file)
            return 1
        try:
            urls = _read_batch_file(batch_file)
        except (OSError, UnicodeError) as exc:
            logger.error("Could not read batch file: %s", exc)
            return 1
        if not urls:
            logger.error("No URLs found in batch file")
            return 1
    else:
        parser.print_help()
        return 0

    invalid = [url for url in urls if not URLDetector.is_valid_url(url)]
    if args.dry_run:
        for url in urls:
            platform, content_type = URLDetector.detect(url)
            if platform == Platform.UNKNOWN:
                print("INVALID  {}".format(url))
            else:
                print("{} {}  {}".format(platform.value.upper(), content_type, url))
        return 1 if invalid else 0

    if invalid:
        for url in invalid:
            logger.error("Skipping invalid URL: %s", url)
        urls = [url for url in urls if URLDetector.is_valid_url(url)]
        if not urls:
            return 1

    try:
        downloader = MusicDownloader(args.quality, args.format, args.organize, args.output)
        if args.batch:
            files = downloader.download_batch(urls, args.parallel, args.workers)
            if invalid:
                downloader.last_batch_failed += len(invalid)
                downloader.last_batch_total += len(invalid)
            logger.info("Result: %d file(s) saved, %d/%d URL(s) failed",
                        len(files), downloader.last_batch_failed, downloader.last_batch_total)
            return 1 if downloader.last_batch_failed else 0

        files = MusicDownloader._as_paths(downloader.download_single(urls[0]))
        if files:
            logger.info("Download complete: %d file(s) saved", len(files))
            return 0
        logger.error("Download failed")
        return 1
    except KeyboardInterrupt:
        logger.warning("Download cancelled")
        return 130
    except (RuntimeError, ValueError) as exc:
        logger.error("%s", exc)
        return 1
    except Exception as exc:
        logger.exception("Unexpected failure: %s", exc)
        return 1


if __name__ == "__main__":
    sys.exit(main())
