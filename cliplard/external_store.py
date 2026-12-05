"""Persist filtered external candidates without granting reuse rights."""
from .campaigns import get_campaign
from .metadata import select_metadata


def import_metadata(conn, campaign_id, provider, filters, *, now, limit=100):
    if type(now) is not int or now < 0:
        raise ValueError("Invalid observation time")
    # Validate and bound the entire selection before writing.
    entries = tuple(select_metadata(provider, filters, limit=limit))
    if not conn.in_transaction:
        conn.execute("BEGIN IMMEDIATE")
    if get_campaign(conn, campaign_id).paused:
        raise ValueError("Campaign paused")
    for entry in entries:
        conn.execute("""INSERT INTO external_metadata VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            ON CONFLICT(provider, source_id) DO UPDATE SET
                creator_id=excluded.creator_id, title=excluded.title,
                description=excluded.description, duration_seconds=excluded.duration_seconds,
                last_seen=excluded.last_seen
            WHERE excluded.last_seen>=external_metadata.last_seen""",
            (entry.provider, entry.source_id, entry.creator_id, entry.title,
             entry.description, entry.duration_seconds, now, now))
        conn.execute("INSERT OR IGNORE INTO campaign_external_candidates VALUES (?, ?, ?)",
                     (campaign_id, entry.provider, entry.source_id))
    return len(entries)


def list_external(conn, campaign_id, *, limit=100):
    get_campaign(conn, campaign_id)
    if type(limit) is not int or not 1 <= limit <= 1000:
        raise ValueError("Invalid listing limit")
    rows = conn.execute("""SELECT m.provider, m.source_id, m.creator_id, m.title,
        m.description, m.duration_seconds, m.first_seen, m.last_seen
        FROM external_metadata m JOIN campaign_external_candidates c
        ON c.provider=m.provider AND c.source_id=m.source_id
        WHERE c.campaign_id=? ORDER BY m.last_seen DESC, m.provider, m.source_id LIMIT ?""",
        (campaign_id, limit))
    keys = ("provider", "source_id", "creator_id", "title", "description",
            "duration_seconds", "first_seen", "last_seen")
    return [dict(zip(keys, row), rights_status="unverified") for row in rows]


def retention_preview(conn, *, before):
    """Count stale records without removing data; deletion is a separate operation."""
    if type(before) is not int or before < 0:
        raise ValueError("Invalid retention cutoff")
    rows = conn.execute("""SELECT provider,COUNT(*) FROM external_metadata
        WHERE last_seen<? GROUP BY provider ORDER BY provider""", (before,))
    return {provider: count for provider, count in rows}
