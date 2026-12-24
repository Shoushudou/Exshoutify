import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from detector import Platform, URLDetector
from downloader.spotify import SpotifyDownloader
from downloader.youtube import YouTubeDownloader
from main import MusicDownloader, main
from utils.sanitizer import sanitize_filename, sanitize_path_part


class SanitizerTests(unittest.TestCase):
    def test_removes_path_controls_and_reserved_windows_names(self):
        self.assertEqual(sanitize_filename("../My: Song?"), "My Song")
        self.assertEqual(sanitize_filename("CON"), "_CON")
        self.assertEqual(sanitize_path_part("LPT1"), "_LPT1")

    def test_empty_and_long_names_remain_safe(self):
        self.assertEqual(sanitize_filename("..."), "untitled")
        self.assertEqual(sanitize_path_part(""), "unknown")
        value = sanitize_filename("A" * 40, max_length=20)
        self.assertEqual(len(value), 20)
        self.assertFalse(value.endswith("."))


class URLDetectorTests(unittest.TestCase):
    def test_spotify_resources_and_locale_links(self):
        cases = {
            "https://open.spotify.com/track/3n3Ppam7vgaVa1iaRUc9Lp?si=share": "track",
            "https://open.spotify.com/intl-en/album/3T4tUhGYeRz9D2ObvXZnVJ": "album",
            "https://spotify.com/playlist/37i9dQZF1DXcBWIGoYBM5M": "playlist",
        }
        for url, expected in cases.items():
            with self.subTest(url=url):
                self.assertEqual(URLDetector.detect(url), (Platform.SPOTIFY, expected))

    def test_youtube_video_short_and_playlist(self):
        self.assertEqual(URLDetector.detect("https://youtu.be/abc_DEF-123"), (Platform.YOUTUBE, "video"))
        self.assertEqual(URLDetector.detect("https://www.youtube.com/watch?v=abc_DEF-123&list=PLx"),
                         (Platform.YOUTUBE, "video"))
        self.assertEqual(URLDetector.detect("https://www.youtube.com/playlist?list=PLx"),
                         (Platform.YOUTUBE, "playlist"))
        self.assertEqual(URLDetector.detect("https://youtube.com/shorts/abc_DEF-123"),
                         (Platform.YOUTUBE, "video"))

    def test_rejects_spoofed_and_malformed_urls(self):
        for url in (
            "not a url", "ftp://open.spotify.com/track/abc", "https://spotify.com.evil/track/abc",
            "https://example.com/?next=spotify.com/track/abc", "https://youtube.com/watch?v=",
            "https://open.spotify.com/artist/0000000000000000000000",
            "https://open.spotify.com/track/not-a-spotify-id", "https://youtube.com/watch?v=short", "",
        ):
            with self.subTest(url=url):
                self.assertFalse(URLDetector.is_valid_url(url))
                self.assertEqual(URLDetector.detect(url)[0], Platform.UNKNOWN)


class DownloaderReliabilityTests(unittest.TestCase):
    def make_downloader(self, root):
        return MusicDownloader(output_dir=Path(root), check_dependencies=False)

    def test_output_names_are_unique_without_overwriting_existing_audio(self):
        with tempfile.TemporaryDirectory() as root:
            downloader = self.make_downloader(root)
            source_a = Path(root) / "source-a.mp3"
            source_b = Path(root) / "source-b.mp3"
            source_a.write_bytes(b"first")
            source_b.write_bytes(b"second")
            with patch("main.MetadataProcessor.extract_metadata", return_value={"title": "Track", "artist": "Artist", "album": "Album"}), \
                 patch("main.MetadataProcessor.embed_metadata", return_value=True):
                out_a = downloader._process_downloaded_file(source_a)
                out_b = downloader._process_downloaded_file(source_b)
            self.assertEqual(out_a.read_bytes(), b"first")
            self.assertEqual(out_b.read_bytes(), b"second")
            self.assertNotEqual(out_a, out_b)
            self.assertEqual(out_b.name, "Track (2).mp3")

    def test_parallel_batch_keeps_input_order_and_counts_url_outcomes(self):
        with tempfile.TemporaryDirectory() as root:
            downloader = self.make_downloader(root)
            a = Path(root) / "a.mp3"
            b = Path(root) / "b.mp3"
            a.write_bytes(b"a")
            b.write_bytes(b"b")

            def fake_download(url):
                if url == "failed":
                    return None
                return a if url == "first" else b

            with patch.object(downloader, "download_single", side_effect=fake_download):
                result = downloader.download_batch(["first", "failed", "last"], parallel=True, workers=2)
            self.assertEqual(result, [a, b])
            self.assertEqual(downloader.last_batch_succeeded, 2)
            self.assertEqual(downloader.last_batch_failed, 1)

    def test_spotify_results_exclude_stale_files_and_use_timeout(self):
        with tempfile.TemporaryDirectory() as root:
            output_dir = Path(root)
            stale = output_dir / "old.mp3"
            stale.write_bytes(b"stale")

            def fake_run(command, **kwargs):
                Path(command[4], "new.mp3").write_bytes(b"new")
                self.assertEqual(kwargs["timeout"], 300)
                return SimpleNamespace(returncode=0, stderr="", stdout="")

            with patch("downloader.spotify.subprocess.run", side_effect=fake_run):
                result = SpotifyDownloader.download_album("spotify-url", output_dir)
            self.assertEqual(result, [output_dir / "new.mp3"])
            self.assertNotIn(stale, result)

    def test_parallel_batch_rejects_invalid_worker_count(self):
        with tempfile.TemporaryDirectory() as root:
            downloader = self.make_downloader(root)
            with self.assertRaises(ValueError):
                downloader.download_batch(["anything"], parallel=True, workers=0)
            with self.assertRaises(ValueError):
                downloader.download_batch(["anything"], parallel=True, workers=17)

    def test_youtube_options_prevent_watch_url_playlist_expansion(self):
        options = YouTubeDownloader._options(Path("/tmp/out"), "mp3", 192, playlist=False)
        self.assertTrue(options["noplaylist"])
        self.assertEqual(options["retries"], 3)
        self.assertEqual(options["socket_timeout"], 30)
        playlist_options = YouTubeDownloader._options(Path("/tmp/out"), "flac", 320, playlist=True)
        self.assertFalse(playlist_options["noplaylist"])

    def test_dry_run_classifies_urls_without_external_download(self):
        with patch("main.MusicDownloader") as downloader_class:
            result = main(["https://youtu.be/abc_DEF-123", "--dry-run"])
        self.assertEqual(result, 0)
        downloader_class.assert_not_called()

    def test_parallel_duplicate_titles_reserve_distinct_paths(self):
        from concurrent.futures import ThreadPoolExecutor

        with tempfile.TemporaryDirectory() as root:
            downloader = self.make_downloader(root)
            sources = []
            for name in ("one.mp3", "two.mp3", "three.mp3"):
                source = Path(root) / name
                source.write_text(name, encoding="utf-8")
                sources.append(source)
            with patch("main.MetadataProcessor.extract_metadata", return_value={"title": "Same", "artist": "A", "album": "B"}), \
                 patch("main.MetadataProcessor.embed_metadata", return_value=True):
                with ThreadPoolExecutor(max_workers=3) as pool:
                    outputs = list(pool.map(downloader._process_downloaded_file, sources))
            self.assertEqual(len(set(outputs)), 3)
            self.assertEqual({path.read_text(encoding="utf-8") for path in outputs},
                             {"one.mp3", "two.mp3", "three.mp3"})

    def test_collection_uses_isolated_temporary_workspace_per_request(self):
        with tempfile.TemporaryDirectory() as root:
            downloader = self.make_downloader(root)
            workspace_dirs = []

            def fake_album(url, output_dir, audio_format, audio_quality):
                workspace_dirs.append(output_dir)
                song = output_dir / "download.mp3"
                song.write_bytes(url.encode("utf-8"))
                return [song]

            with patch("main.SpotifyDownloader.download_album", side_effect=fake_album), \
                 patch("main.MetadataProcessor.extract_metadata", return_value={"title": "Song", "artist": "A", "album": "B"}), \
                 patch("main.MetadataProcessor.embed_metadata", return_value=True):
                first = downloader.download_single("https://open.spotify.com/album/3T4tUhGYeRz9D2ObvXZnVJ")
                second = downloader.download_single("https://open.spotify.com/album/37i9dQZF1DXcBWIGoYBM5M")
            self.assertEqual(len(workspace_dirs), 2)
            self.assertNotEqual(workspace_dirs[0], workspace_dirs[1])
            self.assertEqual(first[0].read_bytes(), b"https://open.spotify.com/album/3T4tUhGYeRz9D2ObvXZnVJ")
            self.assertEqual(second[0].read_bytes(), b"https://open.spotify.com/album/37i9dQZF1DXcBWIGoYBM5M")
            self.assertFalse(workspace_dirs[0].exists())
            self.assertFalse(workspace_dirs[1].exists())

    def test_dependency_check_reports_availability_without_starting_a_download(self):
        status = {"ffmpeg": True, "spotdl": False, "yt-dlp": True}
        with patch.object(MusicDownloader, "dependency_status", return_value=status), \
             patch.object(MusicDownloader, "download_single") as download:
            result = main(["--check"])
        self.assertEqual(result, 0)
        download.assert_not_called()

    def test_dry_run_reports_invalid_batch_line(self):
        with tempfile.TemporaryDirectory() as root:
            batch_file = Path(root) / "urls.txt"
            batch_file.write_text("# comment\nhttps://youtu.be/abc_DEF-123\nhttps://example.invalid\n", encoding="utf-8")
            with patch("main.MusicDownloader") as downloader_class:
                result = main(["--batch", str(batch_file), "--dry-run"])
            self.assertEqual(result, 1)
            downloader_class.assert_not_called()


if __name__ == "__main__":
    unittest.main()
