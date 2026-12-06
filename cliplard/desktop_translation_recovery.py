"""Historical translation revision observation, separate from subtitle file recovery."""
import time

from . import translation as editor, publication_drafts as drafts, publication_inspection
from .crop_plans import _hex
from .desktop_subtitle_editor import _texts
from .desktop_validation import parse_request
from .scheduler_config import _epoch

MAX_INPUT=1024
_FIELDS={"campaign_id","clip_id","target_language","mode","revision","sha256","base_sha256"}


def _request(raw):
    r=parse_request(raw,MAX_INPUT)
    if not isinstance(r,dict) or set(r)!=_FIELDS:
        raise ValueError("Invalid translation recovery reference")
    drafts._id(r["campaign_id"])
    drafts._id(r["clip_id"])
    editor.language(r["target_language"])
    if (r["mode"] not in ("save","approve")
            or type(r["revision"]) is not int or not 1<=r["revision"]<=editor.MAX_REVISIONS
            or not _hex(r["sha256"]) or not _hex(r["base_sha256"])):
        raise ValueError("Invalid translation recovery reference")
    return r


def _record(conn,r,now,revision=None):
    sql="""SELECT revision,
        CASE WHEN typeof(payload_json)='text' AND length(CAST(payload_json AS BLOB))<=?
             THEN payload_json END,payload_sha256,created_at,approved_at
        FROM translation_revisions WHERE clip_id=? AND target_language=?"""
    args=(editor.MAX_INPUT,r["clip_id"],r["target_language"])
    if revision is None:
        sql+=" ORDER BY revision DESC LIMIT 1"
    else:
        sql+=" AND revision=?"
        args+=(revision,)
    row=conn.execute(sql,args).fetchone()
    if row is None:
        return None
    rev,raw,digest,created,approved=row
    if (type(rev) is not int or not 1<=rev<=editor.MAX_REVISIONS
            or revision is not None and rev!=revision
            or not isinstance(raw,str) or not _hex(digest)
            or type(created) is not int or not 0<=created<=now
            or approved is not None and (type(approved) is not int or not created<=approved<=now)):
        raise ValueError("Invalid recorded translation revision")
    payload=parse_request(raw,editor.MAX_INPUT)
    if not isinstance(payload,dict) or drafts._json(payload)!=raw:
        raise ValueError("Invalid canonical translation revision")
    decoded=editor._decode(row)
    _texts(decoded["texts"])
    if decoded["source_language"].split("-")[0]==r["target_language"].split("-")[0]:
        raise ValueError("Invalid recorded language pair")
    return {"revision":rev,"sha256":digest,"base_sha256":decoded["base_sha256"],
            "created_at":created,"approved_at":approved}


def report(data_dir,raw,*,clock=time.time):
    r=_request(raw)
    now=_epoch(int(clock()))
    with publication_inspection.database(data_dir) as conn:
        with conn:
            conn.execute("BEGIN")
            return observe_locked(conn,r,now)


def observe_locked(conn,r,now):
    """Recorded-only observation in the caller-owned transaction."""
    if not conn.in_transaction:
        raise ValueError("Historical observation requires active transaction")
    r=_request(drafts._json(r))
    _epoch(now)
    row=conn.execute("""SELECT r.state FROM rendered_clips r
        JOIN clip_candidates c ON c.id=r.candidate_id
        JOIN transcripts t ON t.id=c.transcript_id
        WHERE r.id=? AND t.campaign_id=?""",
        (r["clip_id"],r["campaign_id"])).fetchone()
    if row is None or row[0] not in ("prepared","exported","failed"):
        raise ValueError("Unknown recorded export scope")
    target=_record(conn,r,now,r["revision"])
    head=_record(conn,r,now)
    if target is not None and (head is None or head["revision"]<target["revision"]
            or head["revision"]==target["revision"] and head!=target
            or head["revision"]>target["revision"] and head["created_at"]<max(target["created_at"],target["approved_at"] or 0)):
        raise ValueError("Inconsistent recorded translation head")
    if target is None and head is not None and head["revision"]==r["revision"]:
        raise ValueError("Inconsistent recorded translation head")
    status=("absent" if target is None else "matching"
            if target["sha256"]==r["sha256"] and target["base_sha256"]==r["base_sha256"] else "conflicting")
    approval=("unknown" if status!="matching" else
              "recorded_approved" if target["approved_at"] is not None else "recorded_unapproved")
    return {"schema_version":1,"reference":r,"observed_at":now,"export_state":row[0],
            "target":target,"head":head,"status":status,"approval_status":approval,
            "read_only":True,"recorded_only":True,"recorded_payloads_checked":True,
            "texts_disclosed":False,"source_bytes_checked":False,"export_bytes_checked":False,
            "current_eligibility_checked":False,"cue_alignment_checked":False,
            "write_attempt_verified":False,"absence_proves_failure":False,
            "revision_written":False,"approval_written":False,"publishing_enabled":False}
