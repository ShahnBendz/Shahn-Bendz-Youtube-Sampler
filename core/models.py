from dataclasses import dataclass, field
from enum import Enum, auto
from pathlib import Path
from typing import Optional


class ExtractionState(Enum):
    PENDING = auto()      # queued, waiting to start
    EXTRACTING = auto()   # ffmpeg subprocess running
    READY = auto()        # WAV confirmed on disk
    FAILED = auto()       # extraction error — card shows unavailable state


@dataclass
class SearchResult:
    video_id: str
    title: str
    channel: str
    timestamp: float          # seconds into source video where phrase appears
    phrase: str
    video_url: str
    wav_path: Optional[Path] = field(default=None)
    extraction_state: ExtractionState = field(default=ExtractionState.PENDING)
