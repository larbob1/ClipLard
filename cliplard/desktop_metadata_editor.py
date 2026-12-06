"""Read-only desktop metadata authoring preparation; no save or approval."""
import time

from . import metadata_editor as editor,publication_drafts as drafts,publication_inspection
from .crop_plans import _hex
from .desktop_validation import parse_request
from .scheduler_config import _epoch

MAX_INPUT=16384
_SELECTION={"mode","campaign_id","candidate_id","platform"}
_PREPARE={"expected_revision","expected_base_sha256","expected_head_sha256","metadata"}


def _request(raw):
    value=parse_request(raw,MAX_INPUT)
    if not isinstance(value,dict):
        raise ValueError("Invalid metadata editor request")
    mode=value.get("mode")
    if mode not in ("open","prepare") or set(value)!=(_SELECTION if mode=="open" else _SELECTION|_PREPARE):
        raise ValueError("Invalid metadata editor fields")
    drafts._id(value["campaign_id"]);drafts._id(value["candidate_id"])
    platform=value["platform"]
    if not isinstance(platform,str) or platform not in drafts.LIMITS:
        raise ValueError("Invalid metadata platform")
    if mode=="prepare":
        revision=value["expected_revision"]
        head=value["expected_head_sha256"]
        if (type(revision) is not int or not 0<=revision<editor.MAX_REVISIONS
                or not _hex(value["expected_base_sha256"])
                or (head is not None if revision==0 else not _hex(head))):
            raise ValueError("Invalid metadata revision reference")
        editor._validate(platform,value["metadata"])
    return value


def _snapshot(conn,cid,identifier,platform,now):
    if not conn.in_transaction:
        raise ValueError("Metadata snapshot requires active transaction")
    base,texts=editor._context(conn,cid,identifier,platform,lambda:now)
    head=conn.execute("""SELECT revision,
        CASE WHEN typeof(payload_json)='text' AND length(CAST(payload_json AS BLOB))<=?
             THEN payload_json ELSE NULL END,
        payload_sha256,created_at,approved_at FROM metadata_revisions
        WHERE candidate_id=? AND platform=? ORDER BY revision DESC LIMIT 1""",
        (editor.MAX_INPUT,identifier,platform)).fetchone()
    current=None
    if head is not None:
        revision,raw,digest,created,approved=head
        if (type(revision) is not int or not 1<=revision<=editor.MAX_REVISIONS
                or not _hex(digest) or not isinstance(raw,str)
                or type(created) is not int or not 0<=created<=now
                or approved is not None and (type(approved) is not int or not created<=approved<=now)):
            raise ValueError("Invalid metadata head")
        data=editor._decode(head,platform)
        if drafts._json(data)!=raw:
            raise ValueError("Noncanonical metadata head")
        current={**editor._public(head,platform,base,texts),
                 "created_at":created,"approved_at":approved}
    return base,texts,current


def _plan(request,base,texts,current):
    revision=current["revision"] if current else 0
    head_digest=current["sha256"] if current else None
    if (revision!=request["expected_revision"] or head_digest!=request["expected_head_sha256"]
            or base!=request["expected_base_sha256"] or revision>=editor.MAX_REVISIONS):
        raise ValueError("Metadata changed; reload editor")
    metadata=request["metadata"]
    payload={"schema_version":1,"base_sha256":base,"origin":"manual","metadata":metadata}
    raw=drafts._json(payload)
    if len(raw.encode("utf-8"))>editor.MAX_INPUT:
        raise ValueError("Oversized canonical metadata revision")
    plan={"campaign_id":request["campaign_id"],"candidate_id":request["candidate_id"],
          "platform":request["platform"],"base_sha256":base,
          "expected_revision":revision,"expected_head_sha256":head_digest,
          "expected_head_approved_at":current["approved_at"] if current else None,
          "next_revision":revision+1,"payload_sha256":drafts._digest(raw),
          "metadata":metadata,"origin":"manual","extractive_match":editor._grounded(metadata,texts)}
    return {**plan,"plan_sha256":drafts._digest(drafts._json(plan))}


def report(data_dir,raw,*,clock=time.time):
    request=_request(raw)
    cid,identifier,platform=(request[k] for k in ("campaign_id","candidate_id","platform"))
    now=_epoch(int(clock()))
    with publication_inspection.database(data_dir) as conn:
        with conn:
            conn.execute("BEGIN")
            base,texts,current=_snapshot(conn,cid,identifier,platform,now)
            plan=_plan(request,base,texts,current) if request["mode"]=="prepare" else None
            return {"schema_version":1,"mode":request["mode"],"campaign_id":cid,
                    "candidate_id":identifier,"platform":platform,"observed_at":now,
                    "base_sha256":base,"current":current,"plan":plan,
                    "read_only":True,"local_candidate_checked":True,
                    "revision_written":False,"approval_written":False,"draft_written":False,
                    "semantic_accuracy_verified":False,"platform_contacted":False,
                    "publication_permission_verified":False,"published":False,
                    "publishing_enabled":False}
