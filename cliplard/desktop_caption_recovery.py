"""Read-only historical caption recovery; never infer the originating write."""
import time

from . import caption_editor as editor, publication_inspection
from .crop_plans import _hex,_payload
from .desktop_caption_editor import _reference
from .desktop_validation import parse_request
from .publication_drafts import _id,_json
from .scheduler_config import _epoch

MAX_INPUT=1024
_FIELDS={"campaign_id","candidate_id","operation","revision","sha256","base_sha256","plan_sha256"}


def _request(raw):
    r=parse_request(raw,MAX_INPUT)
    if not isinstance(r,dict) or set(r)!=_FIELDS:
        raise ValueError("Invalid caption recovery reference")
    _id(r["campaign_id"])
    _id(r["candidate_id"])
    if (r["operation"] not in ("save","approve")
            or type(r["revision"]) is not int or not 1<=r["revision"]<=editor.MAX_REVISIONS
            or not _hex(r["sha256"]) or not _hex(r["base_sha256"])
            or (not _hex(r["plan_sha256"]) if r["operation"]=="save" else r["plan_sha256"] is not None)):
        raise ValueError("Invalid caption recovery reference")
    return r


def _record(conn,candidate,now,revision=None):
    # Fixed query suffixes only. Check recorded legacy payload bounds, not the
    # narrower desktop authoring bounds: a later CLI head can contain more cues.
    sql="""SELECT revision,
        CASE WHEN typeof(payload_json)='text' AND length(CAST(payload_json AS BLOB))<=?
             THEN payload_json END,payload_sha256,created_at,approved_at
        FROM caption_revisions WHERE candidate_id=?"""
    args=(editor.MAX_PAYLOAD,candidate)
    if revision is None:
        sql+=" ORDER BY revision DESC LIMIT 1"
    else:
        sql+=" AND revision=?"
        args+=(revision,)
    stored=conn.execute(sql,args).fetchone()
    if stored is None:
        return None
    ref=_reference((stored[0],*stored[2:]),now)
    if revision is not None and ref["revision"]!=revision:
        raise ValueError("Unexpected recorded caption revision")
    payload=editor._decode(stored)
    if _payload(payload)!=stored[1]:
        raise ValueError("Noncanonical caption revision")
    editor.validate_cues(payload["cues"],120000,payload["mode"])
    return {**ref,"base_sha256":payload["base_sha256"]}


def observe_locked(conn,r,now):
    """Read exact historical evidence in a caller-owned transaction.

    No source access, current eligibility, rendering or write attribution.
    Never commits or rolls back the caller's transaction.
    """
    if not conn.in_transaction:
        raise ValueError("Historical observation requires active transaction")
    r=_request(_json(r))
    _epoch(now)
    row=conn.execute("""SELECT c.state FROM clip_candidates c JOIN transcripts t
        ON t.id=c.transcript_id WHERE c.id=? AND t.campaign_id=?""",
        (r["candidate_id"],r["campaign_id"])).fetchone()
    if row is None or row[0] not in ("pending","approved","rejected"):
        raise ValueError("Unknown candidate scope")
    target=_record(conn,r["candidate_id"],now,r["revision"])
    head=_record(conn,r["candidate_id"],now)
    if (target is not None and (head is None or head["revision"]<target["revision"]
            or head["created_at"]<target["created_at"]
            or head["revision"]>target["revision"] and head["created_at"]<max(target["created_at"],target["approved_at"] or 0)
            or head["revision"]==target["revision"] and head!=target)
            or target is None and head is not None and head["revision"]==r["revision"]):
        raise ValueError("Inconsistent recorded caption head")
    if target is None:
        status="absent"
    elif target["sha256"]==r["sha256"] and target["base_sha256"]==r["base_sha256"]:
        status="matching"
    else:
        status="conflicting"
    approval=("unknown" if status!="matching" else
              "recorded_approved" if target["approved_at"] is not None else "recorded_unapproved")
    return {"schema_version":1,"reference":r,"observed_at":now,"candidate_state":row[0],
            "target":target,"head":head,"status":status,"approval_status":approval,
            "read_only":True,"recorded_only":True,"recorded_payloads_checked":True,
            "source_bytes_checked":False,"current_eligibility_checked":False,
            "write_attempt_verified":False,"absence_proves_failure":False,
            "revision_written":False,"approval_written":False,"rendering_enabled":False,
            "launch_authorized":False,"publishing_enabled":False}


def report(data_dir,raw,*,clock=time.time):
    r=_request(raw)
    with publication_inspection.database(data_dir) as conn:
        with conn:
            conn.execute("BEGIN")
            return observe_locked(conn,r,_epoch(int(clock())))
