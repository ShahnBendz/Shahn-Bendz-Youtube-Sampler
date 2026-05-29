import shutil
import subprocess
import sys
from pathlib import Path
from typing import Optional

import yt_dlp

from config import CLIP_BEFORE, CLIP_DURATION, FADE_DURATION


def get_ffmpeg_path() -> str:
    """
    Resolve the ffmpeg binary path with this precedence:
      1. PyInstaller bundle  (sys.frozen == True, binary next to _MEIPASS)
      2. Bundled assets/ffmpeg/ffmpeg.exe  (running from source with assets/)
      3. System PATH  (user has ffmpeg installed globally)
    """
    if getattr(sys, 'frozen', False):
        return str(Path(sys._MEIPASS) / 'assets' / 'ffmpeg' / 'ffmpeg.exe')

    bundled = Path(__file__).parent.parent / 'assets' / 'ffmpeg' / 'ffmpeg.exe'
    if bundled.exists():
        return str(bundled)

    return 'ffmpeg'


def get_stream_url(video_id: str) -> Optional[str]:
    """
    Use yt-dlp to resolve the raw audio stream URL for video_id.
    No file is downloaded. Returns the URL string or None on any failure.
    """
    opts = {
        # Prefer webm/opus — better network-seek semantics than m4a.
        # m4a moov atom is often at end of file, forcing ffmpeg to
        # buffer nearly the full stream before it can seek.
        'format': 'bestaudio[ext=webm]/bestaudio[ext=opus]/bestaudio/best',
        'quiet': True,
        'no_warnings': True,
        'skip_download': True,
        'noplaylist': True,
    }
    try:
        watch_url = f'https://www.youtube.com/watch?v={video_id}'
        with yt_dlp.YoutubeDL(opts) as ydl:
            info = ydl.extract_info(watch_url, download=False)

        stream_url = info.get('url')
        if not stream_url:
            for fmt in reversed(info.get('formats', [])):
                if fmt.get('url') and fmt.get('acodec') != 'none':
                    stream_url = fmt['url']
                    break

        if not stream_url:
            print(f'[extractor] no stream URL resolved for {video_id}')
            return None

        return stream_url

    except Exception as exc:
        print(f'[extractor] get_stream_url failed for {video_id}: {exc}')
        return None


def extract_clip(
    stream_url: str,
    timestamp: float,
    output_path: Path,
) -> bool:
    """
    Surgically extract a 5-second WAV clip from stream_url centered on timestamp.

    Seeks to (timestamp - 2.5s) using input-side -ss (fast network seek),
    reads 5 seconds, applies 10ms micro-fades, outputs 44100Hz s16 stereo WAV.
    Uses subprocess.Popen directly — never ffmpeg-python.

    Returns True only when:
      - ffmpeg exits with code 0
      - output file exists on disk
      - file size exceeds 1000 bytes

    Returns False and logs stderr on any other outcome.
    """
    ffmpeg = get_ffmpeg_path()

    # Verify the binary is reachable before spawning a subprocess
    if not Path(ffmpeg).is_absolute():
        # bare name — must be on PATH
        if shutil.which(ffmpeg) is None:
            print(f'[extractor] ffmpeg not found (tried: {ffmpeg})')
            return False
    elif not Path(ffmpeg).exists():
        print(f'[extractor] bundled ffmpeg missing: {ffmpeg}')
        return False

    start = max(0.0, timestamp - CLIP_BEFORE)
    fade_out_start = CLIP_DURATION - FADE_DURATION  # 4.99s

    cmd = [
        ffmpeg,
        '-ss', str(start),
        '-i', stream_url,
        '-t', str(CLIP_DURATION),
        '-af', (
            f'afade=t=in:ss=0:d={FADE_DURATION},'
            f'afade=t=out:st={fade_out_start}:d={FADE_DURATION}'
        ),
        '-ar', '44100',
        '-ac', '2',
        '-sample_fmt', 's16',
        str(output_path),
        '-y',
    ]

    try:
        proc = subprocess.Popen(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
        )
        try:
            _, stderr = proc.communicate(timeout=60)
        except subprocess.TimeoutExpired:
            proc.kill()
            proc.communicate()
            print(f'[extractor] ffmpeg timed out (60s) for {output_path.name}')
            return False

        if proc.returncode != 0:
            print(
                f'[extractor] ffmpeg rc={proc.returncode} for {output_path.name}:\n'
                + stderr.decode('utf-8', errors='replace')
            )
            return False

        if not output_path.exists():
            print(f'[extractor] output file missing: {output_path}')
            return False

        size = output_path.stat().st_size
        if size <= 1000:
            print(f'[extractor] output too small ({size}B): {output_path.name}')
            return False

        return True

    except FileNotFoundError:
        print(f'[extractor] ffmpeg binary not found: {ffmpeg}')
        return False
    except Exception as exc:
        print(f'[extractor] extract_clip unexpected error: {exc}')
        return False
