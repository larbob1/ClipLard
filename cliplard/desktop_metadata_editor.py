"""Bounded desktop metadata authoring with separate confirmed local writes."""
import time

from . import metadata_editor as editor,publication_drafts as drafts,publication_inspection
from .crop_plans import _hex
from .desktop_validation import parse_request
from .scheduler_config import _epoch

MAX_INPUT=16384
_SELECTION={"mode","campaign_id","candidate_id","platform"}
_PREPARE={"expected_revision","expected_base_sha256","expected_head_sha256","metadata"}
_APPROVE={"expected_revision","expected_base_sha256","expected_head_sha256","confirmed"}


def _request(raw):
    value=parse_request(raw,MAX_INPUT)
    if not isinstance(value,dict):
        raise ValueError("Invalid metadata editor request")
    mode=value.get("mode")
    fields={"open":_SELECTION,"prepare":_SELECTION|_PREPARE,
            "save":_SELECTION|_PREPARE|{"confirmed","plan_sha256"},
            "approve":_SELECTION|_APPROVE}
    if not isinstance(mode,str) or mode not in fields or set(value)!=fields[mode]:
        raise ValueError("Invalid metadata editor fields")
    drafts._id(value["campaign_id"]);drafts._id(value["candidate_id"])
    platform=value["platform"]
    if not isinstance(platform,str) or platform not in drafts.LIMITS:
        raise ValueError("Invalid metadata platform")
    if mode in ("prepare","save","approve"):
        revision=value["expected_revision"]
        head=value["expected_head_sha256"]
        low,high=(1,editor.MAX_REVISIONS) if mode=="approve" else (0,editor.MAX_REVISIONS-1)
        if (type(revision) is not int or not low<=revision<=high
                or not _hex(value["expected_base_sha256"])
                or (head is not None if revision==0 else not _hex(head))):
            raise ValueError("Invalid metadata revision reference")
        if mode in ("prepare","save"):
            editor._validate(platform,value["metadata"])
        if mode in ("save","approve") and value["confirmed"] is not True:
            raise ValueError("Explicit metadata confirmation required")
        if mode=="save" and not _hex(value["plan_sha256"]):
            raise ValueError("Invalid prepared metadata plan")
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


def _save(conn,request,base,texts,current,now):
    plan=_plan(request,base,texts,current)
    if plan["plan_sha256"]!=request["plan_sha256"]:
        raise ValueError("Metadata preparation changed; prepare again")
    raw=drafts._json({"schema_version":1,"base_sha256":base,"origin":"manual",
                      "metadata":plan["metadata"]})
    row=(plan["next_revision"],raw,plan["payload_sha256"],now,None)
    conn.execute("INSERT INTO metadata_revisions VALUES (?,?,?,?,?,?,?)",
                 (request["candidate_id"],request["platform"],*row))
    return {**editor._public(row,request["platform"],base,texts),
            "created_at":now,"approved_at":None},plan


def _approve(conn,request,base,current,now):
    if (current is None or current["revision"]!=request["expected_revision"]
            or current["sha256"]!=request["expected_head_sha256"]
            or base!=request["expected_base_sha256"] or current["stale"]
            or current["approved_at"] is not None
            or current["origin"]=="extractive_fixture_v1" and not current["extractive_match"]):
        raise ValueError("Exact unapproved metadata revision required")
    changed=conn.execute("""UPDATE metadata_revisions SET approved_at=?
        WHERE candidate_id=? AND platform=? AND revision=? AND payload_sha256=?
        AND approved_at IS NULL""",(now,request["candidate_id"],request["platform"],
        current["revision"],current["sha256"])).rowcount
    if changed!=1:
        raise ValueError("Metadata approval changed")
    return {**current,"approved":True,"approved_at":now}


def report(data_dir,raw,*,clock=time.time):
    request=_request(raw)
    cid,identifier,platform=(request[k] for k in ("campaign_id","candidate_id","platform"))
    mode=request["mode"]
    write=mode in ("save","approve")
    now=_epoch(int(clock()))
    opener=publication_inspection.confirmed_write_database if write else publication_inspection.database
    with opener(data_dir) as conn:
        with conn:
            conn.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            base,texts,current=_snapshot(conn,cid,identifier,platform,now)
            plan=None
            if mode=="prepare":
                plan=_plan(request,base,texts,current)
            elif mode=="save":
                current,plan=_save(conn,request,base,texts,current,now)
            elif mode=="approve":
                current=_approve(conn,request,base,current,now)
            return {"schema_version":1,"mode":mode,"campaign_id":cid,
                    "candidate_id":identifier,"platform":platform,"observed_at":now,
                    "base_sha256":base,"current":current,"plan":plan,
                    "read_only":not write,"local_candidate_checked":True,
                    "revision_written":mode=="save","approval_written":mode=="approve","draft_written":False,
                    "semantic_accuracy_verified":False,"platform_contacted":False,
                    "publication_permission_verified":False,"published":False,
                    "publishing_enabled":False}
