"""Opt-in approved-candidate render dispatch with durable progress."""
from pathlib import Path
import re
import time

from .campaigns import get_campaign
from .policy_revision import check as check_revision
from .clip_candidates import _row,_check_candidate
from .crop_plans import read_plan
from .media_tasks import _enqueue_render_locked
from .media_slots import media_slot,ResourceDeferred
from .render_profiles import VERTICAL_CROP_CAPTIONS,get_profile


def policy(conn,campaign_id):
    get_campaign(conn,campaign_id)
    return _read_policy(conn,campaign_id)


def _read_policy(conn,campaign_id):
    """Read stored policy after the caller has validated campaign scope."""
    row=conn.execute("SELECT enabled,folder,profile,allow_cpu_fallback FROM render_policies WHERE campaign_id=?",
                     (campaign_id,)).fetchone()
    enabled,folder,profile,fallback=row or (0,"",VERTICAL_CROP_CAPTIONS,0)
    return {"enabled":bool(enabled),"folder":folder,"profile":profile,"allow_cpu_fallback":bool(fallback)}


def configure(conn,campaign_id,*,enabled,folder=None,profile=VERTICAL_CROP_CAPTIONS,
              allow_cpu_fallback=False,use_existing_crop_plan=False,expected_revision=None):
    if conn.in_transaction or any(type(v) is not bool for v in
                                  (enabled,allow_cpu_fallback,use_existing_crop_plan)):
        raise ValueError("Invalid render workflow policy")
    layout=get_profile(profile)
    if (layout.dynamic!=use_existing_crop_plan or
            (allow_cpu_fallback and layout.encoder!="h264_nvenc")):
        raise ValueError("Dynamic rendering requires explicit existing-plan opt-in")
    if enabled:
        if folder is None:
            raise ValueError("Explicit output folder required")
        folder=Path(folder).expanduser()
        if not folder.is_absolute() or not folder.is_dir():
            raise ValueError("Expected existing absolute output directory")
        folder=str(folder.resolve(strict=True))
    with conn:
        conn.execute("BEGIN IMMEDIATE")
        old=policy(conn,campaign_id)
        check_revision(old,expected_revision)
        if not enabled:
            folder,profile,allow_cpu_fallback=old["folder"],old["profile"],old["allow_cpu_fallback"]
        conn.execute("""INSERT INTO render_policies VALUES (?,?,?,?,?,'')
            ON CONFLICT(campaign_id) DO UPDATE SET enabled=excluded.enabled,folder=excluded.folder,
            profile=excluded.profile,allow_cpu_fallback=excluded.allow_cpu_fallback,cursor=''""",
            (campaign_id,int(enabled),folder,profile,int(allow_cpu_fallback)))
    return policy(conn,campaign_id)


def _active(conn,campaign_id):
    c=get_campaign(conn,campaign_id)
    settings=_read_policy(conn,campaign_id)
    if c.paused or c.automation_mode=="manual" or not settings["enabled"]:
        raise ResourceDeferred(("render_workflow_disabled",))
    return settings


def list_runs(conn,campaign_id):
    get_campaign(conn,campaign_id)
    return [{"candidate_id":cid,"task_id":tid,"state":state,"result_id":result,"created_at":created}
            for cid,tid,state,result,created in conn.execute("""SELECT r.candidate_id,r.task_id,t.state,
            t.result_id,r.created_at FROM render_runs r JOIN media_tasks t ON t.id=r.task_id
            WHERE t.campaign_id=? ORDER BY r.created_at DESC,r.candidate_id LIMIT 200""",(campaign_id,))]


def tick(conn,campaign_id,sample,*,clock=time.time):
    """Enqueue at most one reviewed candidate; never perform a render here."""
    if conn.in_transaction:
        raise ValueError("Render workflow requires idle connection")
    configured=_active(conn,campaign_id)
    folder=Path(configured["folder"])
    if not folder.is_dir() or folder.resolve(strict=True)!=folder:
        raise ValueError("Configured output folder unavailable")
    blocked=0
    with media_slot(conn,"inspect",sample,clock=clock):
        with conn:
            conn.execute("BEGIN IMMEDIATE")
            if _active(conn,campaign_id)!=configured:
                raise ResourceDeferred(("render_policy_changed",))
            cursor=conn.execute("SELECT cursor FROM render_policies WHERE campaign_id=?",
                                (campaign_id,)).fetchone()[0]
            # A durable cursor lets blocked candidates rotate rather than
            # permanently occupy the bounded scan window.
            query="""SELECT c.id FROM clip_candidates c JOIN transcripts t ON t.id=c.transcript_id
                WHERE t.campaign_id=? AND c.state='approved' AND c.id>?
                AND NOT EXISTS(SELECT 1 FROM render_runs r WHERE r.candidate_id=c.id)
                ORDER BY c.id LIMIT 20"""
            pending=[r[0] for r in conn.execute(query,(campaign_id,cursor))]
            if not pending and cursor:
                pending=[r[0] for r in conn.execute(query,(campaign_id,""))]
                conn.execute("UPDATE render_policies SET cursor='' WHERE campaign_id=?",(campaign_id,))
            for candidate_id in pending:
                conn.execute("UPDATE render_policies SET cursor=? WHERE campaign_id=?",
                             (candidate_id,campaign_id))
                conn.execute("SAVEPOINT candidate_schedule")
                try:
                    if not re.fullmatch(r"[0-9a-f]{32}",candidate_id):
                        raise ValueError("Invalid candidate identifier")
                    row=_row(conn,campaign_id,candidate_id)
                    _check_candidate(conn,campaign_id,row,clock=clock)
                    if conn.execute("""SELECT 1 FROM rendered_clips WHERE candidate_id=?
                            AND state IN ('prepared','exported')""",(candidate_id,)).fetchone():
                        raise ValueError("Candidate already rendered or reserved")
                    if conn.execute("""SELECT 1 FROM media_tasks WHERE kind='render'
                            AND state IN ('queued','running','review_required','completed')
                            AND json_extract(request_json,'$.candidate.id')=?""",(candidate_id,)).fetchone():
                        raise ValueError("Existing render task")
                    destination=folder/(candidate_id+".mp4")
                    plan_id=None
                    if get_profile(configured["profile"]).dynamic:
                        # Do not quietly fall back to an older or fixed crop
                        # when the most recent persisted plan is invalid.
                        latest=conn.execute("""SELECT id FROM crop_plans WHERE candidate_id=?
                            ORDER BY created_at DESC,id DESC LIMIT 1""",(candidate_id,)).fetchone()
                        if latest is None:
                            raise ValueError("Current persisted crop plan required")
                        plan_id=latest[0]
                        _,plan=read_plan(conn,campaign_id,row,plan_id)
                        generation=conn.execute("""SELECT model_sha256,interval_ms FROM crop_generation_policies
                            WHERE campaign_id=? AND enabled=1""",(campaign_id,)).fetchone()
                        if generation and generation!=(plan["model_sha256"],plan["interval_ms"]):
                            raise ValueError("Crop plan does not match active generation policy")
                    task=_enqueue_render_locked(conn,campaign_id,row,destination,
                        profile=configured["profile"],crop_plan_id=plan_id,
                        allow_cpu_fallback=configured["allow_cpu_fallback"],
                        priority=50,clock=clock)
                    conn.execute("INSERT INTO render_runs VALUES (?,?,?)",(candidate_id,task["id"],int(clock())))
                except (ValueError,OSError):
                    conn.execute("ROLLBACK TO candidate_schedule")
                    conn.execute("RELEASE candidate_schedule")
                    blocked+=1
                    continue
                conn.execute("RELEASE candidate_schedule")
                return {"task":task,"candidate_id":candidate_id,"blocked":blocked}
    return {"task":None,"blocked":blocked}
