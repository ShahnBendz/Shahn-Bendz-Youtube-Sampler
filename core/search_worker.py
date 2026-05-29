import re
from concurrent.futures import ThreadPoolExecutor, as_completed
from typing import Optional

import yt_dlp
from PyQt6.QtCore import QThread, pyqtSignal

from config import SEARCH_VIDEO_POOL, TRANSCRIPT_WORKERS
from core.models import SearchResult


def search_youtube_api(phrase: str, max_results: int = 50) -> list[dict]:
    """
    Search YouTube via the Data API v3.

    Returns a list of dicts with keys: id, title, channel.
    Returns an empty list — never raises — on any failure:
      missing/placeholder API key, quota exceeded, network error, etc.
    """
    try:
        import os
        from dotenv import load_dotenv
        load_dotenv()

        api_key = os.getenv('YOUTUBE_API_KEY', '').strip()
        if not api_key or api_key == 'your_key_here':
            print('[search] YouTube API key not set — skipping API search')
            return []

        from googleapiclient.discovery import build
        service = build('youtube', 'v3', developerKey=api_key,
                        cache_discovery=False)

        response = (
            service.search()
            .list(
                q=phrase,
                part='snippet',
                type='video',
                maxResults=max_results,
            )
            .execute()
        )

        results = []
        for item in response.get('items', []):
            video_id = item.get('id', {}).get('videoId')
            snippet = item.get('snippet', {})
            if video_id:
                results.append({
                    'id': video_id,
                    'title': snippet.get('title', 'Unknown Title'),
                    'channel': snippet.get('channelTitle', 'Unknown Channel'),
                })
        return results

    except Exception as exc:
        print(f'[search] YouTube API search failed: {exc}')
        return []


class SearchWorker(QThread):
    """
    Two-phase search pipeline that never blocks the UI thread.

    Phase 1 (sequential): yt-dlp ytsearch returns a pool of video metadata.
    Phase 2 (concurrent): ThreadPoolExecutor checks all transcripts in parallel
                          and emits result_found for each confirmed phrase match.
    """

    result_found = pyqtSignal(object)   # emits SearchResult as each match arrives
    search_complete = pyqtSignal(int)   # emits total match count when all done
    search_failed = pyqtSignal(str)     # emits error message string
    status_update = pyqtSignal(str)     # emits status bar text

    def __init__(self, phrase: str) -> None:
        super().__init__()
        self.phrase = phrase.strip()
        self._cancelled = False

    def cancel(self) -> None:
        """Signal the worker to stop after its current transcript check finishes."""
        self._cancelled = True

    # ------------------------------------------------------------------
    # QThread entry point — runs on the worker thread
    # ------------------------------------------------------------------

    def run(self) -> None:
        try:
            self.status_update.emit(f'searching YouTube for "{self.phrase}"...')

            video_pool = self._fetch_video_pool()

            if self._cancelled:
                return

            if not video_pool:
                self.search_failed.emit(
                    f'No videos found for "{self.phrase}". Try a different phrase.'
                )
                return

            self.status_update.emit(
                f'checking {len(video_pool)} video(s) for transcripts...'
            )

            match_count = self._run_transcript_checks(video_pool)

            if not self._cancelled:
                self.search_complete.emit(match_count)

        except Exception as exc:
            self.search_failed.emit(f'Search error: {exc}')

    # ------------------------------------------------------------------
    # Phase 1 — video pool: YouTube Data API v3 with yt-dlp fallback
    # ------------------------------------------------------------------

    def _fetch_video_pool(self) -> list[dict]:
        # Try YouTube Data API v3 first (higher quota, richer metadata)
        api_results = search_youtube_api(self.phrase, max_results=SEARCH_VIDEO_POOL)
        if api_results:
            return api_results

        # API unavailable (missing key, quota exceeded, any error) — fall back
        print('[search] falling back to yt-dlp search')
        self.status_update.emit(f'searching YouTube for "{self.phrase}" (yt-dlp)...')
        return self._fetch_video_pool_ytdlp()

    def _fetch_video_pool_ytdlp(self) -> list[dict]:
        opts = {
            'quiet': True,
            'no_warnings': True,
            'extract_flat': True,
            'skip_download': True,
        }
        try:
            with yt_dlp.YoutubeDL(opts) as ydl:
                info = ydl.extract_info(
                    f'ytsearch{SEARCH_VIDEO_POOL}:{self.phrase}',
                    download=False,
                )
            entries = info.get('entries') or []
            return [e for e in entries if e and e.get('id')]
        except Exception as exc:
            raise RuntimeError(f'yt-dlp search failed: {exc}') from exc

    # ------------------------------------------------------------------
    # Phase 2 — concurrent transcript checks
    # ------------------------------------------------------------------

    def _run_transcript_checks(self, video_pool: list[dict]) -> int:
        match_count = 0
        with ThreadPoolExecutor(max_workers=TRANSCRIPT_WORKERS) as pool:
            futures = {
                pool.submit(_check_single, video, self.phrase): video
                for video in video_pool
            }
            for future in as_completed(futures):
                if self._cancelled:
                    # Can't hard-kill network I/O threads — just stop processing
                    # results. Remaining futures finish quietly in the background.
                    break
                try:
                    result: Optional[SearchResult] = future.result()
                except Exception:
                    result = None

                if result is not None:
                    match_count += 1
                    self.result_found.emit(result)

        return match_count


# ------------------------------------------------------------------
# Pure functions — safe to call from any thread
# ------------------------------------------------------------------

def _check_single(video: dict, phrase: str) -> Optional[SearchResult]:
    """Fetch transcript for one video and return a SearchResult on match."""
    video_id = video.get('id')
    if not video_id:
        return None

    entries = _fetch_transcript(video_id)
    if entries is None:
        return None

    timestamp = _find_phrase(entries, phrase)
    if timestamp is None:
        return None

    return SearchResult(
        video_id=video_id,
        title=video.get('title') or 'Unknown Title',
        channel=(
            video.get('uploader')
            or video.get('channel')
            or video.get('uploader_id')
            or 'Unknown Channel'
        ),
        timestamp=timestamp,
        phrase=phrase,
        video_url=f'https://www.youtube.com/watch?v={video_id}',
    )


def _fetch_transcript(video_id: str) -> Optional[list[dict]]:
    """
    Fetch English transcript snippets for video_id using youtube-transcript-api 1.x.
    Returns list of {'text': str, 'start': float} dicts, or None on any failure.

    Behaviour:
    - Sleeps a random 0.5–1.5s before each request to avoid triggering rate limits.
    - If TRANSCRIPT_COOKIES_PATH points to a valid Netscape cookie file, authenticates
      the request via a requests.Session — bypasses IP-based blocks.
    """
    import random
    import time
    import http.cookiejar

    import requests as _requests
    from youtube_transcript_api import YouTubeTranscriptApi
    from config import TRANSCRIPT_COOKIES_PATH

    # Space out requests to avoid looking like a bot
    time.sleep(random.uniform(0.5, 1.5))

    try:
        # Build http_client — use cookies if a valid path is configured
        session = _requests.Session()
        cookies_path = TRANSCRIPT_COOKIES_PATH
        if cookies_path:
            from pathlib import Path
            p = Path(cookies_path)
            if p.exists():
                jar = http.cookiejar.MozillaCookieJar(str(p))
                try:
                    jar.load(ignore_discard=True, ignore_expires=True)
                    session.cookies = jar
                    print(f'[transcript] using cookies from {p.name}')
                except Exception as cookie_exc:
                    print(f'[transcript] could not load cookies ({cookie_exc}), continuing without')

        api = YouTubeTranscriptApi(http_client=session)
        transcript = api.fetch(video_id, languages=('en', 'en-US', 'en-GB', 'en-AU'))
        return [{'text': s.text, 'start': s.start} for s in transcript]

    except Exception:
        return None


def _find_phrase(entries: list[dict], phrase: str) -> Optional[float]:
    """
    Search for phrase across all transcript entries.
    Returns timestamp (seconds) of the entry containing the first match, or None.

    Strategy: build a flat normalized string with a char-offset→timestamp map,
    then do a single substring search. This handles phrases that span word
    boundaries within a single transcript entry correctly.
    """
    if not entries or not phrase:
        return None

    full_text = ""
    # Each segment records where in full_text it starts and its timestamp
    segments: list[tuple[int, float]] = []

    for entry in entries:
        text = entry.get('text', '').replace('\n', ' ')
        segments.append((len(full_text), float(entry.get('start', 0.0))))
        full_text += text + ' '

    needle = _normalize(phrase)
    haystack = _normalize(full_text)

    pos = haystack.find(needle)
    if pos == -1:
        return None

    # Walk segments to find the one whose char_start is <= pos
    matched_ts = 0.0
    for char_start, ts in segments:
        if char_start <= pos:
            matched_ts = ts
        else:
            break

    return matched_ts


def _normalize(text: str) -> str:
    """Lowercase and collapse all whitespace for consistent phrase matching."""
    return re.sub(r'\s+', ' ', text.lower().strip())
