import sys
from pathlib import Path

APP_NAME = "Shahn Bendz YouTube Sampler"
APP_VERSION = "1.0.0"

# --- Filesystem ---
BASE_DIR = Path.home() / "CrateDigger"
LIBRARY_DIR = BASE_DIR / "library"
TEMP_DIR = BASE_DIR / "temp"
DB_PATH = BASE_DIR / "library.db"

# --- Audio ---
SAMPLE_RATE = 44100
CHANNELS = 2
CLIP_DURATION = 5.0
CLIP_BEFORE = 2.5
FADE_DURATION = 0.01  # 10ms, applied at both ends

# --- Search ---
SEARCH_RESULTS_PER_PAGE = 10
SEARCH_VIDEO_POOL = 30
TRANSCRIPT_WORKERS = 2
MAX_CONCURRENT_EXTRACTIONS = 2

# --- Transcript cookies ---
# Set to a path string to use browser cookies for transcript requests.
# Export cookies from Chrome/Firefox using a "Get cookies.txt" extension,
# save as e.g. ~/yt_cookies.txt, then set this to that path.
# Leave as None to make unauthenticated requests.
# Resolve cookies path for both frozen .exe and source-mode runs.
# Frozen: PyInstaller extracts --add-data files to sys._MEIPASS.
# Source:  cookies live next to this file in the project root.
def _resolve_cookies_path() -> str | None:
    if getattr(sys, 'frozen', False):
        candidate = Path(sys._MEIPASS) / 'youtube_cookies.txt'
    else:
        candidate = Path(__file__).parent / 'youtube_cookies.txt'
    return str(candidate) if candidate.exists() else None

TRANSCRIPT_COOKIES_PATH: str | None = _resolve_cookies_path()

# --- Colors ---
COLOR_BG = "#0D0D0D"
COLOR_SURFACE = "#1A1A1A"
COLOR_ACCENT = "#E8FF00"
COLOR_TEXT_PRIMARY = "#F0F0F0"
COLOR_TEXT_SECONDARY = "#666666"
COLOR_BORDER = "#2A2A2A"

# --- UI ---
WINDOW_WIDTH = 900
WINDOW_MIN_HEIGHT = 600
FONT_FAMILY = '"JetBrains Mono", "Space Mono", "Courier New", monospace'

# --- Musical keys for save dialog ---
MUSICAL_KEYS = [
    "C Major", "C Minor", "C# Major", "C# Minor",
    "D Major", "D Minor", "D# Major", "D# Minor",
    "E Major", "E Minor",
    "F Major", "F Minor", "F# Major", "F# Minor",
    "G Major", "G Minor", "G# Major", "G# Minor",
    "A Major", "A Minor", "A# Major", "A# Minor",
    "B Major", "B Minor",
    "Unknown",
]
