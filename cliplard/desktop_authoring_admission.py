"""Fresh internal admission for confirmed timeline/caption authoring.

The fixed desktop routes remain ordinary idle-guarded writers until the
app-owned lifecycle is connected. No replay, rendering or publication API.
"""
import json
import time

from . import desktop_timeline_editor as timeline, desktop_caption_editor as caption
from . import local_write_recovery as journal, publication_drafts as drafts
from .crop_plans import _payload,_digest
from .scheduler_config import _epoch

MAX_RECEIPT=60000


def _request(kind,raw):
    if kind=="timeline":
        editor=timeline
    elif kind=="caption":
        editor=caption
    else:
        raise ValueError("Unsupported authoring admission kind")
    request=editor._request(raw)
    if request["mode"] not in ("save","approve"):
        raise ValueError("Confirmed authoring write required")
    return editor,request


def admit_fresh(conn,kind,raw,*,clock=time.time):
    """Commit a freshly checked exact reference under an immediate lock."""
    if conn.in_transaction:
        raise ValueError("Fresh authoring admission requires idle connection")
    editor,request=_request(kind,raw)
    with conn:
        conn.execute("BEGIN IMMEDIATE")
        slot=journal.read_locked(conn)[kind]
        if slot["phase"]!="idle":
            raise ValueError("Local recovery slot unavailable")
        now=_epoch(int(clock()))
        reference=journal._reference(kind,drafts._json(editor._write_reference(conn,request,now)))
        admitted_at=_epoch(int(clock()))
        if admitted_at<now:
            raise ValueError("Local admission clock regressed")
        return journal._admit_locked(conn,kind,reference,
            expected_generation=slot["generation"],admitted_at=admitted_at)


def _check_receipt(kind,request,result,reference,observation,now):
    """Cross-check the trusted editor receipt against recorded evidence.

    The editor owns complete plan and response construction; this boundary
    verifies scope, operation, payload, plan identity, history and authority.
    """
    mode=request["mode"]
    flags=("source_modified","media_rendered","rendering_enabled","launch_authorized","publishing_enabled")
    if kind=="timeline":
        flags+=("approval_modified",)
    else:
        flags+=("transcript_modified","candidate_approval_modified","style_saved")
    common={"schema_version","mode","campaign_id","candidate_id","observed_at","base_sha256",
            "head","status","history","history_truncated","plan","read_only",
            "source_and_permission_checked","revision_written",*flags}
    extra=({"candidate_start_ms","candidate_end_ms","decision","crop_plans","invalid_crop_plans",
            "crop_plans_truncated","active_geometry"} if kind=="timeline" else
           {"duration_ms","caption_mode","cues","approval_written"})
    if (not isinstance(result,dict) or set(result)!=common|extra
            or type(result["schema_version"]) is not int or result["schema_version"]!=1
            or result["mode"]!=mode or type(result["observed_at"]) is not int or result["observed_at"]!=now
            or any(result[k]!=reference[k] for k in ("campaign_id","candidate_id","base_sha256"))
            or result["status"]!="current" or result["read_only"] is not False
            or result["source_and_permission_checked"] is not True
            or result["revision_written"] is not (mode=="save")
            or not all(result[k] is False for k in flags)
            or type(result["history_truncated"]) is not bool):
        raise ValueError("Fenced authoring receipt mismatch")
    target=observation["target"]
    if (observation["status"]!="matching" or observation["reference"]!=reference
            or observation["observed_at"]!=now or observation["candidate_state"]!="approved"
            or target is None or target!=observation["head"]
            or drafts._json(result["head"])!=drafts._json(target)
            or any(target[k]!=reference[k] for k in ("revision","sha256","base_sha256"))
            or not isinstance(result["history"],list) or not result["history"]):
        raise ValueError("Fenced authoring recorded result mismatch")
    history_head={k:value for k,value in target.items() if k!="base_sha256"}
    if drafts._json(result["history"][0])!=drafts._json(history_head):
        raise ValueError("Fenced authoring history mismatch")
    if kind=="timeline":
        payload={"base_sha256":reference["base_sha256"],"decision":result["decision"]}
        if result["decision"]!=request["decision"] or target["created_at"]!=now:
            raise ValueError("Fenced timeline receipt mismatch")
    else:
        payload={"base_sha256":reference["base_sha256"],"mode":result["caption_mode"],"cues":result["cues"]}
        if (result["approval_written"] is not (mode=="approve")
                or observation["approval_status"]!=("recorded_approved" if mode=="approve" else "recorded_unapproved")
                or target["approved_at"]!=(now if mode=="approve" else None)
                or (mode=="save" and (target["created_at"]!=now or result["caption_mode"]!=request["caption_mode"]))):
            raise ValueError("Fenced caption receipt mismatch")
    if _digest(_payload(payload))!=reference["sha256"]:
        raise ValueError("Fenced authoring payload mismatch")
    plan=result["plan"]
    if mode=="save":
        if not isinstance(plan,dict) or plan.get("plan_sha256")!=reference["plan_sha256"]:
            raise ValueError("Fenced authoring plan mismatch")
        plan_body={k:value for k,value in plan.items() if k!="plan_sha256"}
        if (_digest(_payload(plan_body))!=reference["plan_sha256"]
                or plan.get("payload_sha256")!=reference["sha256"]
                or plan.get("next_revision")!=reference["revision"]):
            raise ValueError("Fenced authoring plan mismatch")
    elif plan is not None:
        raise ValueError("Fenced authoring plan mismatch")
    if len(json.dumps(result).encode("ascii"))+1>MAX_RECEIPT:
        raise ValueError("Fenced authoring receipt too large")


def execute_admitted(conn,kind,raw,*,reference,generation,admitted_at,clock=time.time):
    """Consume a newly created generation once; never resume a prior intent."""
    editor,request=_request(kind,raw)
    reference=journal._reference(kind,drafts._json(reference))
    with journal.fenced_database_write(conn,kind,reference,generation=generation,admitted_at=admitted_at):
        now=_epoch(int(clock()))
        if now<admitted_at:
            raise ValueError("Local write clock regressed")
        result=editor._report_locked(conn,request,now,expected_reference=reference)
        observation=journal._review_locked(conn,kind,now)["observation"]
        _check_receipt(kind,request,result,reference,observation,now)
        return result
