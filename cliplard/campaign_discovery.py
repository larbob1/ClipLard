"""Local-folder discovery and explicit scheduler ticks; no acquisition or publishing."""
from dataclasses import asdict, dataclass
import json
from pathlib import Path
import sqlite3
import time
from uuid import uuid4

from .campaigns import get_campaign
from .discovery import discover_local
from .storage import register_candidate


def _terms(values):
    if not isinstance(values, (list, tuple)) or len(values) > 50:
        raise ValueError("Invalid keyword list")
    if any(not isinstance(v, str) or not v.strip() or len(v) > 100 for v in values):
        raise ValueError("Invalid keyword")
    return tuple(dict.fromkeys(v.strip().casefold() for v in values))


@dataclass(frozen=True)
class Source:
    id: str
    campaign_id: str
    folder: str
    include: tuple[str, ...]
    exclude: tuple[str, ...]
    enabled: bool

    def matches(self, filename: str) -> bool:
        name = filename.casefold()
        return (not self.include or any(term in name for term in self.include)) and not any(
            term in name for term in self.exclude)

    def to_dict(self):
        return asdict(self)


def _source(row):
    return Source(row[0], row[1], row[2], _terms(json.loads(row[3])),
                  _terms(json.loads(row[4])), bool(row[5]))


def add_source(conn, campaign_id, folder, include=(), exclude=()):
    get_campaign(conn, campaign_id)
    root = Path(folder).expanduser().resolve(strict=True)
    if not root.is_dir():
        raise ValueError("Source must be a folder")
    source = Source(uuid4().hex, campaign_id, str(root), _terms(include), _terms(exclude), False)
    conn.execute("INSERT INTO campaign_sources VALUES (?, ?, ?, ?, ?, 0)",
                 (source.id, campaign_id, source.folder, json.dumps(source.include), json.dumps(source.exclude)))
    return source


def get_source(conn, source_id):
    row = conn.execute("SELECT * FROM campaign_sources WHERE id=?", (source_id,)).fetchone()
    if row is None:
        raise ValueError("Unknown source")
    return _source(row)


def list_sources(conn, campaign_id):
    get_campaign(conn, campaign_id)
    return [_source(row) for row in conn.execute(
        "SELECT * FROM campaign_sources WHERE campaign_id=? ORDER BY id", (campaign_id,))]


def enable_source(conn, source_id, enabled):
    if type(enabled) is not bool:
        raise ValueError("Invalid source state")
    get_source(conn, source_id)
    conn.execute("UPDATE campaign_sources SET enabled=? WHERE id=?", (enabled, source_id))
    return get_source(conn, source_id)


_DUE_SOURCES_SQL = """SELECT s.id FROM campaign_sources s
    JOIN campaigns c ON c.id=s.campaign_id
    WHERE s.enabled=1 AND c.paused=0 AND c.automation_mode!='manual'
    AND NOT EXISTS (SELECT 1 FROM discovery_runs r WHERE r.source_id=s.id
        AND r.started_at > ? - c.discovery_interval_minutes * 60)"""


def due_sources(conn, now=None):
    now = int(time.time()) if now is None else now
    return [row[0] for row in conn.execute(_DUE_SOURCES_SQL+" ORDER BY s.id",(now,))]


def enqueueable_sources(conn, now):
    """Queue eligibility under caller-owned transaction, without changing due_sources."""
    if not conn.in_transaction:
        raise ValueError("Enqueue selection requires a transaction")
    return [row[0] for row in conn.execute(_DUE_SOURCES_SQL+"""
        AND NOT EXISTS (SELECT 1 FROM jobs j WHERE j.source_id=s.id
            AND j.state IN ('queued','running'))
        AND NOT EXISTS (SELECT 1 FROM jobs j WHERE j.source_id=s.id
            AND j.state='failed' AND j.available_at > ? - c.discovery_interval_minutes*60)
        ORDER BY s.id""",(now,now))]


def history(conn, source_id):
    get_source(conn, source_id)
    return [{"id": r[0], "started_at": r[1], "outcome": r[2], "matched": r[3]}
            for r in conn.execute("""SELECT id, started_at, outcome, matched FROM discovery_runs
                WHERE source_id=? ORDER BY started_at DESC, id DESC LIMIT 100""", (source_id,))]


def scan_source(conn, source_id, now=None, *, scheduled=False):
    """Record a single run atomically; caller commits. Hold writer lock during a local scan."""
    now = int(time.time()) if now is None else now
    if not conn.in_transaction:
        conn.execute("BEGIN IMMEDIATE")
    source = get_source(conn, source_id)
    campaign = get_campaign(conn, source.campaign_id)
    if not source.enabled or campaign.paused:
        raise ValueError("Source disabled or campaign paused")
    if scheduled and source_id not in due_sources(conn, now):
        return None
    if conn.execute("SELECT 1 FROM jobs WHERE source_id=? AND state IN ('queued','running')", (source_id,)).fetchone():
        if scheduled:
            return None
        raise ValueError("Source already has a queued or running job")
    run_id = uuid4().hex
    count = 0
    outcome = "completed"
    conn.execute("SAVEPOINT scan_source")
    try:
        root = Path(source.folder)
        if root.resolve(strict=True) != root:
            raise OSError("Configured source changed")
        for path in discover_local(root):
            if source.matches(path.name):
                register_candidate(conn, path)
                conn.execute("INSERT OR IGNORE INTO campaign_candidates VALUES (?, ?)",
                             (source.campaign_id, str(path)))
                count += 1
    except OSError:
        conn.execute("ROLLBACK TO scan_source")
        count, outcome = 0, "failed"
    except BaseException:
        conn.execute("ROLLBACK TO scan_source")
        raise
    finally:
        conn.execute("RELEASE scan_source")
    conn.execute("INSERT INTO discovery_runs VALUES (?, ?, ?, ?, ?)",
                 (run_id, source_id, now, outcome, count))
    return {"id": run_id, "started_at": now, "outcome": outcome, "matched": count}
