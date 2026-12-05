"""Durable explicit local crop generation, with atomic plan completion."""
import time
from uuid import uuid4

from .campaigns import get_campaign
from .clip_candidates import _row, _check_candidate, load_approved_candidate
from .crop_plans import FIELDS, _hex, _payload, _digest, validate_plan, read_plan
from .media_slots import running_count, ResourceDeferred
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
    data=json.loads(raw)
    if data["candidate"]["id"]!=row["candidate_id"]:
        raise ValueError("Crop request scope changed")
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


def enqueue(conn,campaign_id,candidate_id,*,model_sha256,interval_ms=2000,clock=time.time):
    if (conn.in_transaction or not _hex(model_sha256) or type(interval_ms) is not int
            or not 2000<=interval_ms<=10000):
        raise ValueError("Invalid crop generation request")
    candidate=load_approved_candidate(conn,campaign_id,candidate_id,clock=clock)
    with conn:
        conn.execute("BEGIN IMMEDIATE")
        path=conn.execute("SELECT path FROM transcripts WHERE id=? AND campaign_id=?",
                          (candidate["transcript_id"],campaign_id)).fetchone()[0]
        data={"candidate":candidate,"permission_sha256":_permission_digest(
              _permission(conn,campaign_id,path)),"model_sha256":model_sha256,"interval_ms":interval_ms}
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
        identifier=uuid4().hex
        conn.execute("""INSERT INTO crop_generation_tasks
            (id,campaign_id,candidate_id,request_json,request_sha256,state,created_at)
            VALUES (?,?,?,?,?,'queued',?)""",(identifier,campaign_id,candidate_id,raw,digest,int(clock())))
        return _public(_get(conn,campaign_id,identifier))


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
