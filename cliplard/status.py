"""Versioned, aggregate-only dashboard status contract."""
import sqlite3

from . import __version__

JOB_STATES = ("queued", "running", "completed", "failed", "cancelled")


def dashboard_status(conn: sqlite3.Connection) -> dict:
    # One statement gives a consistent snapshot across source and job counters.
    counts = conn.execute("""SELECT
        (SELECT COUNT(*) FROM source_videos),
        (SELECT COUNT(*) FROM source_videos WHERE rights_status='unverified'),
        (SELECT COUNT(*) FROM source_videos WHERE rights_status='approved'),
        (SELECT COUNT(*) FROM source_videos WHERE rights_status='revoked'),
        (SELECT COUNT(*) FROM jobs WHERE state='queued'),
        (SELECT COUNT(*) FROM jobs WHERE state='running'),
        (SELECT COUNT(*) FROM jobs WHERE state='completed'),
        (SELECT COUNT(*) FROM jobs WHERE state='failed'),
        (SELECT COUNT(*) FROM jobs WHERE state='cancelled')
    """).fetchone()
    return {
        "schema_version": 2,
        "version": __version__,
        "source_videos": counts[0],
        "unverified_sources": counts[1],
        "approved_sources": counts[2],
        "revoked_sources": counts[3],
        **{f"{state}_jobs": count for state, count in zip(JOB_STATES, counts[4:])},
        "generated_clips": None,
        "published_posts": None,
        "publishing_enabled": False,
    }
