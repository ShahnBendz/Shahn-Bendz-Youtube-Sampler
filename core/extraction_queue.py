import queue
import re
import threading
from pathlib import Path
from typing import Callable

from config import MAX_CONCURRENT_EXTRACTIONS
from core.extractor import extract_clip, get_stream_url
from core.models import ExtractionState, SearchResult
from core.temp_manager import get_temp_path


class ExtractionQueue:
    """
    FIFO extraction pipeline capped at MAX_CONCURRENT_EXTRACTIONS (2) workers.

    Each job runs: get_stream_url → extract_clip → on_complete(result, success).
    on_complete fires from a worker thread — callers must marshal to the UI
    thread themselves (MainWindow uses a Qt bridge signal for this).
    Workers exit cleanly when stop() is called.
    """

    def __init__(self, on_complete: Callable[[SearchResult, bool], None]) -> None:
        self._on_complete = on_complete
        self._q: queue.Queue = queue.Queue()
        self._stop = threading.Event()

        self._workers = [
            threading.Thread(
                target=self._loop,
                name=f'extractor-{i}',
                daemon=True,
            )
            for i in range(MAX_CONCURRENT_EXTRACTIONS)
        ]
        for w in self._workers:
            w.start()

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def enqueue(self, result: SearchResult) -> None:
        """Queue a SearchResult for extraction. Thread-safe."""
        self._q.put(result)

    def stop(self) -> None:
        """Signal all workers to exit after their current job finishes."""
        self._stop.set()
        for _ in self._workers:
            self._q.put(None)  # one sentinel per worker

    # ------------------------------------------------------------------
    # Worker internals
    # ------------------------------------------------------------------

    def _loop(self) -> None:
        while not self._stop.is_set():
            try:
                result = self._q.get(timeout=1.0)
            except queue.Empty:
                continue

            if result is None:
                self._q.task_done()
                break

            try:
                self._process(result)
            except Exception as exc:
                print(f'[extraction_queue] unhandled error for {result.video_id}: {exc}')
                self._on_complete(result, False)
            finally:
                self._q.task_done()

    def _process(self, result: SearchResult) -> None:
        stream_url = get_stream_url(result.video_id)
        if stream_url is None:
            result.extraction_state = ExtractionState.FAILED
            self._on_complete(result, False)
            return

        output_path = _build_output_path(result)
        success = extract_clip(stream_url, result.timestamp, output_path)

        if success:
            result.wav_path = output_path
            result.extraction_state = ExtractionState.READY
        else:
            result.extraction_state = ExtractionState.FAILED

        self._on_complete(result, success)


# ------------------------------------------------------------------
# Helpers
# ------------------------------------------------------------------

def _build_output_path(result: SearchResult) -> Path:
    """Build a filesystem-safe WAV filename in the temp directory."""
    safe_phrase = re.sub(r'[<>:"/\\|?*\s]+', '_', result.phrase).strip('_')[:40]
    filename = f"{safe_phrase}_{result.video_id}_{int(result.timestamp)}.wav"
    return get_temp_path(filename)
