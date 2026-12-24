"""Cross-platform helpers for safe file and folder names."""
import re
from pathlib import Path

_INVALID_CHARS = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
_MULTIPLE_SPACES = re.compile(r"\s+")
_WINDOWS_RESERVED = re.compile(r"^(CON|PRN|AUX|NUL|COM[1-9]|LPT[1-9])(?:\..*)?$", re.IGNORECASE)


def _sanitize_component(value: str, max_length: int, empty_fallback: str) -> str:
    value = _INVALID_CHARS.sub("", str(value or ""))
    value = _MULTIPLE_SPACES.sub(" ", value).strip(". ")
    if max_length > 0 and len(value) > max_length:
        value = value[:max_length].rstrip(". ")
    if not value:
        return empty_fallback
    if _WINDOWS_RESERVED.fullmatch(value):
        value = "_" + value
    return value


def sanitize_filename(filename: str, max_length: int = 255) -> str:
    """Remove unsafe characters and reserved names from one filename component."""
    return _sanitize_component(filename, max_length, "untitled")


def sanitize_path_part(path_part: str, max_length: int = 100) -> str:
    """Sanitize one directory name, without allowing path separators through."""
    return _sanitize_component(path_part, max_length, "unknown")


def sanitize_path(path_str: str) -> str:
    """Sanitize each component in a relative path."""
    path = Path(path_str)
    parts = [sanitize_path_part(part) for part in path.parts]
    return str(Path(*parts))
