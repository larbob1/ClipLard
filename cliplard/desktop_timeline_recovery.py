"""Historical exact revision inspection; no source reads or write attribution."""
import time

from . import publication_inspection,timeline_editor as editor
from .crop_plans import _hex,_payload
from .desktop_timeline_editor import _decision,_head
from .desktop_validation import parse_request
from .publication_drafts import _id,_json
from .scheduler_config import _epoch

MAX_INPUT=1024
_FIELDS={"campaign_id","candidate_id","revision","sha256","base_sha256","plan_sha256"}


def _request(raw):
    r=parse_request(raw,MAX_INPUT)
    if not isinstance(r,dict) or set(r)!=_FIELDS:
        raise ValueError("Invalid timeline recovery reference")
    _id(r["campaign_id"])
    _id(r["candidate_id"])
    if (type(r["revision"]) is not int or not 1<=r["revision"]<=editor.MAX_REVISIONS
            or not all(_hex(r[k]) for k in ("sha256","base_sha256","plan_sha256"))):
        raise ValueError("Invalid timeline recovery revision")
    return r


def _exact(conn,r,now):
    stored=conn.execute("""SELECT revision,
        CASE WHEN typeof(payload_json)='text' AND length(CAST(payload_json AS BLOB))<=?
             THEN payload_json END,payload_sha256,created_at
        FROM timeline_revisions WHERE candidate_id=? AND revision=?""",
        (editor.MAX_PAYLOAD,r["candidate_id"],r["revision"])).fetchone()
    if stored is None:
        return None
    revision,raw,digest,created=stored
    if (type(revision) is not int or revision!=r["revision"] or not _hex(digest)
            or type(created) is not int or not 0<=created<=now):
        raise ValueError("Invalid recorded timeline revision")
    payload=editor._decode(stored)
    if _payload(payload)!=raw:
        raise ValueError("Noncanonical timeline revision")
    _decision(payload["decision"])
    return {"revision":revision,"sha256":digest,"base_sha256":payload["base_sha256"],"created_at":created}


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
    target=_exact(conn,r,now)
    head,_=_head(conn,r["candidate_id"],now)
    if (target is not None and (head is None or head["revision"]<target["revision"]
            or head["created_at"]<target["created_at"]
            or head["revision"]==target["revision"] and head!=target)
            or target is None and head is not None and head["revision"]==r["revision"]):
        raise ValueError("Inconsistent timeline recovery head")
    if target is None:
        status="absent"
    elif target["sha256"]==r["sha256"] and target["base_sha256"]==r["base_sha256"]:
        status="matching"
    else:
        status="conflicting"
    return {"schema_version":1,"reference":r,"observed_at":now,
            "candidate_state":row[0],"target":target,"head":head,"status":status,
            "read_only":True,"recorded_only":True,"recorded_payloads_checked":True,
            "source_bytes_checked":False,"current_eligibility_checked":False,
            "save_attempt_verified":False,"absence_proves_failure":False,
            "revision_written":False,"rendering_enabled":False,
            "launch_authorized":False,"publishing_enabled":False}


def report(data_dir,raw,*,clock=time.time):
    r=_request(raw)
    with publication_inspection.database(data_dir) as conn:
        with conn:
            conn.execute("BEGIN")
            return observe_locked(conn,r,_epoch(int(clock())))
