"""Opt-in, idempotent local transcription-to-highlight stage dispatch."""
import json
import time

from .campaigns import get_campaign
from .policy_revision import check as check_revision
from .clip_candidates import generate_candidates,_digest
from .media_tasks import _get,_decode_request,_permission_digest
from .media_slots import media_slot,ResourceDeferred
from .processing_input import _permission
from .transcript_reader import _load_checked


def policy(conn,campaign_id):
    get_campaign(conn,campaign_id)
    return _read_policy(conn,campaign_id)


def _read_policy(conn,campaign_id):
    """Read stored policy after the caller has validated campaign scope."""
    row=conn.execute("""SELECT enabled,min_ms,target_ms,max_ms,candidate_limit
        FROM workflow_policies WHERE campaign_id=?""",(campaign_id,)).fetchone()
    enabled,minimum,target,maximum,limit=row or (0,15000,30000,60000,5)
    return {"enabled":bool(enabled),"min_ms":minimum,"target_ms":target,"max_ms":maximum,"limit":limit}


def set_policy(conn,campaign_id,*,enabled,min_ms=15000,target_ms=30000,max_ms=60000,limit=5,expected_revision=None):
    if conn.in_transaction or type(enabled) is not bool or any(
            type(v) is not int for v in (min_ms,target_ms,max_ms,limit)) or not (
            1000<=min_ms<=target_ms<=max_ms<=120000 and 1<=limit<=50):
        raise ValueError("Invalid workflow policy")
    with conn:
        conn.execute("BEGIN IMMEDIATE")
        check_revision(policy(conn,campaign_id),expected_revision)
        conn.execute("""INSERT INTO workflow_policies VALUES (?,?,?,?,?,?)
            ON CONFLICT(campaign_id) DO UPDATE SET enabled=excluded.enabled,min_ms=excluded.min_ms,
            target_ms=excluded.target_ms,max_ms=excluded.max_ms,candidate_limit=excluded.candidate_limit""",
            (campaign_id,int(enabled),min_ms,target_ms,max_ms,limit))
    return policy(conn,campaign_id)


def _active(conn,campaign_id):
    campaign=get_campaign(conn,campaign_id)
    current=_read_policy(conn,campaign_id)
    if campaign.paused or campaign.automation_mode=="manual" or not current["enabled"]:
        raise ResourceDeferred(("highlight_workflow_disabled",))
    return current


def _source(conn,campaign_id,task_id,*,clock):
    task=_get(conn,task_id)
    data=_decode_request(task)
    if task["campaign_id"]!=campaign_id or task["kind"]!="transcribe" or (
            task["state"]!="completed" or not task["result_id"]):
        raise ValueError("Completed transcription required")
    row=conn.execute("""SELECT path,created_at FROM transcripts WHERE id=? AND campaign_id=?""",
                     (task["result_id"],campaign_id)).fetchone()
    if row is None or row[0]!=data["path"] or row[1]<task["created_at"] or (
            _permission_digest(_permission(conn,campaign_id,row[0]))!=data["permission_sha256"]):
        raise ValueError("Task transcript provenance changed")
    return task


def list_runs(conn,campaign_id):
    get_campaign(conn,campaign_id)
    return [{"transcript_id":tid,"task_id":task,"transcript_sha256":digest,
             "candidate_ids":json.loads(ids),"created_at":created}
            for tid,task,digest,ids,created in conn.execute("""SELECT h.transcript_id,h.task_id,
            h.transcript_sha256,h.candidate_ids_json,h.created_at FROM highlight_runs h
            JOIN transcripts t ON t.id=h.transcript_id WHERE t.campaign_id=?
            ORDER BY h.created_at DESC,h.transcript_id LIMIT 200""",(campaign_id,))]


class _AlreadyDone(Exception):
    pass


def tick(conn,campaign_id,sample,*,clock=time.time):
    """Process at most one completed transcription; no implicit rendering.

    Consider at most 20 pending tasks. Ineligible inputs are reported as a
    count and left pending; successful empty results are journaled too.
    Candidate creation and journal insertion commit in the same transaction.
    """
    if conn.in_transaction:
        raise ValueError("Workflow requires idle connection")
    configured=_active(conn,campaign_id)
    pending=[row[0] for row in conn.execute("""SELECT t.id FROM media_tasks t LEFT JOIN highlight_deferrals d ON d.task_id=t.id
        WHERE t.campaign_id=? AND t.kind='transcribe' AND t.state='completed'
        AND t.result_id IS NOT NULL AND NOT EXISTS (
            SELECT 1 FROM highlight_runs h WHERE h.transcript_id=t.result_id OR h.task_id=t.id)
        ORDER BY COALESCE(d.visits,0),t.priority DESC,t.created_at,t.id LIMIT 20""",(campaign_id,))]
    blocked=0
    if not pending:
        return {"run":None,"blocked":0,"examined":0}
    with media_slot(conn,"inspect",sample,clock=clock):
        for index,task_id in enumerate(pending,1):
            try:
                with conn:
                    task=_source(conn,campaign_id,task_id,clock=clock)
                    transcript_id=task["result_id"]
                    settings={k:v for k,v in configured.items() if k!="enabled"}
                    # generate_candidates acquires the writer lock and rechecks
                    # transcript bytes; do not commit until stage record exists.
                    candidates=generate_candidates(conn,campaign_id,transcript_id,clock=clock,**settings)
                    if _active(conn,campaign_id)!=configured or _source(
                            conn,campaign_id,task_id,clock=clock)!=task:
                        raise ResourceDeferred(("workflow_policy_changed",))
                    if conn.execute("""SELECT 1 FROM highlight_runs
                            WHERE transcript_id=? OR task_id=?""",(transcript_id,task_id)).fetchone():
                        raise _AlreadyDone
                    stored=_load_checked(conn,campaign_id,transcript_id,clock=clock)
                    ids=[candidate["id"] for candidate in candidates]
                    conn.execute("INSERT INTO highlight_runs VALUES (?,?,?,?,?,?)",
                        (transcript_id,task_id,_digest(stored),json.dumps(settings,sort_keys=True),
                         json.dumps(ids),int(clock())))
                return {"run":{"task_id":task_id,"transcript_id":transcript_id,
                               "candidate_ids":ids,"candidate_count":len(ids)},
                        "blocked":blocked,"examined":index}
            except ResourceDeferred:
                raise
            except _AlreadyDone:
                continue
            except (ValueError,OSError):
                # Candidate changes rolled back; record a separate scheduling visit.
                with conn:
                    conn.execute("BEGIN IMMEDIATE")
                    conn.execute("""INSERT INTO highlight_deferrals VALUES (?,1)
                        ON CONFLICT(task_id) DO UPDATE SET visits=MIN(visits+1,2147483647)""",(task_id,))
                blocked+=1
    return {"run":None,"blocked":blocked,"examined":len(pending)}
