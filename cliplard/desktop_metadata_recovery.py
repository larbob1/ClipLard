"""Read-only historical metadata observation, never write attribution or eligibility."""
import time

from . import metadata_editor as editor, publication_drafts as drafts, publication_inspection
from .crop_plans import _hex
from .desktop_validation import parse_request
from .scheduler_config import _epoch

MAX_INPUT=1024
_FIELDS={"campaign_id","candidate_id","platform","mode","revision","sha256","base_sha256"}


def _request(raw):
    r=parse_request(raw,MAX_INPUT)
    if not isinstance(r,dict) or set(r)!=_FIELDS:
        raise ValueError("Invalid metadata recovery reference")
    drafts._id(r["campaign_id"])
    drafts._id(r["candidate_id"])
    if (not isinstance(r["platform"],str) or r["platform"] not in drafts.LIMITS
            or r["mode"] not in ("save","approve")
            or type(r["revision"]) is not int or not 1<=r["revision"]<=editor.MAX_REVISIONS
            or not _hex(r["sha256"]) or not _hex(r["base_sha256"])):
        raise ValueError("Invalid metadata recovery reference")
    return r


def _record(conn,r,now,revision=None):
    sql="""SELECT revision,
        CASE WHEN typeof(payload_json)='text' AND length(CAST(payload_json AS BLOB))<=?
             THEN payload_json END,payload_sha256,created_at,approved_at
        FROM metadata_revisions WHERE candidate_id=? AND platform=?"""
    args=(editor.MAX_INPUT,r["candidate_id"],r["platform"])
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
        raise ValueError("Invalid recorded metadata revision")
    payload=parse_request(raw,editor.MAX_INPUT)
    if (not isinstance(payload,dict) or type(payload.get("schema_version")) is not int
            or not _hex(payload.get("base_sha256")) or drafts._json(payload)!=raw):
        raise ValueError("Invalid canonical metadata revision")
    decoded=editor._decode(row,r["platform"])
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
    row=conn.execute("""SELECT c.state FROM clip_candidates c JOIN transcripts t
        ON t.id=c.transcript_id WHERE c.id=? AND t.campaign_id=?""",
        (r["candidate_id"],r["campaign_id"])).fetchone()
    if row is None or row[0] not in ("pending","approved","rejected"):
        raise ValueError("Unknown candidate scope")
    target=_record(conn,r,now,r["revision"])
    head=_record(conn,r,now)
    if target is not None and (head is None or head["revision"]<target["revision"]
            or head["revision"]==target["revision"] and head!=target
            or head["revision"]>target["revision"] and head["created_at"]<max(target["created_at"],target["approved_at"] or 0)):
        raise ValueError("Inconsistent recorded metadata head")
    if target is None and head is not None and head["revision"]==r["revision"]:
        raise ValueError("Inconsistent recorded metadata head")
    status=("absent" if target is None else "matching"
            if target["sha256"]==r["sha256"] and target["base_sha256"]==r["base_sha256"] else "conflicting")
    approval=("unknown" if status!="matching" else
              "recorded_approved" if target["approved_at"] is not None else "recorded_unapproved")
    return {"schema_version":1,"reference":r,"observed_at":now,"candidate_state":row[0],
            "target":target,"head":head,"status":status,"approval_status":approval,
            "read_only":True,"recorded_only":True,"recorded_payloads_checked":True,
            "metadata_disclosed":False,"source_bytes_checked":False,"current_eligibility_checked":False,
            "write_attempt_verified":False,"absence_proves_failure":False,
            "revision_written":False,"approval_written":False,"publishing_enabled":False}
