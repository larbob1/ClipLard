"""Explicit local-processing permissions, bound to campaign and file content.

A recorded assertion is not independent legal verification. Publication and
external media acquisition are deliberately outside this contract.
"""
import hashlib
import os
from pathlib import Path
import stat


def _fingerprint(path):
    path = Path(path)
    if not path.is_absolute() or path.resolve(strict=True) != path or path.is_symlink():
        raise ValueError("Expected registered canonical file")
    before = path.stat()
    if not stat.S_ISREG(before.st_mode):
        raise ValueError("Expected regular media file")
    with path.open("rb") as stream:
        opened = os.fstat(stream.fileno())
        if not os.path.samestat(before, opened):
            raise ValueError("Media changed")
        # Read at most the observed size plus one byte, even if a writer
        # keeps appending. Compare the full digest, not just metadata.
        remaining = before.st_size
        digest = hashlib.sha256()
        while remaining:
            chunk = stream.read(min(remaining, 1024 * 1024))
            if not chunk:
                raise ValueError("Media changed")
            digest.update(chunk)
            remaining -= len(chunk)
        if stream.read(1):
            raise ValueError("Media changed")
        after = os.fstat(stream.fileno())
    current = path.stat()
    if (path.is_symlink() or path.resolve(strict=True) != path or
        not os.path.samestat(after, current) or
        (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns) or
        (after.st_size, after.st_mtime_ns) != (current.st_size, current.st_mtime_ns)):
        raise ValueError("Media changed")
    return digest.hexdigest(), current.st_size, current.st_mtime_ns


def _candidate(conn, campaign_id, path):
    return conn.execute("""SELECT v.size_bytes,v.mtime_ns,v.rights_status
        FROM campaign_candidates c JOIN source_videos v ON v.path=c.path
        WHERE c.campaign_id=? AND c.path=?""", (campaign_id, path)).fetchone()


def _time(now):
    if type(now) is not int or now < 0:
        raise ValueError("Invalid timestamp")


def record_local_permission(conn, campaign_id, path, evidence, *, now, expires_at=None):
    """Call only after explicit human review of documented processing permission."""
    _time(now)
    if expires_at is not None:
        _time(expires_at)
        if expires_at <= now:
            raise ValueError("Permission already expired")
    if not isinstance(evidence, str) or not evidence.strip() or len(evidence) > 2000:
        raise ValueError("Documented permission reference required")
    path = str(path)
    candidate = _candidate(conn, campaign_id, path)
    if candidate is None or candidate[2] == "revoked":
        raise ValueError("Candidate unavailable or revoked")
    digest, size, mtime = _fingerprint(path)
    if candidate[:2] != (size, mtime):
        raise ValueError("Rescan changed media before recording permission")
    # Recheck registry state under the writer lock before committing.
    if not conn.in_transaction:
        conn.execute("BEGIN IMMEDIATE")
    if _candidate(conn, campaign_id, path) != candidate:
        raise ValueError("Candidate changed")
    conn.execute("""INSERT INTO local_permissions VALUES (?,?,?,?,?,?,0)
        ON CONFLICT(campaign_id,path) DO UPDATE SET sha256=excluded.sha256,
        evidence=excluded.evidence,recorded_at=excluded.recorded_at,
        expires_at=excluded.expires_at,revoked=0""",
        (campaign_id, path, digest, evidence.strip(), now, expires_at))


def revoke_local_permission(conn, campaign_id, path):
    if conn.execute("UPDATE local_permissions SET revoked=1 WHERE campaign_id=? AND path=?",
                    (campaign_id, str(path))).rowcount != 1:
        raise ValueError("Permission not found")


def local_processing_eligibility(conn, campaign_id, path, *, now):
    """Return a fail-closed decision for local processing only."""
    _time(now)
    path = str(path)
    candidate = _candidate(conn, campaign_id, path)
    if candidate is None:
        return "unknown_candidate"
    if candidate[2] == "revoked":
        return "revoked"
    record = conn.execute("""SELECT sha256,recorded_at,expires_at,revoked
        FROM local_permissions WHERE campaign_id=? AND path=?""", (campaign_id,path)).fetchone()
    if record is None:
        return "unverified"
    digest, recorded_at, expires_at, revoked = record
    if revoked:
        return "revoked"
    if now < recorded_at:
        return "unverified"
    if expires_at is not None and now >= expires_at:
        return "expired"
    try:
        actual, size, mtime = _fingerprint(path)
    except (OSError, ValueError):
        return "unavailable"
    if actual != digest or candidate[:2] != (size, mtime):
        return "changed"
    # A permission check is not a durable grant to a later worker. Recheck
    # at consumption and bind processing to the same verified bytes.
    current = conn.execute("""SELECT sha256,recorded_at,expires_at,revoked
        FROM local_permissions WHERE campaign_id=? AND path=?""", (campaign_id,path)).fetchone()
    if current != record or _candidate(conn,campaign_id,path) != candidate:
        return "changed"
    return "eligible"
