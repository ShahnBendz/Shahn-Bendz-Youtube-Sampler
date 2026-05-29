import shutil
import sqlite3
from pathlib import Path
from typing import Optional, TYPE_CHECKING

from config import DB_PATH

if TYPE_CHECKING:
    from core.models import SearchResult

_CREATE_SAMPLES = """
CREATE TABLE IF NOT EXISTS samples (
    id                   INTEGER PRIMARY KEY,
    filename             TEXT    NOT NULL,
    phrase               TEXT    NOT NULL,
    source_url           TEXT,
    source_title         TEXT,
    timestamp_in_source  REAL,
    tag                  TEXT,
    key                  TEXT,
    bpm                  INTEGER,
    file_size            INTEGER,
    date_saved           DATETIME DEFAULT CURRENT_TIMESTAMP,
    file_path            TEXT    NOT NULL
);
"""


def _connect() -> sqlite3.Connection:
    conn = sqlite3.connect(str(DB_PATH))
    conn.row_factory = sqlite3.Row
    return conn


def init_db() -> None:
    with _connect() as conn:
        conn.execute(_CREATE_SAMPLES)
        conn.commit()


def insert_sample(
    filename: str,
    phrase: str,
    source_url: str,
    source_title: str,
    timestamp_in_source: float,
    tag: str,
    key: Optional[str],
    bpm: Optional[int],
    file_size: int,
    file_path: Path,
) -> int:
    sql = """
        INSERT INTO samples
            (filename, phrase, source_url, source_title, timestamp_in_source,
             tag, key, bpm, file_size, file_path)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """
    with _connect() as conn:
        cur = conn.execute(
            sql,
            (filename, phrase, source_url, source_title, timestamp_in_source,
             tag, key, bpm, file_size, str(file_path)),
        )
        conn.commit()
        return cur.lastrowid


def get_samples(
    tag: Optional[str] = None,
    key: Optional[str] = None,
    bpm: Optional[int] = None,
    sort_by: str = "date_saved",
) -> list[sqlite3.Row]:
    conditions: list[str] = []
    params: list = []

    if tag:
        conditions.append("tag = ?")
        params.append(tag)
    if key:
        conditions.append("key = ?")
        params.append(key)
    if bpm is not None:
        conditions.append("bpm = ?")
        params.append(bpm)

    where = ("WHERE " + " AND ".join(conditions)) if conditions else ""
    _safe_sorts = {"date_saved", "tag", "bpm", "key", "phrase"}
    order_col = sort_by if sort_by in _safe_sorts else "date_saved"

    sql = f"SELECT * FROM samples {where} ORDER BY {order_col} DESC"
    with _connect() as conn:
        return conn.execute(sql, params).fetchall()


def delete_sample(sample_id: int) -> None:
    with _connect() as conn:
        conn.execute("DELETE FROM samples WHERE id = ?", (sample_id,))
        conn.commit()


def update_sample_metadata(
    sample_id: int,
    tag: str,
    key: Optional[str],
    bpm: Optional[int],
) -> None:
    with _connect() as conn:
        conn.execute(
            "UPDATE samples SET tag = ?, key = ?, bpm = ? WHERE id = ?",
            (tag, key, bpm, sample_id),
        )
        conn.commit()


def get_all_tags() -> list[str]:
    with _connect() as conn:
        rows = conn.execute(
            "SELECT DISTINCT tag FROM samples WHERE tag IS NOT NULL AND tag != '' ORDER BY tag"
        ).fetchall()
        return [r[0] for r in rows]


def get_all_bpms() -> list[int]:
    with _connect() as conn:
        rows = conn.execute(
            "SELECT DISTINCT bpm FROM samples WHERE bpm IS NOT NULL ORDER BY bpm"
        ).fetchall()
        return [r[0] for r in rows]


def get_sample_by_id(sample_id: int) -> Optional[sqlite3.Row]:
    with _connect() as conn:
        return conn.execute(
            "SELECT * FROM samples WHERE id = ?", (sample_id,)
        ).fetchone()


# ------------------------------------------------------------------
# High-level Database class — passed to UI components
# ------------------------------------------------------------------

class Database:
    """
    Thin object wrapper around module-level db functions.
    Also owns save_sample which combines file move + db insert atomically.
    """

    def __init__(self) -> None:
        init_db()

    # ---- read operations ----

    def get_samples(
        self,
        tag: Optional[str] = None,
        key: Optional[str] = None,
        bpm: Optional[int] = None,
    ) -> list[sqlite3.Row]:
        return get_samples(tag=tag, key=key, bpm=bpm)

    def get_all_tags(self) -> list[str]:
        return get_all_tags()

    def get_all_bpms(self) -> list[int]:
        return get_all_bpms()

    def get_sample_by_id(self, sample_id: int) -> Optional[sqlite3.Row]:
        return get_sample_by_id(sample_id)

    # ---- write operations ----

    def save_sample(
        self,
        result: 'SearchResult',
        tag: str,
        key: Optional[str],
        bpm: Optional[int],
    ) -> int:
        """
        Move WAV from temp/ to library/[tag]/[key]/[bpm]/, insert db record.
        Raises on file-move failure so callers can surface the error.
        """
        from core.temp_manager import _safe_segment, LIBRARY_DIR

        src = result.wav_path
        if src is None or not src.exists():
            raise FileNotFoundError(f"Source WAV not found: {src}")

        tag_seg = _safe_segment(tag)
        key_seg = _safe_segment(key)
        bpm_seg = _safe_segment(str(bpm) if bpm else None)

        dest_dir = LIBRARY_DIR / tag_seg / key_seg / bpm_seg
        dest_dir.mkdir(parents=True, exist_ok=True)
        dest_path = dest_dir / src.name

        # shutil.move handles cross-filesystem moves (temp/ and library/ may differ)
        shutil.move(str(src), str(dest_path))
        result.wav_path = dest_path

        return insert_sample(
            filename=dest_path.name,
            phrase=result.phrase,
            source_url=result.video_url,
            source_title=result.title,
            timestamp_in_source=result.timestamp,
            tag=tag,
            key=key,
            bpm=bpm,
            file_size=dest_path.stat().st_size,
            file_path=dest_path,
        )

    def delete_sample(self, sample_id: int) -> None:
        delete_sample(sample_id)

    def update_sample_metadata(
        self,
        sample_id: int,
        tag: str,
        key: Optional[str],
        bpm: Optional[int],
    ) -> None:
        update_sample_metadata(sample_id, tag, key, bpm)
