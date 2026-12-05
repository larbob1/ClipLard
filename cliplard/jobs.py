"""Durable local discovery queue. No external side effects or publishing jobs."""
import time
from uuid import uuid4

from .campaign_discovery import due_sources, scan_source

_COLUMNS = "id, source_id, state, priority, created_at, available_at, attempts, max_attempts, lease_token, lease_until"
_KEYS = _COLUMNS.split(", ")


def _now(now):
    return int(time.time()) if now is None else now


def _lock(conn):
    if not conn.in_transaction:
        conn.execute("BEGIN IMMEDIATE")


def _row(row):
    return dict(zip(_KEYS, row)) if row is not None else None


def get_job(conn, job_id):
    result = _row(conn.execute(f"SELECT {_COLUMNS} FROM jobs WHERE id=?", (job_id,)).fetchone())
    if result is None:
        raise ValueError("Unknown job")
    return result


def list_jobs(conn):
    # Lease tokens are private worker state, not user-visible metadata.
    return [{k: v for k, v in _row(row).items() if k != "lease_token"}
            for row in conn.execute(f"SELECT {_COLUMNS} FROM jobs ORDER BY created_at DESC, id LIMIT 200")]


def enqueue_due(conn, now=None, *, priority=50, max_attempts=3):
    if type(priority) is not int or not 0 <= priority <= 100:
        raise ValueError("Invalid priority")
    if type(max_attempts) is not int or not 1 <= max_attempts <= 10:
        raise ValueError("Invalid maximum attempts")
    now = _now(now)
    _lock(conn)
    ids = []
    for source_id in due_sources(conn, now):
        # Existing active jobs retain their original retry policy.
        active = conn.execute("SELECT id FROM jobs WHERE source_id=? AND state IN ('queued','running')",
                              (source_id,)).fetchone()
        if active:
            continue
        # After terminal failure, wait a campaign interval before scheduling again.
        recent = conn.execute("""SELECT 1 FROM jobs j JOIN campaign_sources s ON s.id=j.source_id
            JOIN campaigns c ON c.id=s.campaign_id WHERE j.source_id=? AND j.state='failed'
            AND j.available_at > ? - c.discovery_interval_minutes*60""", (source_id, now)).fetchone()
        if recent:
            continue
        job_id = uuid4().hex
        conn.execute("""INSERT INTO jobs(id,source_id,state,priority,created_at,available_at,max_attempts)
            VALUES (?,?,'queued',?,?,?,?)""", (job_id, source_id, priority, now, now, max_attempts))
        ids.append(job_id)
    return ids


def recover_expired(conn, now=None):
    now = _now(now)
    _lock(conn)
    return conn.execute("""UPDATE jobs SET state=CASE WHEN attempts>=max_attempts THEN 'failed' ELSE 'queued' END,
        available_at=?, lease_token=NULL, lease_until=NULL
        WHERE state='running' AND lease_until<=?""", (now, now)).rowcount


def claim(conn, now=None, *, lease_seconds=300):
    if type(lease_seconds) is not int or not 1 <= lease_seconds <= 3600:
        raise ValueError("Invalid lease duration")
    now = _now(now)
    _lock(conn)
    recover_expired(conn, now)
    row = conn.execute("""SELECT j.id FROM jobs j JOIN campaign_sources s ON s.id=j.source_id
        JOIN campaigns c ON c.id=s.campaign_id
        WHERE j.state='queued' AND j.available_at<=? AND j.attempts<j.max_attempts
        AND s.enabled=1 AND c.paused=0 AND c.automation_mode!='manual'
        ORDER BY j.priority DESC, j.created_at, j.id LIMIT 1""", (now,)).fetchone()
    if row is None:
        return None
    conn.execute("""UPDATE jobs SET state='running', attempts=attempts+1, lease_token=?, lease_until=?
        WHERE id=?""", (uuid4().hex, now + lease_seconds, row[0]))
    return get_job(conn, row[0])


def _leased(conn, job_id, token, now):
    job = get_job(conn, job_id)
    if job["state"] != "running" or not token or job["lease_token"] != token or job["lease_until"] <= now:
        raise ValueError("Lease is no longer valid")
    return job


def finish(conn, job_id, token, success, now=None):
    if type(success) is not bool:
        raise ValueError("Invalid outcome")
    now = _now(now)
    _lock(conn)
    job = _leased(conn, job_id, token, now)
    state = "completed" if success else "failed" if job["attempts"] >= job["max_attempts"] else "queued"
    delay = min(3600, 30 * 2 ** (job["attempts"] - 1)) if state == "queued" else 0
    conn.execute("UPDATE jobs SET state=?, available_at=?, lease_token=NULL, lease_until=NULL WHERE id=?",
                 (state, now + delay, job_id))
    return state


def cancel(conn, job_id):
    _lock(conn)
    # Running work must finish or expire; cancellation never revokes a live worker.
    if conn.execute("UPDATE jobs SET state='cancelled' WHERE id=? AND state='queued'", (job_id,)).rowcount != 1:
        raise ValueError("Only queued jobs can be cancelled")


def execute_claimed(conn, job_id, token):
    """Run one metadata scan and commit its outcome with the job state in one transaction."""
    _lock(conn)
    now = _now(None)
    job = _leased(conn, job_id, token, now)
    source = conn.execute("""SELECT s.enabled,c.paused,c.automation_mode FROM campaign_sources s
        JOIN campaigns c ON c.id=s.campaign_id WHERE s.id=?""", (job["source_id"],)).fetchone()
    if source is None or source[0] != 1 or source[1] or source[2] == "manual":
        # Return to the queue without consuming an attempt when policy changed.
        conn.execute("""UPDATE jobs SET state='queued', attempts=attempts-1, lease_token=NULL, lease_until=NULL
            WHERE id=?""", (job_id,))
        return {"job_id": job_id, "state": "queued", "blocked": True}
    result = scan_source(conn, job["source_id"], now)
    state = finish(conn, job_id, token, result["outcome"] == "completed")
    return {"job_id": job_id, "state": state, "run": result}
