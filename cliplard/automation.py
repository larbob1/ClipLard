"""Bounded local workflow orchestration and aggregate campaign progress."""
from pathlib import Path
import time

from . import transcription_workflow,workflow,render_workflow,crop_generation
from .campaigns import get_campaign
from .media_slots import ResourceDeferred
from .media_tasks import select_task,request,execute_task

STAGES=(("transcription",transcription_workflow),("highlights",workflow),("crop",crop_generation),("render",render_workflow))
TASK_STATES=("queued","running","completed","failed","review_required","cancelled")
CLIP_STATES=("prepared","exported","failed")


def media_task_counts(conn,campaign_id=None):
    """Aggregate both kinds once; callers own snapshot and scope validation."""
    sql="SELECT kind,state,COUNT(*) FROM media_tasks"
    args=()
    if campaign_id is not None:
        sql+=" WHERE campaign_id=?"
        args=(campaign_id,)
    values={(kind,state):n for kind,state,n in conn.execute(sql+" GROUP BY kind,state",args)}
    return {kind:{state:values.get((kind,state),0) for state in TASK_STATES}
            for kind in ("transcribe","render")}


def progress(conn,campaign_id,*,clock=time.time):
    """Read a consistent historical snapshot; no file access or rights grants."""
    if conn.in_transaction:
        raise ValueError("Progress requires idle connection")
    with conn:
        conn.execute("BEGIN")
        return _progress_locked(conn,campaign_id,clock=clock)


def _progress_locked(conn,campaign_id,*,clock=time.time):
    campaign=get_campaign(conn,campaign_id)
    now=int(clock())
    count=lambda sql,*args: conn.execute(sql,args).fetchone()[0]
    def grouped(sql,states):
        values=dict(conn.execute(sql,(campaign_id,)))
        return {state:values.get(state,0) for state in states}
    tasks=media_task_counts(conn,campaign_id)
    # Reporting needs only stored enabled flags, not full execution policies.
    # Campaign existence was already checked in this read transaction.
    enabled=conn.execute("""SELECT COALESCE(tp.enabled,0),COALESCE(wp.enabled,0),
        COALESCE(gp.enabled,0),COALESCE(rp.enabled,0) FROM campaigns c
        LEFT JOIN transcription_policies tp ON tp.campaign_id=c.id
        LEFT JOIN workflow_policies wp ON wp.campaign_id=c.id
        LEFT JOIN crop_generation_policies gp ON gp.campaign_id=c.id
        LEFT JOIN render_policies rp ON rp.campaign_id=c.id WHERE c.id=?""",
        (campaign_id,)).fetchone()
    return {
        "schema_version":1,"campaign_id":campaign_id,"paused":campaign.paused,
        "automation_mode":campaign.automation_mode,
        "stage_enabled":{name:bool(flag) for (name,_),flag in zip(STAGES,enabled)},
        "discovered_local":count("SELECT COUNT(*) FROM campaign_candidates WHERE campaign_id=?",campaign_id),
        "discovered_external":count("SELECT COUNT(*) FROM campaign_external_candidates WHERE campaign_id=?",campaign_id),
        "current_permission_records":count("""SELECT COUNT(*) FROM local_permissions p
            JOIN source_videos v ON v.path=p.path WHERE p.campaign_id=? AND p.revoked=0
            AND p.recorded_at<=? AND (p.expires_at IS NULL OR p.expires_at>?)
            AND v.rights_status!='revoked'""",campaign_id,now,now),
        "production_transcripts":count("""SELECT COUNT(*) FROM transcripts WHERE campaign_id=?
            AND simulated=0 AND provider!='fixture'""",campaign_id),
        "highlight_runs":count("""SELECT COUNT(*) FROM highlight_runs h JOIN transcripts t
            ON t.id=h.transcript_id WHERE t.campaign_id=?""",campaign_id),
        "candidates":grouped("""SELECT c.state,COUNT(*) FROM clip_candidates c JOIN transcripts t
            ON t.id=c.transcript_id WHERE t.campaign_id=? GROUP BY c.state""",
            ("pending","approved","rejected")),
        "media_tasks":tasks,
        "crop_tasks":grouped("SELECT state,COUNT(*) FROM crop_generation_tasks WHERE campaign_id=? GROUP BY state",TASK_STATES),
        "clips":grouped("""SELECT r.state,COUNT(*) FROM rendered_clips r JOIN clip_candidates c
            ON c.id=r.candidate_id JOIN transcripts t ON t.id=c.transcript_id
            WHERE t.campaign_id=? GROUP BY r.state""",CLIP_STATES),
        "publishing_enabled":False,
    }


def tick(conn,campaign_id,sample_for,*,work=None,device="cpu",ffmpeg=None,ffprobe=None,
         provider=None,cascade=None,clock=time.time):
    """Advance each enabled stage once and optionally execute one automatic task.

    sample_for(destination) must provide a fresh local resource sample. Each
    stage independently rechecks policy and owns its existing reservation.
    No permission grants, candidate approval, discovery fetch or publication.
    """
    if conn.in_transaction or not callable(sample_for) or work not in (None,"transcribe","render","crop") or device not in ("cpu","cuda"):
        raise ValueError("Invalid automation invocation")
    if work is not None and (ffmpeg is None or (work in ("render","crop") and ffprobe is None) or
            (work=="crop" and (cascade is None or device!="cpu")) or
            (work=="transcribe" and (provider is None or getattr(provider,"simulated",True) is not False
             or getattr(getattr(provider,"config",None),"device",None)!=device))):
        raise ValueError("Explicit compatible local worker configuration required")
    get_campaign(conn,campaign_id)
    stages={}
    for name,module in STAGES:
        campaign=get_campaign(conn,campaign_id)
        if campaign.paused or campaign.automation_mode=="manual":
            stages[name]={"state":"inactive","reason":"campaign_inactive"}
            continue
        configured=module._read_policy(conn,campaign_id)
        if not configured["enabled"]:
            stages[name]={"state":"inactive","reason":"policy_disabled"}
            continue
        destination=Path(configured["folder"])/"preview.mp4" if name=="render" else None
        try:
            result=module.tick(conn,campaign_id,sample_for(destination),clock=clock)
            outcome=result.get("run") if name=="highlights" else result.get("task")
            stages[name]={"state":"advanced" if outcome is not None else "no_progress",
                          "blocked":result.get("blocked",0),"result":outcome}
        except ResourceDeferred as exc:
            stages[name]={"state":"deferred","reasons":list(exc.reasons)}
        except (OSError,ValueError):
            conn.rollback()
            stages[name]={"state":"failed","reason":"stage_validation_failed"}
    worker={"state":"not_requested"}
    if work is not None:
        campaign=get_campaign(conn,campaign_id)
        if campaign.paused or campaign.automation_mode=="manual":
            worker={"state":"inactive","reason":"campaign_inactive"}
        elif work=="crop":
            try:
                task_id=crop_generation.next_automatic_task(conn,campaign_id)
                if task_id is None:
                    worker={"state":"no_task"}
                else:
                    result=crop_generation.work(conn,campaign_id,task_id,sample_for(None),ffmpeg,ffprobe,cascade,clock=clock)
                    worker={"state":result["state"],"task_id":task_id,"result_id":result["plan_id"]}
            except ResourceDeferred as exc:
                worker={"state":"deferred","reasons":list(exc.reasons)}
            except (OSError,ValueError):
                conn.rollback()
                worker={"state":"failed","reason":"worker_validation_failed"}
        else:
            try:
                # Rendering has additional cross-platform folder and crop
                # policy checks. Allow one extra window for explicitly
                # requested automatic rendering, never additional workers.
                selection=select_task(conn,kind=work,device=device,campaign_id=campaign_id,
                                      automatic_only=True,scan_windows=2 if work=="render" else 1)
                task_id=selection["task_id"]
                task=request(conn,task_id) if task_id is not None else None
            except (OSError,ValueError):
                conn.rollback()
                worker={"state":"failed","reason":"worker_selection_failed"}
            else:
                if task_id is None:
                    worker={"state":"no_task"}
                    if selection["limit_reached"]:
                        worker["reason"]="candidate_window_limit_reached"
                else:
                    try:
                        result=execute_task(conn,task_id,sample_for(task.get("destination")),ffmpeg,
                            ffprobe=ffprobe,provider=provider,clock=clock)
                        worker={"state":result["state"],"task_id":task_id,"result_id":result["result_id"]}
                    except ResourceDeferred as exc:
                        worker={"state":"deferred","reasons":list(exc.reasons),"task_id":task_id}
                    except (OSError,ValueError):
                        conn.rollback()
                        worker={"state":"failed","reason":"worker_validation_failed","task_id":task_id}
    return {"stages":stages,"worker":worker,"progress":progress(conn,campaign_id,clock=clock)}
