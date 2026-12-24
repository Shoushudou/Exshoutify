"""Recognize supported Spotify and YouTube URLs without loose substring matches."""
import re
from enum import Enum
from typing import Optional, Tuple
from urllib.parse import parse_qs, urlsplit

from utils.logger import logger


class Platform(Enum):
    SPOTIFY = "spotify"
    YOUTUBE = "youtube"
    UNKNOWN = "unknown"


class URLDetector:
    """Classify canonical web links from Spotify and YouTube."""

    SPOTIFY_HOSTS = {"open.spotify.com", "spotify.com", "www.spotify.com"}
    SPOTIFY_ID = re.compile(r"^[A-Za-z0-9]{22}$")
    YOUTUBE_VIDEO_ID = re.compile(r"^[A-Za-z0-9_-]{11}$")
    YOUTUBE_PLAYLIST_ID = re.compile(r"^[A-Za-z0-9_-]+$")
    YOUTUBE_HOSTS = {
        "youtube.com", "www.youtube.com", "m.youtube.com", "music.youtube.com",
        "youtu.be", "www.youtu.be", "youtube-nocookie.com", "www.youtube-nocookie.com",
    }

    @classmethod
    def detect(cls, url: str) -> Tuple[Platform, Optional[str]]:
        """Return ``(platform, content_type)`` for a supported HTTP(S) URL."""
        try:
            parsed = urlsplit((url or "").strip())
            if parsed.scheme.lower() not in {"http", "https"} or not parsed.hostname:
                return Platform.UNKNOWN, None
            host = parsed.hostname.lower().rstrip(".")
            parts = [part for part in parsed.path.split("/") if part]

            if host in cls.SPOTIFY_HOSTS:
                # Spotify's locale-prefixed links look like /intl-en/track/<id>.
                if parts and parts[0].startswith("intl-"):
                    parts = parts[1:]
                if (len(parts) == 2 and parts[0] in {"track", "album", "playlist"}
                        and cls.SPOTIFY_ID.fullmatch(parts[1])):
                    return Platform.SPOTIFY, parts[0]
                return Platform.UNKNOWN, None

            if host in cls.YOUTUBE_HOSTS:
                query = parse_qs(parsed.query)
                if host.endswith("youtu.be"):
                    is_video = len(parts) == 1 and cls.YOUTUBE_VIDEO_ID.fullmatch(parts[0])
                    return (Platform.YOUTUBE, "video") if is_video else (Platform.UNKNOWN, None)
                if parts and parts[0] == "playlist":
                    playlist_id = query.get("list", [""])[0]
                    is_playlist = len(parts) == 1 and cls.YOUTUBE_PLAYLIST_ID.fullmatch(playlist_id)
                    return (Platform.YOUTUBE, "playlist") if is_playlist else (Platform.UNKNOWN, None)
                if len(parts) == 2 and parts[0] in {"shorts", "embed", "live"} and cls.YOUTUBE_VIDEO_ID.fullmatch(parts[1]):
                    return Platform.YOUTUBE, "video"
                if (parts == ["watch"] and query.get("v")
                        and cls.YOUTUBE_VIDEO_ID.fullmatch(query["v"][0])):
                    # A watch URL with a list parameter still means the selected video.
                    return Platform.YOUTUBE, "video"
                return Platform.UNKNOWN, None
        except (TypeError, ValueError):
            pass

        logger.debug("Unsupported URL: %s", url)
        return Platform.UNKNOWN, None

    @classmethod
    def is_valid_url(cls, url: str) -> bool:
        """Return whether the URL resolves to a supported content type."""
        platform, content_type = cls.detect(url)
        return platform != Platform.UNKNOWN and content_type is not None

    @classmethod
    def _get_spotify_content_type(cls, url: str) -> str:
        platform, content_type = cls.detect(url)
        return content_type if platform == Platform.SPOTIFY and content_type else "unknown"

    @classmethod
    def _get_youtube_content_type(cls, url: str) -> str:
        platform, content_type = cls.detect(url)
        return content_type if platform == Platform.YOUTUBE and content_type else "unknown"
