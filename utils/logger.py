"""Small, safe console + file logger for Exshoutify."""
import logging
import sys
from pathlib import Path

from utils.config import LOGS_DIR


class _ColorFormatter(logging.Formatter):
    COLORS = {
        "DEBUG": "\033[36m", "INFO": "\033[32m", "WARNING": "\033[33m",
        "ERROR": "\033[31m", "CRITICAL": "\033[1;31m",
    }

    def format(self, record):
        # Use a copy so color codes never leak into the file handler's record.
        clone = logging.makeLogRecord(record.__dict__.copy())
        color = self.COLORS.get(clone.levelname, "")
        clone.levelname = f"{color}{clone.levelname}\033[0m" if color and sys.stderr.isatty() else clone.levelname
        return super().format(clone)


logger = logging.getLogger("exshoutify")
logger.setLevel(logging.DEBUG)
logger.propagate = False

if not logger.handlers:
    Path(LOGS_DIR).mkdir(parents=True, exist_ok=True)
    file_handler = logging.FileHandler(Path(LOGS_DIR) / "exshoutify.log", encoding="utf-8")
    file_handler.setLevel(logging.DEBUG)
    file_handler.setFormatter(logging.Formatter(
        "%(asctime)s - %(name)s - %(levelname)s - %(message)s", "%Y-%m-%d %H:%M:%S"
    ))

    console_handler = logging.StreamHandler(sys.stderr)
    console_handler.setLevel(logging.INFO)
    console_handler.setFormatter(_ColorFormatter("[%(levelname)s] %(message)s"))
    logger.addHandler(file_handler)
    logger.addHandler(console_handler)
