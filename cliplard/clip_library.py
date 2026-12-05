"""Local export history and point-in-time integrity checks. No auto-adoption or upload."""
import hashlib
import os
from pathlib import Path
import stat
import time
from uuid import uuid4

from .campaigns import get_campaign
from .clip_candidates import load_approved_candidate, _row as candidate_row, _check_candidate

from .render_profiles import SOURCE, DYNAMIC, get_profile
from .crop_plans import verify_plan_digest, _hex

PROFILE = SOURCE
EXPORT_LEASE_SECONDS = 300
MAX_OUTPUT_BYTES = 256 * 1024**2
_COLUMNS = ("id","candidate_id","path","source_sha256","transcript_sha256",
            "reviewed_at","output_sha256","size_bytes","duration_seconds","width",
            "height","profile","created_at","state","caption_sha256","export_token","export_until","reconciled_at","crop_plan_sha256")


def record_prepared(conn, candidate, path, digest, size, info, *, now, profile=SOURCE, caption_sha256=None, token=None, crop_plan_sha256=None):
    layout=get_profile(profile)
    if layout.dimensions is not None and (info.width,info.height)!=layout.dimensions:
        raise ValueError("Output dimensions do not match profile")
    if (layout.caption_style is None)!=(caption_sha256 is None):
        raise ValueError("Caption digest does not match profile")
    if caption_sha256 is not None and (not isinstance(caption_sha256,str) or
            len(caption_sha256)!=64 or any(c not in "0123456789abcdef" for c in caption_sha256)):
        raise ValueError("Invalid caption digest")
    if token is not None and (not isinstance(token,str) or len(token)!=32):
        raise ValueError("Invalid export token")
    if layout.dynamic!=(crop_plan_sha256 is not None):
        raise ValueError("Missing or unexpected crop plan digest")
    if crop_plan_sha256 is not None:
        scope=conn.execute("SELECT campaign_id FROM transcripts WHERE id=?",
                           (candidate["transcript_id"],)).fetchone()
        if scope is None:
            raise ValueError("Unknown crop plan campaign")
        verify_plan_digest(conn,scope[0],candidate,crop_plan_sha256)
    identifier=uuid4().hex
    conn.execute("""INSERT INTO rendered_clips
        (id,candidate_id,path,source_sha256,transcript_sha256,reviewed_at,output_sha256,
         size_bytes,duration_seconds,width,height,profile,created_at,state,caption_sha256,
         export_token,export_until,crop_plan_sha256)
        VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,'prepared',?,?,?,?)""",
        (identifier,candidate["id"],str(path),candidate["source_sha256"],
         candidate["transcript_sha256"],candidate["reviewed_at"],digest,size,
         info.duration_seconds,info.width,info.height,profile,now,caption_sha256,token,
         now+EXPORT_LEASE_SECONDS if token is not None else None,crop_plan_sha256))
    return identifier


def require_export_owner(conn,identifier,token,*,now):
    if not conn.in_transaction:
        raise ValueError("Export ownership check requires write transaction")
    row=conn.execute("SELECT state,export_token,export_until FROM rendered_clips WHERE id=?",
                     (identifier,)).fetchone()
    if (row is None or row[0]!="prepared" or token is None or row[1]!=token or
            row[2] is None or now>=row[2]):
        raise ValueError("Export lease expired or ownership changed")


def mark_export(conn,identifier,state,*,token=None):
    if state not in ("exported","failed"):
        raise ValueError("Invalid export state")
    if conn.execute("""UPDATE rendered_clips SET state=?,export_token=NULL,export_until=NULL
        WHERE id=? AND state='prepared' AND export_token IS ?""",
                    (state,identifier,token)).rowcount!=1:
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
    return [{k:v for k,v in zip(_COLUMNS,row) if k!='export_token'} for row in rows]


def valid_output_record(size,digest):
    """Only renderer-bounded sizes and canonical SHA-256 are verifiable."""
    return type(size) is int and 0<size<MAX_OUTPUT_BYTES and _hex(digest)


def _integrity(row):
    # Invalid historical metadata must not trigger file reads or be interpreted
    # as a missing export (which would permit abandoning a reservation).
    if not valid_output_record(row["size_bytes"],row["output_sha256"]):
        return "unavailable"
    try:
        path=Path(row["path"])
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
    except (OSError,TypeError,ValueError):
        return "unavailable"


def _check_crop_provenance(conn,campaign_id,row,candidate):
    layout=get_profile(row["profile"])
    digest=row["crop_plan_sha256"]
    if layout.dynamic!=(digest is not None):
        raise ValueError("Missing or unexpected crop plan provenance")
    if layout.dynamic:
        verify_plan_digest(conn,campaign_id,candidate,digest)


def caption_link(conn,row):
    linked=conn.execute("""SELECT candidate_id,revision,revision_sha256 FROM export_caption_revisions
        WHERE clip_id=?""",(row["id"],)).fetchone()
    if linked is not None and linked[0]!=row["candidate_id"]:
        raise ValueError("Caption export scope changed")
    return linked


def check_caption_link(conn,campaign_id,row,*,historical,clock):
    linked=caption_link(conn,row)
    if linked is None:
        return
    from .caption_editor import approved_cues
    from .caption_styles import encode_ass
    candidate_id,revision,digest=linked
    cues,duration=approved_cues(conn,campaign_id,candidate_id,revision,digest,
                                historical=historical,clock=clock)
    if hashlib.sha256(encode_ass(cues,duration_ms=duration,
            style=get_profile(row["profile"]).caption_style)).hexdigest()!=row["caption_sha256"]:
        raise ValueError("Caption export digest changed")
    approved=conn.execute("SELECT approved_at FROM caption_revisions WHERE candidate_id=? AND revision=?",
                          (candidate_id,revision)).fetchone()[0]
    if approved>row["created_at"]:
        raise ValueError("Caption approval postdates export")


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
            _check_crop_provenance(conn,campaign_id,row,candidate)
            check_caption_link(conn,campaign_id,row,historical=True,clock=clock)
            eligible=all(candidate[key]==row[key] for key in
                         ("source_sha256","transcript_sha256","reviewed_at"))
        except (ValueError,OSError):
            pass
    if _row(conn,campaign_id,clip_id)!=row:
        raise ValueError("Library record changed")
    return {"id":clip_id,"state":row["state"],"integrity":integrity,
            "local_processing_eligible":eligible,"publishing_enabled":False}


def reconcile_export(conn,campaign_id,clip_id,decision,*,confirmed=False,clock=time.time):
    """Explicitly resolve a stopped/expired prepared export, without file changes.

    All old-version workers must be stopped before migration/recovery.
    Current workers are fenced under the same SQLite writer lock as linking.
    """
    if confirmed is not True or decision not in ("adopt","abandon"):
        raise ValueError("Explicit recovery confirmation required")
    if conn.in_transaction:
        raise ValueError("Recovery requires idle connection")
    with conn:
        conn.execute("BEGIN IMMEDIATE")
        row=_row(conn,campaign_id,clip_id)
        now=int(clock())
        if row["state"]!="prepared" or now<row["created_at"]:
            raise ValueError("Export is not recoverable")
        if row["export_until"] is not None and now<row["export_until"]:
            raise ValueError("Export lease is active")
        integrity=_integrity(row)
        if decision=="adopt":
            if integrity!="verified":
                raise ValueError("Cannot adopt missing or changed output")
            candidate=candidate_row(conn,campaign_id,row["candidate_id"])
            if candidate["state"]!="approved" or any(candidate[k]!=row[k] for k in
                    ("source_sha256","transcript_sha256","reviewed_at")):
                raise ValueError("Review provenance changed")
            _check_candidate(conn,campaign_id,candidate,clock=clock)
            _check_crop_provenance(conn,campaign_id,row,candidate)
            check_caption_link(conn,campaign_id,row,historical=False,clock=clock)
            state="exported"
        else:
            # Never release a reservation over a present or unreadable file.
            if integrity!="missing":
                raise ValueError("Only a missing export can be abandoned")
            state="failed"
        conn.execute("""UPDATE rendered_clips SET state=?,export_token=NULL,export_until=NULL,
            reconciled_at=? WHERE id=? AND state='prepared'""",(state,now,clip_id))
    return {"id":clip_id,"state":state,"reconciled_at":now,"publishing_enabled":False}
