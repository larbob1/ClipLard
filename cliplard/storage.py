"""Persistent local metadata storage; never stores credentials."""
import os
import sqlite3
import sys
from contextlib import contextmanager
from pathlib import Path

def default_data_dir() -> Path:
    if sys.platform == "win32":
        return Path(os.environ.get("LOCALAPPDATA") or Path.home() / "AppData" / "Local") / "ClipLard"
    return Path(os.environ.get("XDG_DATA_HOME") or Path.home() / ".local" / "share") / "cliplard"

@contextmanager
def database(data_dir: Path):
    data_dir.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(data_dir / "cliplard.sqlite3")
    try:
        conn.execute("PRAGMA journal_mode=WAL")
        conn.execute("""CREATE TABLE IF NOT EXISTS source_videos (
            path TEXT PRIMARY KEY,
            size_bytes INTEGER NOT NULL,
            mtime_ns INTEGER NOT NULL,
            rights_status TEXT NOT NULL DEFAULT 'unverified'
                CHECK (rights_status IN ('unverified','approved','revoked'))
        )""")
        with conn:
            yield conn
    finally:
        conn.close()

def register_candidate(conn: sqlite3.Connection, path: Path) -> None:
    stat = path.stat()
    conn.execute("""INSERT INTO source_videos(path, size_bytes, mtime_ns)
        VALUES (?, ?, ?) ON CONFLICT(path) DO UPDATE SET
        rights_status = CASE
          WHEN size_bytes != excluded.size_bytes OR mtime_ns != excluded.mtime_ns
          THEN 'unverified' ELSE rights_status END,
        size_bytes = excluded.size_bytes, mtime_ns = excluded.mtime_ns""",
        (str(path), stat.st_size, stat.st_mtime_ns))
