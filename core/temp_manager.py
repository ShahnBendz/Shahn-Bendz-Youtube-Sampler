import time
from pathlib import Path
from typing import Optional

from config import BASE_DIR, LIBRARY_DIR, TEMP_DIR

_TEMP_MAX_AGE = 24 * 60 * 60  # 24 hours in seconds


def ensure_dirs() -> None:
    """Create all required app directories if they don't exist."""
    for directory in (BASE_DIR, LIBRARY_DIR, TEMP_DIR):
        directory.mkdir(parents=True, exist_ok=True)


def purge_stale_temp_files() -> int:
    """Delete temp files older than 24 hours. Returns count removed."""
    if not TEMP_DIR.exists():
        return 0

    cutoff = time.time() - _TEMP_MAX_AGE
    removed = 0
    for entry in TEMP_DIR.iterdir():
        if not entry.is_file():
            continue
        try:
            if entry.stat().st_mtime < cutoff:
                entry.unlink()
                removed += 1
        except OSError:
            pass  # already gone or permission error — not fatal
    return removed


def get_temp_path(filename: str) -> Path:
    """Return an absolute path inside the temp directory for a given filename."""
    return TEMP_DIR / filename


def get_library_path(
    tag: Optional[str],
    key: Optional[str],
    bpm: Optional[int],
    filename: str,
) -> Path:
    """
    Build the nested library path: library/<tag>/<key>/<bpm>/<filename>
    Uses 'unknown' as a fallback for any missing segment.
    """
    tag_seg = _safe_segment(tag)
    key_seg = _safe_segment(key)
    bpm_seg = _safe_segment(str(bpm) if bpm else None)
    return LIBRARY_DIR / tag_seg / key_seg / bpm_seg / filename


def _safe_segment(value: Optional[str]) -> str:
    """Sanitize a path segment — strip slashes and fall back to 'unknown'."""
    if not value or not value.strip():
        return "unknown"
    return value.strip().replace("/", "_").replace("\\", "_").replace(":", "_")
