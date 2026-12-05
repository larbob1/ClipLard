"""Local export history and point-in-time integrity checks. No auto-adoption or upload."""
import hashlib
import os
from pathlib import Path
import stat
import time
from uuid import uuid4

from .campaigns import get_campaign
from .clip_candidates import load_approved_candidate

from .render_profiles import SOURCE, get_profile

PROFILE = SOURCE
_COLUMNS = ("id","candidate_id","path","source_sha256","transcript_sha256",
            "reviewed_at","output_sha256","size_bytes","duration_seconds","width",
            "height","profile","created_at","state")


def record_prepared(conn, candidate, path, digest, size, info, *, now, profile=SOURCE):
    layout=get_profile(profile)
    if layout.dimensions is not None and (info.width,info.height)!=layout.dimensions:
        raise ValueError("Output dimensions do not match profile")
    identifier=uuid4().hex
    conn.execute("""INSERT INTO rendered_clips VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,'prepared')""",
                 (identifier,candidate["id"],str(path),candidate["source_sha256"],
                  candidate["transcript_sha256"],candidate["reviewed_at"],digest,size,
                  info.duration_seconds,info.width,info.height,profile,now))
    return identifier


def mark_export(conn,identifier,state):
    if state not in ("exported","failed"):
        raise ValueError("Invalid export state")
    if conn.execute("""UPDATE rendered_clips SET state=? WHERE id=? AND state='prepared'""",
                    (state,identifier)).rowcount!=1:
        raise ValueError("Export journal changed")


def _row(conn,campaign_id,clip_id):
    row=conn.execute("""SELECT r.* FROM rendered_clips r
        JOIN clip_candidates c ON c.id=r.candidate_id
        JOIN transcripts t ON t.id=c.transcript_id
        WHERE t.campaign_id=? AND r.id=?""",(campaign_id,clip_id)).fetchone()
    if row is None:
        raise ValueError("Unknown rendered clip")
    return dict(zip(_COLUMNS,row))


def list_clips(conn,campaign_id,*,limit=100):
    get_campaign(conn,campaign_id)
    if type(limit) is not int or not 1<=limit<=500:
        raise ValueError("Invalid library limit")
    rows=conn.execute("""SELECT r.* FROM rendered_clips r
        JOIN clip_candidates c ON c.id=r.candidate_id
        JOIN transcripts t ON t.id=c.transcript_id
        WHERE t.campaign_id=? ORDER BY r.created_at DESC,r.id LIMIT ?""",(campaign_id,limit))
    return [dict(zip(_COLUMNS,row)) for row in rows]


def _integrity(row):
    path=Path(row["path"])
    try:
        if path.is_symlink():
            return "changed"
        before=path.stat()
        if not stat.S_ISREG(before.st_mode) or before.st_size!=row["size_bytes"]:
            return "changed"
        with path.open("rb") as stream:
            opened=os.fstat(stream.fileno())
            if not os.path.samestat(opened,before):
                return "changed"
            # Bound the hash read even if the file grows concurrently.
            remaining=row["size_bytes"]
            digest=hashlib.sha256()
            while remaining:
                chunk=stream.read(min(remaining,1024*1024))
                if not chunk:
                    return "changed"
                digest.update(chunk)
                remaining-=len(chunk)
            if stream.read(1):
                return "changed"
            after=os.fstat(stream.fileno())
        current=path.stat()
        if (not os.path.samestat(after,current) or path.is_symlink() or
                (before.st_size,before.st_mtime_ns)!=(after.st_size,after.st_mtime_ns) or
                (after.st_size,after.st_mtime_ns)!=(current.st_size,current.st_mtime_ns)):
            return "changed"
        return "verified" if digest.hexdigest()==row["output_sha256"] else "changed"
    except FileNotFoundError:
        return "missing"
    except OSError:
        return "unavailable"


def verify_clip(conn,campaign_id,clip_id,*,clock=time.time):
    """Verify file bytes separately from current local processing eligibility.

    Prepared journal records remain unresolved even if matching bytes exist.
    No automatic adoption, deletion, retry or publication is performed.
    """
    if conn.in_transaction:
        raise ValueError("Library verification requires idle connection")
    row=_row(conn,campaign_id,clip_id)
    integrity=_integrity(row) if row["state"]!="failed" else "not_checked"
    eligible=False
    if row["state"]=="exported" and integrity=="verified":
        try:
            candidate=load_approved_candidate(conn,campaign_id,row["candidate_id"],clock=clock)
            eligible=all(candidate[key]==row[key] for key in
                         ("source_sha256","transcript_sha256","reviewed_at"))
        except (ValueError,OSError):
            pass
    if _row(conn,campaign_id,clip_id)!=row:
        raise ValueError("Library record changed")
    return {"id":clip_id,"state":row["state"],"integrity":integrity,
            "local_processing_eligible":eligible,"publishing_enabled":False}
