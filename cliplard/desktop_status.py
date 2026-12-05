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
        rows=conn.execute("""SELECT id,name,automation_mode,paused FROM campaigns
            ORDER BY name,id LIMIT ? OFFSET ?""",(CAMPAIGN_LIMIT,page*CAMPAIGN_LIMIT)).fetchall()
        for cid,name,mode,paused in rows:
            stages={}
            for label,table in (("transcription","transcription_policies"),
                                ("highlights","workflow_policies"),("render","render_policies")):
                row=conn.execute(f"SELECT enabled FROM {table} WHERE campaign_id=?",(cid,)).fetchone()
                stages[label]=bool(row and row[0])
            campaigns.append({"id":cid,"name":name,"automation_mode":mode,"paused":bool(paused),
                "stage_enabled":stages,
                "discovered_local":count("SELECT COUNT(*) FROM campaign_candidates WHERE campaign_id=?",cid),
                "production_transcripts":count("""SELECT COUNT(*) FROM transcripts
                    WHERE campaign_id=? AND simulated=0 AND provider!='fixture'""",cid),
                "candidates":_candidates(conn,cid),"media_tasks":_tasks(conn,cid),
                "exported_clips":count("""SELECT COUNT(*) FROM rendered_clips r
                    JOIN clip_candidates c ON c.id=r.candidate_id JOIN transcripts t ON t.id=c.transcript_id
                    WHERE t.campaign_id=? AND r.state='exported'""",cid)})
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
