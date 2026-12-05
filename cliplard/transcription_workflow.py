"""Permission-bound opt-in local discovery-to-transcription scheduling."""
from pathlib import Path
import time

from .campaigns import get_campaign
from .policy_revision import check as check_revision
from .discovery import VIDEO_SUFFIXES
from .eligibility import local_processing_eligibility
from .media_slots import media_slot,ResourceDeferred
from .media_tasks import _enqueue_transcribe_locked,_permission_digest
from .processing_input import _permission,DEFAULT_MAX_BYTES


def policy(conn,campaign_id):
    get_campaign(conn,campaign_id)
    return _read_policy(conn,campaign_id)


def _read_policy(conn,campaign_id):
    """Read stored policy after the caller has validated campaign scope."""
    row=conn.execute("SELECT enabled,seconds,device FROM transcription_policies WHERE campaign_id=?",
                     (campaign_id,)).fetchone()
    enabled,seconds,device=row or (0,600,"cpu")
    return {"enabled":bool(enabled),"seconds":seconds,"device":device}


def configure(conn,campaign_id,*,enabled,seconds=600,device="cpu",expected_revision=None):
    if conn.in_transaction or type(enabled) is not bool or type(seconds) is not int or not (
            1<=seconds<=600) or device not in ("cpu","cuda"):
        raise ValueError("Invalid transcription workflow policy")
    with conn:
        conn.execute("BEGIN IMMEDIATE")
        old=policy(conn,campaign_id)
        check_revision(old,expected_revision)
        if not enabled:
            seconds,device=old["seconds"],old["device"]
        conn.execute("""INSERT INTO transcription_policies(campaign_id,enabled,seconds,device,cursor) VALUES (?,?,?,?,'')
            ON CONFLICT(campaign_id) DO UPDATE SET enabled=excluded.enabled,
            seconds=excluded.seconds,device=excluded.device,cursor=''""",
            (campaign_id,int(enabled),seconds,device))
    return policy(conn,campaign_id)


def _active(conn,campaign_id):
    campaign=get_campaign(conn,campaign_id)
    configured=_read_policy(conn,campaign_id)
    if campaign.paused or campaign.automation_mode=="manual" or not configured["enabled"]:
        raise ResourceDeferred(("transcription_workflow_disabled",))
    return configured


def list_runs(conn,campaign_id):
    get_campaign(conn,campaign_id)
    return [{"task_id":task,"state":state,"result_id":result,"created_at":created}
            for task,state,result,created in conn.execute("""SELECT r.task_id,t.state,t.result_id,r.created_at
                FROM transcription_runs r JOIN media_tasks t ON t.id=r.task_id
                WHERE r.campaign_id=? ORDER BY r.created_at DESC,r.task_id LIMIT 200""",(campaign_id,))]


def tick(conn,campaign_id,sample,*,clock=time.time):
    """Queue at most one eligible local source; never acquire media or grant rights."""
    if conn.in_transaction:
        raise ValueError("Transcription workflow requires idle connection")
    configured=_active(conn,campaign_id)
    blocked=0
    with media_slot(conn,"inspect",sample,clock=clock):
        with conn:
            conn.execute("BEGIN IMMEDIATE")
            if _active(conn,campaign_id)!=configured:
                raise ResourceDeferred(("transcription_policy_changed",))
            cursor=conn.execute("SELECT cursor FROM transcription_policies WHERE campaign_id=?",
                                (campaign_id,)).fetchone()[0]
            now=int(clock())
            query="""SELECT p.path FROM local_permissions p
                JOIN campaign_candidates c ON c.campaign_id=p.campaign_id AND c.path=p.path
                JOIN source_videos v ON v.path=p.path
                WHERE p.campaign_id=? AND p.path>? AND p.revoked=0 AND p.recorded_at<=?
                AND (p.expires_at IS NULL OR p.expires_at>?) AND v.rights_status!='revoked'
                ORDER BY p.path LIMIT 20"""
            pending=[r[0] for r in conn.execute(query,(campaign_id,cursor,now,now))]
            if not pending and cursor:
                pending=[r[0] for r in conn.execute(query,(campaign_id,"",now,now))]
                conn.execute("UPDATE transcription_policies SET cursor='' WHERE campaign_id=?",(campaign_id,))
            for path in pending:
                conn.execute("UPDATE transcription_policies SET cursor=? WHERE campaign_id=?",
                             (path,campaign_id))
                conn.execute("SAVEPOINT source_schedule")
                try:
                    permission=_permission(conn,campaign_id,path)
                    digest=_permission_digest(permission)
                    if conn.execute("""SELECT 1 FROM transcription_runs WHERE campaign_id=?
                            AND path=? AND permission_sha256=?""",(campaign_id,path,digest)).fetchone():
                        raise ValueError("Permission already scheduled")
                    if conn.execute("""SELECT 1 FROM media_tasks WHERE campaign_id=? AND kind='transcribe'
                            AND state IN ('queued','running','review_required','completed')
                            AND json_extract(request_json,'$.path')=?
                            AND json_extract(request_json,'$.permission_sha256')=?""",
                            (campaign_id,path,digest)).fetchone():
                        raise ValueError("Existing transcription task")
                    source=Path(path)
                    if (source.suffix.lower() not in VIDEO_SUFFIXES or
                            local_processing_eligibility(conn,campaign_id,source,now=now)!="eligible" or
                            source.stat().st_size>DEFAULT_MAX_BYTES):
                        raise ValueError("Source not eligible")
                    # A directly generated production transcript under current
                    # content/permission time is conservatively not duplicated.
                    if conn.execute("""SELECT 1 FROM transcripts WHERE campaign_id=? AND path=?
                            AND simulated=0 AND provider!='fixture' AND source_sha256=? AND created_at>=?""",
                            (campaign_id,path,permission[0],permission[1])).fetchone():
                        raise ValueError("Existing production transcript")
                    task=_enqueue_transcribe_locked(conn,campaign_id,source,seconds=configured["seconds"],
                        device=configured["device"],priority=50,clock=clock)
                    conn.execute("INSERT INTO transcription_runs VALUES (?,?,?,?,?)",
                        (campaign_id,path,digest,task["id"],now))
                except (ValueError,OSError):
                    conn.execute("ROLLBACK TO source_schedule")
                    conn.execute("RELEASE source_schedule")
                    blocked+=1
                    continue
                conn.execute("RELEASE source_schedule")
                return {"task":task,"blocked":blocked}
    return {"task":None,"blocked":blocked}
