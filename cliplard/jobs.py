"""Durable local discovery queue. No external side effects or publishing jobs."""
import time
from uuid import uuid4

from pathlib import Path

from .campaign_discovery import due_sources, get_source
from .campaigns import get_campaign
from .discovery import discover_local
from .storage import register_candidate
from .settings import read_settings
from .resources import admission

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


def claim(conn, now=None, *, lease_seconds=300, resources=None):
    if type(lease_seconds) is not int or not 1 <= lease_seconds <= 3600:
        raise ValueError("Invalid lease duration")
    now = _now(now)
    _lock(conn)
    recover_expired(conn, now)
    settings=read_settings(conn)
    cap=min(settings["max_local_jobs"],1) if settings["resource_mode"] in ("eco","idle_only") else settings["max_local_jobs"]
    running=conn.execute("SELECT COUNT(*) FROM jobs WHERE state='running'").fetchone()[0]
    if running>=cap or settings["resource_mode"]=="gaming":
        return None
    if resources is not None and not admission(settings,resources,running=running)["allowed"]:
        return None
    if resources is None and settings["resource_mode"]=="idle_only":
        return None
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


def renew(conn, job_id, token, now=None, *, lease_seconds=300):
    """Extend only an active lease owned by this worker; never revive an expired one."""
    if type(lease_seconds) is not int or not 1 <= lease_seconds <= 3600:
        raise ValueError("Invalid lease duration")
    _lock(conn)
    now = _now(now)
    job = _leased(conn, job_id, token, now)
    expires = max(job["lease_until"], now + lease_seconds)
    conn.execute("UPDATE jobs SET lease_until=? WHERE id=?", (expires, job_id))
    return expires


class _PolicyBlocked(Exception):
    pass


def execute_claimed(conn, job_id, token, *, batch_size=64):
    """Walk outside write transactions; commit bounded, idempotent metadata batches.

    Requires a dedicated idle connection. Partial candidate records survive interruption;
    a retry rescans from the beginning and deduplicates them. No publication side effects.
    """
    if conn.in_transaction:
        raise ValueError("Worker requires an idle connection")
    if type(batch_size) is not int or not 1 <= batch_size <= 256:
        raise ValueError("Invalid batch size")

    started = _now(None)
    count = 0
    pending = []
    source = None
    last_heartbeat = started

    def check_policy():
        job = _leased(conn, job_id, token, _now(None))
        current = get_source(conn, job["source_id"])
        campaign = get_campaign(conn, current.campaign_id)
        if not current.enabled or campaign.paused or campaign.automation_mode == "manual":
            raise _PolicyBlocked
        if source is not None and current != source:
            raise _PolicyBlocked
        return current

    def checkpoint():
        nonlocal last_heartbeat
        with conn:
            _lock(conn)
            current = check_policy()
            renew(conn, job_id, token)
        last_heartbeat = _now(None)
        return current

    def progress():
        if _now(None) - last_heartbeat >= 30:
            checkpoint()

    def flush():
        nonlocal count, last_heartbeat
        if not pending:
            return
        with conn:
            _lock(conn)
            check_policy()
            renew(conn, job_id, token)
            for path in pending:
                if path.is_symlink() or not path.is_file():
                    raise OSError("Candidate changed")
                register_candidate(conn, path)
                conn.execute("INSERT OR IGNORE INTO campaign_candidates VALUES (?, ?)",
                             (source.campaign_id, str(path)))
            _leased(conn, job_id, token, _now(None))
        count += len(pending)
        pending.clear()
        last_heartbeat = _now(None)

    try:
        source = checkpoint()
        outcome = "completed"
        try:
            root = Path(source.folder)
            if root.resolve(strict=True) != root:
                raise OSError("Configured source changed")
            for path in discover_local(root, on_progress=progress):
                if source.matches(path.name):
                    pending.append(path)
                    if len(pending) >= batch_size:
                        flush()
            flush()
        except OSError:
            outcome = "failed"
        run_id = uuid4().hex
        with conn:
            _lock(conn)
            check_policy()
            renew(conn, job_id, token)
            conn.execute("INSERT INTO discovery_runs VALUES (?, ?, ?, ?, ?)",
                         (run_id, source.id, started, outcome, count))
            state = finish(conn, job_id, token, outcome == "completed")
        return {"job_id": job_id, "state": state,
                "run": {"id": run_id, "started_at": started, "outcome": outcome, "matched": count}}
    except _PolicyBlocked:
        with conn:
            _lock(conn)
            _leased(conn, job_id, token, _now(None))
            conn.execute("""UPDATE jobs SET state='queued', attempts=attempts-1,
                lease_token=NULL, lease_until=NULL WHERE id=?""", (job_id,))
        return {"job_id": job_id, "state": "queued", "blocked": True}
