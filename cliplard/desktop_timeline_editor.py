"""Desktop non-destructive timeline revision preview and confirmed save."""
import json
import time

from . import timeline_editor as editor,publication_inspection
from .crop_plans import _payload,_digest,_hex,read_plan
from .desktop_validation import parse_request,safe_text
from .publication_drafts import _id
from .scheduler_config import _epoch

MAX_INPUT=16384
MAX_RESPONSE=60000
MAX_HISTORY=25
MAX_CROP_PLANS=25
_SELECTION={"mode","campaign_id","candidate_id"}
_EDIT={"expected_revision","expected_base_sha256","expected_head_sha256","decision"}
_DECISION={"start_ms","end_ms","crop_plan_id","crop_plan_sha256","keyframes"}


def _decision(value):
    if not isinstance(value,dict) or set(value)!=_DECISION:
        raise ValueError("Invalid timeline decision")
    start,end=value["start_ms"],value["end_ms"]
    if type(start) is not int or type(end) is not int or not 0<=start<=end-1000<=600000-1000:
        raise ValueError("Invalid timeline trim")
    identifier,digest,frames=(value[k] for k in ("crop_plan_id","crop_plan_sha256","keyframes"))
    if not isinstance(frames,list) or len(frames)>editor.MAX_KEYFRAMES:
        raise ValueError("Invalid timeline keyframes")
    if identifier is None:
        if digest is not None or frames:
            raise ValueError("Unexpected timeline crop geometry")
    elif not safe_text(identifier,128) or not identifier.strip() or not _hex(digest) or not frames:
        raise ValueError("Invalid timeline crop identity")
    previous=-1
    for frame in frames:
        if (not isinstance(frame,dict) or set(frame)!={"time_ms","x","y"}
                or any(type(v) is not int for v in frame.values())
                or not previous<frame["time_ms"]<end-start
                or not 0<=frame["x"]<=16384 or not 0<=frame["y"]<=16384
                or frame["x"]%2 or frame["y"]%2):
            raise ValueError("Invalid timeline keyframe")
        previous=frame["time_ms"]
    if frames and frames[0]["time_ms"]!=0:
        raise ValueError("First keyframe must start at zero")
    return value


def _request(raw):
    r=parse_request(raw,MAX_INPUT)
    if not isinstance(r,dict) or not isinstance(r.get("mode"),str):
        raise ValueError("Invalid timeline editor request")
    mode=r["mode"]
    fields={"open":_SELECTION,"prepare":_SELECTION|_EDIT,
            "save":_SELECTION|_EDIT|{"confirmed","plan_sha256"}}
    if mode not in fields or set(r)!=fields[mode]:
        raise ValueError("Invalid timeline editor fields")
    _id(r["campaign_id"])
    _id(r["candidate_id"])
    if mode!="open":
        rev=r["expected_revision"]
        head=r["expected_head_sha256"]
        if (type(rev) is not int or not 0<=rev<editor.MAX_REVISIONS
                or not _hex(r["expected_base_sha256"])
                or (head is not None if rev==0 else not _hex(head))):
            raise ValueError("Invalid timeline revision reference")
        _decision(r["decision"])
        if mode=="save" and (r["confirmed"] is not True or not _hex(r["plan_sha256"])):
            raise ValueError("Explicit exact timeline save confirmation required")
    return r


def _head(conn,candidate,now):
    stored=conn.execute("""SELECT revision,
        CASE WHEN typeof(payload_json)='text' AND length(CAST(payload_json AS BLOB))<=?
             THEN payload_json END,payload_sha256,created_at
        FROM timeline_revisions WHERE candidate_id=? ORDER BY revision DESC LIMIT 1""",
        (editor.MAX_PAYLOAD,candidate)).fetchone()
    if stored is None:
        return None,None
    rev,raw,digest,created=stored
    if (type(rev) is not int or not 1<=rev<=editor.MAX_REVISIONS or not _hex(digest)
            or type(created) is not int or not 0<=created<=now):
        raise ValueError("Invalid recorded timeline head")
    payload=editor._decode(stored)
    if _payload(payload)!=raw:
        raise ValueError("Noncanonical timeline revision")
    _decision(payload["decision"])
    return {"revision":rev,"sha256":digest,"created_at":created,
            "base_sha256":payload["base_sha256"]},payload["decision"]


def _history(conn,cid,candidate,now):
    rows=editor.history(conn,cid,candidate,limit=MAX_HISTORY+1 if MAX_HISTORY<100 else 100)
    previous=editor.MAX_REVISIONS+1
    for row in rows:
        if (type(row["revision"]) is not int or not 1<=row["revision"]<previous
                or not _hex(row["sha256"]) or type(row["created_at"]) is not int
                or not 0<=row["created_at"]<=now):
            raise ValueError("Invalid recorded timeline history")
        previous=row["revision"]
    return rows[:MAX_HISTORY],len(rows)>MAX_HISTORY


def _geometry(conn,cid,row,identifier):
    if not safe_text(identifier,128) or not identifier.strip():
        raise ValueError("Invalid crop identity")
    digest,plan=read_plan(conn,cid,row,identifier)
    point=plan["points"][0]
    return {"id":identifier,"sha256":digest,"source_width":plan["source_width"],
            "source_height":plan["source_height"],"width":point["width"],"height":point["height"],
            "initial_x":point["x"],"initial_y":point["y"]}


def _snapshot(conn,cid,candidate,now):
    row,base=editor._base(conn,cid,candidate,lambda:now)
    if (type(row["start_ms"]) is not int or type(row["end_ms"]) is not int
            or not 0<=row["start_ms"]<=row["end_ms"]-1000<=599000
            or type(row["reviewed_at"]) is not int or not 0<=row["reviewed_at"]<=now):
        raise ValueError("Invalid timeline candidate range")
    head,decision=_head(conn,candidate,now)
    default=editor._default(row)
    status="new" if head is None else "stale"
    if head is not None and head["base_sha256"]==base:
        try:
            editor.validate_decision(conn,cid,row,decision)
            status="current"
        except ValueError:
            pass
    current=decision if status=="current" else default
    history,truncated=_history(conn,cid,candidate,now)
    if head is None and history or head is not None and (not history or
            any(history[0][k]!=head[k] for k in ("revision","sha256","created_at"))):
        raise ValueError("Timeline history head changed")
    identifiers=conn.execute("""SELECT id FROM crop_plans WHERE candidate_id=?
        ORDER BY created_at DESC,id LIMIT ?""",(candidate,MAX_CROP_PLANS+1)).fetchall()
    geometry=[]
    invalid=0
    for (identifier,) in identifiers[:MAX_CROP_PLANS]:
        try:
            geometry.append(_geometry(conn,cid,row,identifier))
        except ValueError:
            invalid+=1
    # A current revision can reference an older still-valid plan outside the
    # listing limit. Include its exact geometry separately, not an invented default.
    active_geometry=None if current["crop_plan_id"] is None else _geometry(conn,cid,row,current["crop_plan_id"])
    return row,base,head,status,current,history,truncated,geometry,invalid,len(identifiers)>MAX_CROP_PLANS,active_geometry


def _plan(conn,r,row,base,head):
    revision=0 if head is None else head["revision"]
    digest=None if head is None else head["sha256"]
    if (r["expected_revision"]!=revision or r["expected_head_sha256"]!=digest
            or r["expected_base_sha256"]!=base or revision>=editor.MAX_REVISIONS):
        raise ValueError("Timeline changed; reload before preparing")
    decision=editor.validate_decision(conn,r["campaign_id"],row,r["decision"])
    payload=_payload({"base_sha256":base,"decision":decision})
    if len(payload.encode("utf-8"))>editor.MAX_PAYLOAD:
        raise ValueError("Oversized timeline revision")
    geometry=None if decision["crop_plan_id"] is None else _geometry(conn,r["campaign_id"],row,decision["crop_plan_id"])
    plan={"campaign_id":r["campaign_id"],"candidate_id":r["candidate_id"],"base_sha256":base,
          "expected_revision":revision,"expected_head_sha256":digest,"next_revision":revision+1,
          "payload_sha256":_digest(payload),"decision":decision,"geometry":geometry,
          "duration_ms":decision["end_ms"]-decision["start_ms"]}
    return {**plan,"plan_sha256":_digest(_payload(plan))}


def report(data_dir,raw,*,clock=time.time):
    r=_request(raw)
    cid,candidate,mode=(r[k] for k in ("campaign_id","candidate_id","mode"))
    now=_epoch(int(clock()))
    write=mode=="save"
    opener=publication_inspection.confirmed_write_database if write else publication_inspection.database
    with opener(data_dir) as conn:
        with conn:
            conn.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            if write:
                from .local_write_recovery import require_authoring_writer_locked
                require_authoring_writer_locked(conn,"timeline")
            return _report_locked(conn,r,now)


def _report_locked(conn,r,now,*,reference_only=False,expected_reference=None):
    """Trusted caller owns the transaction; reference-only never mutates."""
    if not conn.in_transaction:
        raise ValueError("Authoring operation requires active transaction")
    _epoch(now)
    cid,candidate,mode=(r[k] for k in ("campaign_id","candidate_id","mode"))
    write=mode=="save"
    if (reference_only or expected_reference is not None) and not write:
        raise ValueError("Confirmed authoring write required")
    row,base,head,status,current,history,truncated,geometry,invalid,crop_truncated,active=_snapshot(conn,cid,candidate,now)
    plan=None
    if mode!="open":
        plan=_plan(conn,r,row,base,head)
    if write:
        if plan["plan_sha256"]!=r["plan_sha256"]:
            raise ValueError("Timeline preparation changed; prepare again")
        reference={"campaign_id":cid,"candidate_id":candidate,"revision":plan["next_revision"],
                   "sha256":plan["payload_sha256"],"base_sha256":base,"plan_sha256":plan["plan_sha256"]}
        if reference_only:
            return reference
        if expected_reference is not None and reference!=expected_reference:
            raise ValueError("Timeline admission reference changed")
        saved=editor._save_locked(conn,cid,candidate,plan["decision"],
            expected_revision=plan["expected_revision"],expected_base_sha256=base,clock=lambda:now)
        if (saved["revision"]!=plan["next_revision"] or saved["revision_sha256"]!=plan["payload_sha256"]
                or saved["base_sha256"]!=base or saved["decision"]!=plan["decision"]):
            raise ValueError("Timeline save receipt mismatch")
        head,current=_head(conn,candidate,now)
        if (head is None or head["revision"]!=reference["revision"] or
                head["sha256"]!=reference["sha256"] or head["base_sha256"]!=base or
                head["created_at"]!=now or current!=plan["decision"]):
            raise ValueError("Timeline recorded receipt mismatch")
        status="current"
        active=plan["geometry"]
        history,truncated=_history(conn,cid,candidate,now)
    result={"schema_version":1,"mode":mode,"campaign_id":cid,"candidate_id":candidate,"observed_at":now,
            "candidate_start_ms":row["start_ms"],"candidate_end_ms":row["end_ms"],"base_sha256":base,
            "head":head,"status":status,"decision":current,"history":history,"history_truncated":truncated,
            "crop_plans":geometry,"invalid_crop_plans":invalid,"crop_plans_truncated":crop_truncated,
            "active_geometry":active,"plan":plan,"read_only":not write,"source_and_permission_checked":True,
            "revision_written":write,"source_modified":False,"approval_modified":False,
            "media_rendered":False,"rendering_enabled":False,"launch_authorized":False,"publishing_enabled":False}
    if len(json.dumps(result).encode("ascii"))+1>MAX_RESPONSE:
        raise ValueError("Timeline editor response too large")
    return result


def _write_reference(conn,r,now):
    return _report_locked(conn,r,now,reference_only=True)
