"""Transactional SQLite schema upgrades, including the original unversioned database."""
import sqlite3

SCHEMA_VERSION = 3


def migrate(conn: sqlite3.Connection) -> None:
    if conn.in_transaction:
        raise sqlite3.OperationalError("Migration requires an idle connection")
    conn.execute("BEGIN IMMEDIATE")
    try:
        version = conn.execute("PRAGMA user_version").fetchone()[0]
        if not 0 <= version <= SCHEMA_VERSION:
            raise sqlite3.OperationalError("Unsupported database schema version")
        if version < 1:
            conn.execute("""CREATE TABLE IF NOT EXISTS source_videos (
                path TEXT PRIMARY KEY,
                size_bytes INTEGER NOT NULL,
                mtime_ns INTEGER NOT NULL,
                rights_status TEXT NOT NULL DEFAULT 'unverified'
                    CHECK (rights_status IN ('unverified','approved','revoked'))
            )""")
            conn.execute("SELECT path, size_bytes, mtime_ns, rights_status FROM source_videos LIMIT 0")
            conn.execute("PRAGMA user_version = 1")
        if version < 2:
            conn.execute("""CREATE TABLE settings (
                key TEXT PRIMARY KEY,
                value_json TEXT NOT NULL
            )""")
            conn.execute("PRAGMA user_version = 2")
        if version < 3:
            conn.execute("""CREATE TABLE campaigns (
                id TEXT PRIMARY KEY,
                name TEXT NOT NULL,
                topic TEXT NOT NULL DEFAULT '',
                automation_mode TEXT NOT NULL DEFAULT 'manual'
                    CHECK (automation_mode IN ('manual','semi_automatic','autonomous')),
                paused INTEGER NOT NULL DEFAULT 1 CHECK (paused IN (0,1)),
                daily_post_limit INTEGER NOT NULL DEFAULT 1
                    CHECK (daily_post_limit BETWEEN 1 AND 20),
                discovery_interval_minutes INTEGER NOT NULL DEFAULT 60
                    CHECK (discovery_interval_minutes BETWEEN 5 AND 1440)
            )""")
            conn.execute("PRAGMA user_version = 3")
        conn.commit()
    except BaseException:
        conn.rollback()
        raise
