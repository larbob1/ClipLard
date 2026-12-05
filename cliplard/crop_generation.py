"""Durable explicit local crop generation, with atomic plan completion."""
import time
from uuid import uuid4

from .campaigns import get_campaign
from .clip_candidates import _row, _check_candidate, load_approved_candidate
from .crop_plans import FIELDS, _hex, _payload, _digest, validate_plan, read_plan
from .media_slots import running_count, ResourceDeferred, media_slot
from .media_tasks import _permission_digest
from .processing_input import _permission
from .resources import admission
from .settings import read_settings
from .subject_detector import LocalCascade
from .subject_pipeline import preview_crop
import json

_COLUMNS = ("id","campaign_id","candidate_id","request_json","request_sha256",
            "state","attempts","slot_id","plan_id","created_at")


def _get(conn,campaign_id,task_id):
    row=conn.execute("SELECT * FROM crop_generation_tasks WHERE campaign_id=? AND id=?",
                     (campaign_id,task_id)).fetchone()
    if row is None:
        raise ValueError("Unknown crop task")
    return dict(zip(_COLUMNS,row))


def _public(row):
    return {k:v for k,v in row.items() if k not in ("request_json","slot_id")}


def _request(row):
    raw=row["request_json"]
    if not isinstance(raw,str) or len(raw)>32768 or _digest(raw)!=row["request_sha256"]:
        raise ValueError("Crop request integrity failed")
    try:
        data=json.loads(raw)
    except (ValueError,RecursionError) as exc:
        raise ValueError("Invalid crop request JSON") from exc
    if (not isinstance(data,dict) or not isinstance(data.get("candidate"),dict)
            or data["candidate"].get("id")!=row["candidate_id"]):
        raise ValueError("Crop request scope changed")
    if (not _hex(data.get("model_sha256")) or type(data.get("interval_ms")) is not int
            or not 2000<=data["interval_ms"]<=10000
            or not _hex(data.get("permission_sha256"))
            or ("automatic" in data and type(data["automatic"]) is not bool)):
        raise ValueError("Invalid crop request fields")
    return data


def _current(conn,campaign_id,data,clock):
    if get_campaign(conn,campaign_id).paused:
        raise ValueError("Campaign paused")
    row=_row(conn,campaign_id,data["candidate"]["id"])
    if row!=data["candidate"] or row["state"]!="approved":
        raise ValueError("Crop candidate changed")
    _check_candidate(conn,campaign_id,row,clock=clock)
    path=conn.execute("SELECT path FROM transcripts WHERE id=? AND campaign_id=?",
                      (row["transcript_id"],campaign_id)).fetchone()[0]
    permission=_permission(conn,campaign_id,path)
    if permission is None or _permission_digest(permission)!=data["permission_sha256"]:
        raise ValueError("Crop permission changed")
    return row


def policy(conn,campaign_id):
    get_campaign(conn,campaign_id)
    return _read_policy(conn,campaign_id)


def _read_policy(conn,campaign_id):
    """Read stored policy after the caller has validated campaign scope."""
    row=conn.execute("SELECT enabled,model_sha256,interval_ms FROM crop_generation_policies WHERE campaign_id=?",
                     (campaign_id,)).fetchone()
    enabled,model,interval=row or (0,"",2000)
    return {"enabled":bool(enabled),"model_sha256":model,"interval_ms":interval}


def configure(conn,campaign_id,*,enabled,model_sha256=None,interval_ms=2000):
    if conn.in_transaction or type(enabled) is not bool or type(interval_ms) is not int or not 2000<=interval_ms<=10000:
        raise ValueError("Invalid crop generation policy")
    if enabled and not _hex(model_sha256):
        raise ValueError("Explicit cascade asset digest required")
    with conn:
        conn.execute("BEGIN IMMEDIATE")
        old=policy(conn,campaign_id)
        if not enabled:
            model_sha256,interval_ms=old["model_sha256"],old["interval_ms"]
        conn.execute("""INSERT INTO crop_generation_policies VALUES (?,?,?,?,'')
            ON CONFLICT(campaign_id) DO UPDATE SET enabled=excluded.enabled,
            model_sha256=excluded.model_sha256,interval_ms=excluded.interval_ms,cursor=''""",
            (campaign_id,int(enabled),model_sha256,interval_ms))
    return policy(conn,campaign_id)


def _active(conn,campaign_id):
    campaign=get_campaign(conn,campaign_id)
    configured=_read_policy(conn,campaign_id)
    if campaign.paused or campaign.automation_mode=="manual" or not configured["enabled"]:
        raise ResourceDeferred(("crop_workflow_disabled",))
    return configured


def _automatic_check(conn,campaign_id,data):
    if data.get("automatic",False):
        p=_active(conn,campaign_id)
        if (p["model_sha256"],p["interval_ms"])!=(data["model_sha256"],data["interval_ms"]):
            raise ResourceDeferred(("crop_policy_changed",))


def enqueue(conn,campaign_id,candidate_id,*,model_sha256,interval_ms=2000,clock=time.time):
    if (conn.in_transaction or not _hex(model_sha256) or type(interval_ms) is not int
            or not 2000<=interval_ms<=10000):
        raise ValueError("Invalid crop generation request")
    candidate=load_approved_candidate(conn,campaign_id,candidate_id,clock=clock)
    with conn:
        conn.execute("BEGIN IMMEDIATE")
        return _enqueue_locked(conn,campaign_id,candidate,model_sha256,interval_ms,clock)


def _enqueue_locked(conn,campaign_id,candidate,model_sha256,interval_ms,clock,*,automatic=False):
    if not conn.in_transaction:
        raise ValueError("Crop enqueue requires writer transaction")
    candidate_id=candidate["id"]
    path=conn.execute("SELECT path FROM transcripts WHERE id=? AND campaign_id=?",
                      (candidate["transcript_id"],campaign_id)).fetchone()[0]
    data={"candidate":candidate,"permission_sha256":_permission_digest(
          _permission(conn,campaign_id,path)),"model_sha256":model_sha256,"interval_ms":interval_ms}
    if automatic:
        data["automatic"]=True
        _automatic_check(conn,campaign_id,data)
    _current(conn,campaign_id,data,clock)
    raw=_payload(data)
    if len(raw)>32768:
        raise ValueError("Oversized crop request")
    digest=_digest(raw)
    old=conn.execute("""SELECT id FROM crop_generation_tasks WHERE request_sha256=?
        AND state IN ('queued','running','completed')""",(digest,)).fetchone()
    if old:
        task=_get(conn,campaign_id,old[0])
        if task["state"]=="completed":
            read_plan(conn,campaign_id,candidate,task["plan_id"])
        return _public(task)
    if automatic and conn.execute("SELECT 1 FROM crop_generation_tasks WHERE request_sha256=?",(digest,)).fetchone():
        raise ValueError("Explicit retry or cancellation resolution required")
    if conn.execute("""SELECT 1 FROM crop_generation_tasks WHERE candidate_id=?
            AND state IN ('queued','running')""",(candidate_id,)).fetchone():
        raise ValueError("Candidate already has active crop work")
    identifier=uuid4().hex
    conn.execute("""INSERT INTO crop_generation_tasks
        (id,campaign_id,candidate_id,request_json,request_sha256,state,created_at)
        VALUES (?,?,?,?,?,'queued',?)""",(identifier,campaign_id,candidate_id,raw,digest,int(clock())))
    return _public(_get(conn,campaign_id,identifier))


def tick(conn,campaign_id,sample,*,clock=time.time):
    """Schedule at most one new approved candidate, never execute a detector."""
    if conn.in_transaction:
        raise ValueError("Crop scheduler requires idle connection")
    configured=_active(conn,campaign_id)
    blocked=0
    with media_slot(conn,"inspect",sample,clock=clock):
        with conn:
            conn.execute("BEGIN IMMEDIATE")
            if _active(conn,campaign_id)!=configured:
                raise ResourceDeferred(("crop_policy_changed",))
            cursor=conn.execute("SELECT cursor FROM crop_generation_policies WHERE campaign_id=?",
                                (campaign_id,)).fetchone()[0]
            query="""SELECT c.id FROM clip_candidates c JOIN transcripts t ON t.id=c.transcript_id
                WHERE t.campaign_id=? AND c.state='approved' AND c.id>?
                AND NOT EXISTS(SELECT 1 FROM rendered_clips r WHERE r.candidate_id=c.id
                    AND r.state IN ('prepared','exported'))
                AND NOT EXISTS(SELECT 1 FROM crop_generation_tasks g WHERE g.candidate_id=c.id
                    AND g.state IN ('queued','running'))
                ORDER BY c.id LIMIT 20"""
            candidates=list(conn.execute(query,(campaign_id,cursor)))
            if not candidates and cursor:
                candidates=list(conn.execute(query,(campaign_id,"")))
                conn.execute("UPDATE crop_generation_policies SET cursor='' WHERE campaign_id=?",(campaign_id,))
            for (candidate_id,) in candidates:
                conn.execute("UPDATE crop_generation_policies SET cursor=? WHERE campaign_id=?",(candidate_id,campaign_id))
                try:
                    candidate=_row(conn,campaign_id,candidate_id)
                    latest=conn.execute("SELECT id FROM crop_plans WHERE candidate_id=? ORDER BY created_at DESC,id DESC LIMIT 1",
                                        (candidate_id,)).fetchone()
                    if latest:
                        try:
                            _,plan=read_plan(conn,campaign_id,candidate,latest[0])
                        except ValueError:
                            plan=None
                        if plan and (plan["model_sha256"],plan["interval_ms"])==(configured["model_sha256"],configured["interval_ms"]):
                            continue
                    task=_enqueue_locked(conn,campaign_id,candidate,configured["model_sha256"],
                                         configured["interval_ms"],clock,automatic=True)
                    if task["state"]=="queued":
                        return {"task":task,"blocked":blocked}
                except (ValueError,OSError):
                    blocked+=1
    return {"task":None,"blocked":blocked}


def next_automatic_task(conn,campaign_id):
    configured=_active(conn,campaign_id)
    # JSON hints route ordinary manual and outdated tasks away from the
    # bounded cursor. Ambiguous hints must reach Python; SQLite's first-key
    # lookup and Python's last-key decoding need not agree.
    rows=conn.execute("""SELECT * FROM crop_generation_tasks WHERE campaign_id=? AND state='queued'
        AND attempts<3 AND CASE WHEN typeof(request_json)='text'
            AND length(request_json)<=32768 AND json_valid(request_json)
            THEN CASE WHEN (SELECT COUNT(*) FROM json_each(request_json)
                    WHERE key IN ('automatic','model_sha256','interval_ms'))=3
                AND json_type(request_json,'$.automatic') IN ('true','false')
                AND json_type(request_json,'$.model_sha256')='text'
                AND json_type(request_json,'$.interval_ms')='integer'
                THEN json_extract(request_json,'$.automatic')=1
                    AND json_extract(request_json,'$.model_sha256')=?
                    AND json_extract(request_json,'$.interval_ms')=?
                WHEN json_type(request_json,'$.automatic') IS NULL
                    AND NOT EXISTS(SELECT 1 FROM json_each(request_json) WHERE key='automatic')
                THEN 0 ELSE 1 END ELSE 0 END
        ORDER BY created_at,id LIMIT 20""",(campaign_id,configured["model_sha256"],configured["interval_ms"]))
    for row in rows:
        task=dict(zip(_COLUMNS,row))
        try:
            data=_request(task)
            if data.get("automatic") is not True:
                continue
            _automatic_check(conn,campaign_id,data)
            candidate=_row(conn,campaign_id,task["candidate_id"])
            if candidate["state"]=="approved" and candidate==data["candidate"]:
                return task["id"]
        except (ValueError,OSError):
            continue
    return None

def list_tasks(conn,campaign_id):
    get_campaign(conn,campaign_id)
    return [_public(dict(zip(_COLUMNS,r))) for r in conn.execute(
        "SELECT * FROM crop_generation_tasks WHERE campaign_id=? ORDER BY created_at DESC,id LIMIT 200",
        (campaign_id,))]


def _claim(conn,campaign_id,task_id,sample,clock):
    with conn:
        conn.execute("BEGIN IMMEDIATE")
        task=_get(conn,campaign_id,task_id)
        data=_request(task)
        if task["state"]!="queued" or task["attempts"]>=3:
            raise ValueError("Crop task not claimable")
        _automatic_check(conn,campaign_id,data)
        _current(conn,campaign_id,data,clock)
        now=int(clock())
        check=admission(read_settings(conn),sample,running=running_count(conn,now),requires_gpu=False)
        if not check["allowed"]:
            raise ResourceDeferred(check["reasons"])
        slot=uuid4().hex
        conn.execute("INSERT INTO media_slots VALUES (?,'inspect',?)",(slot,now))
        conn.execute("UPDATE crop_generation_tasks SET state='running',attempts=attempts+1,slot_id=? WHERE id=?",
                     (slot,task_id))
        return data,slot


def _finish(conn,campaign_id,task_id,slot,state,plan_id=None):
    if conn.execute("""UPDATE crop_generation_tasks SET state=?,slot_id=NULL,plan_id=?
        WHERE campaign_id=? AND id=? AND state='running' AND slot_id=?""",
        (state,plan_id,campaign_id,task_id,slot)).rowcount!=1:
        raise ValueError("Crop task ownership changed")
    conn.execute("DELETE FROM media_slots WHERE id=?",(slot,))


def work(conn,campaign_id,task_id,sample,ffmpeg,ffprobe,model_path,*,clock=time.time):
    """One explicit worker. Model bytes are checked before detector loading.

    The plan insert and completion commit together; process death retains the
    resource reservation until explicitly confirmed stopped. No automatic retry.
    """
    if conn.in_transaction:
        raise ValueError("Crop worker requires idle connection")
    data,slot=_claim(conn,campaign_id,task_id,sample,clock)
    try:
        detector=LocalCascade(model_path,expected_sha256=data["model_sha256"])
        preview=preview_crop(conn,campaign_id,data["candidate"]["id"],ffmpeg,ffprobe,detector,
                             interval_ms=data["interval_ms"],clock=clock)
        plan=validate_plan({k:preview[k] for k in FIELDS},data["candidate"])
        if plan["model_sha256"]!=data["model_sha256"] or plan["interval_ms"]!=data["interval_ms"]:
            raise ValueError("Crop model or interval changed")
        payload=_payload(plan)
        digest=_digest(payload)
        with conn:
            conn.execute("BEGIN IMMEDIATE")
            _automatic_check(conn,campaign_id,data)
            row=_current(conn,campaign_id,data,clock)
            conn.execute("INSERT INTO crop_plans VALUES (?,?,?,?,?) ON CONFLICT(sha256) DO NOTHING",
                         (uuid4().hex,row["id"],digest,payload,int(clock())))
            identifier=conn.execute("SELECT id FROM crop_plans WHERE sha256=?",(digest,)).fetchone()[0]
            if read_plan(conn,campaign_id,row,identifier)!=(digest,plan):
                raise ValueError("Stored crop plan integrity failed")
            _finish(conn,campaign_id,task_id,slot,"completed",identifier)
    except Exception:
        conn.rollback()
        with conn:
            conn.execute("BEGIN IMMEDIATE")
            _finish(conn,campaign_id,task_id,slot,"failed")
    return _public(_get(conn,campaign_id,task_id))


def change_task(conn,campaign_id,task_id,action,*,confirmed=False):
    if conn.in_transaction:
        raise ValueError("Crop control requires idle connection")
    with conn:
        conn.execute("BEGIN IMMEDIATE")
        task=_get(conn,campaign_id,task_id)
        if action=="recover-stopped" and confirmed is True and task["state"]=="running":
            _finish(conn,campaign_id,task_id,task["slot_id"],"failed")
        elif action=="cancel" and task["state"]=="queued":
            conn.execute("UPDATE crop_generation_tasks SET state='cancelled' WHERE id=?",(task_id,))
        elif action=="retry" and task["state"]=="failed" and task["attempts"]<3:
            if conn.execute("""SELECT 1 FROM crop_generation_tasks WHERE request_sha256=? AND id!=?
                AND state IN ('queued','running','completed')""",(task["request_sha256"],task_id)).fetchone():
                raise ValueError("Matching crop request exists")
            conn.execute("UPDATE crop_generation_tasks SET state='queued' WHERE id=?",(task_id,))
        else:
            raise ValueError("Invalid crop task transition")
        return _public(_get(conn,campaign_id,task_id))
