"""Versioned, read-only dashboard status contract."""
import sqlite3

from . import __version__


def dashboard_status(conn: sqlite3.Connection) -> dict:
    counts = dict(conn.execute(
        "SELECT rights_status, COUNT(*) FROM source_videos GROUP BY rights_status"
    ).fetchall())
    return {
        "schema_version": 1,
        "version": __version__,
        "source_videos": sum(counts.values()),
        "unverified_sources": counts.get("unverified", 0),
        "approved_sources": counts.get("approved", 0),
        "revoked_sources": counts.get("revoked", 0),
        "generated_clips": None,
        "queued_jobs": None,
        "published_posts": None,
        "publishing_enabled": False,
    }
