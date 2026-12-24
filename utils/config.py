"""Configuration constants for the application."""
from pathlib import Path

DOWNLOAD_DIR = Path.home() / "Music" / "Downloads"
ORGANIZED_DOWNLOAD_DIR = Path.home() / "Music" / "Organized"
AUDIO_QUALITY = {
    "mp3": {"default": 320, "options": [128, 192, 256, 320]},
    "flac": {"default": "best", "lossless": True},
}
BATCH_CONFIG = {
    "max_workers": 3,
    "queue_mode": True,
    "timeout_per_track": 300,
}
TEMP_DIR = Path.home() / ".exshoutify" / "temp"
LOGS_DIR = Path.home() / ".exshoutify" / "logs"
