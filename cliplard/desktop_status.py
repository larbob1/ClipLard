"""Bounded aggregate desktop snapshot; separate from the legacy status CLI."""
import time
import re
from .campaigns import get_campaign,set_paused,MODES
from .status import dashboard_status
from .automation import TASK_STATES

CAMPAIGN_LIMIT=25
CANDIDATE_STATES=("pending","approved","rejected")
CLIP_STATES=("prepared","exported","failed")


def _counts(conn,sql,states,args=()):
    values=dict(conn.execute(sql,args))
    return {state:values.get(state,0) for state in states}


def _tasks(conn,campaign_id=None):
    return {kind:_counts(conn,"""SELECT state,COUNT(*) FROM media_tasks WHERE kind=?
            AND (? IS NULL OR campaign_id=?) GROUP BY state""",TASK_STATES,(kind,campaign_id,campaign_id))
            for kind in ("transcribe","render")}


def _candidates(conn,campaign_id=None):
    return _counts(conn,"""SELECT c.state,COUNT(*) FROM clip_candidates c
        JOIN transcripts t ON t.id=c.transcript_id WHERE (? IS NULL OR t.campaign_id=?)
        GROUP BY c.state""",CANDIDATE_STATES,(campaign_id,campaign_id))


def desktop_status(conn,*,page=0,clock=time.time):
    if type(page) is not int or not 0<=page<=40000:
        raise ValueError("Invalid campaign page")
    if conn.in_transaction:
        raise ValueError("Desktop snapshot requires idle connection")
    with conn:
        conn.execute("BEGIN")
        legacy=dashboard_status(conn)
        now=int(clock())
        count=lambda sql,*args:conn.execute(sql,args).fetchone()[0]
        total=count("SELECT COUNT(*) FROM campaigns")
        page=min(page,max(0,(total-1)//CAMPAIGN_LIMIT))
        campaigns=[]
        rows=conn.execute("""SELECT c.id,c.name,c.automation_mode,c.paused,
            COALESCE(tp.enabled,0),COALESCE(wp.enabled,0),COALESCE(rp.enabled,0)
            FROM campaigns c
            LEFT JOIN transcription_policies tp ON tp.campaign_id=c.id
            LEFT JOIN workflow_policies wp ON wp.campaign_id=c.id
            LEFT JOIN render_policies rp ON rp.campaign_id=c.id
            ORDER BY c.name,c.id LIMIT ? OFFSET ?""",(CAMPAIGN_LIMIT,page*CAMPAIGN_LIMIT)).fetchall()
        if rows:
            ids=tuple(row[0] for row in rows)
            # Only bound placeholders are interpolated; scope is the visible page.
            marks=",".join("?" for _ in ids)
            discovered=dict(conn.execute(f"""SELECT campaign_id,COUNT(*) FROM campaign_candidates
                WHERE campaign_id IN ({marks}) GROUP BY campaign_id""",ids))
            transcripts=dict(conn.execute(f"""SELECT campaign_id,COUNT(*) FROM transcripts
                WHERE campaign_id IN ({marks}) AND simulated=0 AND provider!='fixture'
                GROUP BY campaign_id""",ids))
            candidates={(cid,state):n for cid,state,n in conn.execute(f"""SELECT t.campaign_id,c.state,COUNT(*)
                FROM clip_candidates c JOIN transcripts t ON t.id=c.transcript_id
                WHERE t.campaign_id IN ({marks}) GROUP BY t.campaign_id,c.state""",ids)}
            tasks={(cid,kind,state):n for cid,kind,state,n in conn.execute(f"""SELECT campaign_id,kind,state,COUNT(*)
                FROM media_tasks WHERE campaign_id IN ({marks}) GROUP BY campaign_id,kind,state""",ids)}
            exports=dict(conn.execute(f"""SELECT t.campaign_id,COUNT(*) FROM rendered_clips r
                JOIN clip_candidates c ON c.id=r.candidate_id JOIN transcripts t ON t.id=c.transcript_id
                WHERE t.campaign_id IN ({marks}) AND r.state='exported' GROUP BY t.campaign_id""",ids))
            for cid,name,mode,paused,transcribe,highlights,render in rows:
                campaigns.append({"id":cid,"name":name,"automation_mode":mode,"paused":bool(paused),
                    "stage_enabled":{"transcription":bool(transcribe),"highlights":bool(highlights),"render":bool(render)},
                    "discovered_local":discovered.get(cid,0),
                    "production_transcripts":transcripts.get(cid,0),
                    "candidates":{state:candidates.get((cid,state),0) for state in CANDIDATE_STATES},
                    "media_tasks":{kind:{state:tasks.get((cid,kind,state),0) for state in TASK_STATES}
                                   for kind in ("transcribe","render")},
                    "exported_clips":exports.get(cid,0)})
        return {"schema_version":2,"page":page,"page_size":CAMPAIGN_LIMIT,"version":legacy["version"],"source_videos":legacy["source_videos"],
            "discovery_jobs":{state:legacy[f"{state}_jobs"] for state in
                              ("queued","running","completed","failed","cancelled")},
            "permission_records":count("""SELECT COUNT(*) FROM local_permissions p JOIN source_videos v
                ON v.path=p.path WHERE p.revoked=0 AND p.recorded_at<=?
                AND (p.expires_at IS NULL OR p.expires_at>?) AND v.rights_status!='revoked'""",now,now),
            "production_transcripts":count("SELECT COUNT(*) FROM transcripts WHERE simulated=0 AND provider!='fixture'"),
            "candidates":_candidates(conn),"media_tasks":_tasks(conn),
            "clips":_counts(conn,"SELECT state,COUNT(*) FROM rendered_clips GROUP BY state",CLIP_STATES),
            "campaign_count":total,
            "campaigns":campaigns,"publishing_enabled":False}


def change_campaign_state(conn,campaign_id,*,paused,expected_mode):
    """Explicit local pause/resume, never starts a worker or changes policies."""
    if conn.in_transaction or not isinstance(campaign_id,str) or not re.fullmatch(
            r"[0-9a-f]{32}",campaign_id) or type(paused) is not bool or expected_mode not in MODES:
        raise ValueError("Invalid campaign state request")
    with conn:
        conn.execute("BEGIN IMMEDIATE")
        campaign=get_campaign(conn,campaign_id)
        if not paused and campaign.automation_mode!=expected_mode:
            raise ValueError("Campaign mode changed; refresh before resuming")
        updated=set_paused(conn,campaign_id,paused)
    return {"id":updated.id,"paused":updated.paused,"publishing_enabled":False}
