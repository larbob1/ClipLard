"""Existing-database-only connection for legacy offline publication inspections."""
from contextlib import closing,contextmanager
from pathlib import Path
import sqlite3
import stat

from .backup import DB_NAME
from .database_health import MAX_BYTES
from .migrations import SCHEMA_VERSION


@contextmanager
def database(data_dir):
    """No initialization, migration, journal-mode change or logical writes.

    SQLite may use WAL shared-memory bookkeeping. This is not an immutable
    filesystem snapshot and does not claim protection against concurrent changes.
    """
    with _existing(data_dir,writable=False) as conn:
        yield conn


@contextmanager
def confirmed_write_database(data_dir):
    """Existing current-schema connection for explicitly confirmed draft creation."""
    with _existing(data_dir,writable=True) as conn:
        yield conn


@contextmanager
def _existing(data_dir,*,writable):
    path=Path(data_dir).expanduser()/DB_NAME
    info=path.lstat()
    if not stat.S_ISREG(info.st_mode) or not 0<info.st_size<=MAX_BYTES:
        raise ValueError("Unsupported database file")
    mode="rw" if writable else "ro"
    with closing(sqlite3.connect(path.resolve(strict=True).as_uri()+"?mode="+mode,uri=True,timeout=1)) as conn:
        conn.execute("PRAGMA trusted_schema=OFF")
        conn.execute("PRAGMA foreign_keys=ON")
        if not writable:
            conn.execute("PRAGMA query_only=ON")
        if conn.execute("PRAGMA user_version").fetchone()[0]!=SCHEMA_VERSION:
            raise ValueError("Incompatible database schema")
        yield conn
