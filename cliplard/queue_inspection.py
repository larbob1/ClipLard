"""Read-only bounded queue diagnostics, not worker admission or recovery."""
from contextlib import closing
from pathlib import Path
import re
import sqlite3
import stat

from .backup import DB_NAME
from .database_health import MAX_BYTES
from .migrations import SCHEMA_VERSION
from .campaigns import get_campaign
from .media_tasks import _decode_request,_automatic_dynamic_policy_matches
from .render_profiles import get_profile

PAGE_SIZE=25


def preview(conn,campaign_id,*,page=0,kind="all",device=None):
    if (conn.in_transaction or not isinstance(campaign_id,str)
            or not re.fullmatch(r"[0-9a-f]{32}",campaign_id)
            or type(page) is not int or not 0<=page<=40000
            or kind not in ("all","transcribe","render")
            or device not in (None,"cpu","cuda")):
        raise ValueError("Invalid queue inspection request")
    with conn:
        conn.execute("BEGIN")
        campaign=get_campaign(conn,campaign_id)
        where=" FROM media_tasks t WHERE t.campaign_id=? AND t.state='queued' AND (?='all' OR t.kind=?)"
        args=(campaign_id,kind,kind)
        total=conn.execute("SELECT COUNT(*)"+where,args).fetchone()[0]
        page=min(page,max(0,(total-1)//PAGE_SIZE))
        rows=conn.execute("""SELECT t.id,t.kind,t.priority,t.attempts,
            CASE WHEN typeof(t.request_json)='text' AND length(t.request_json)<=32768
                 THEN t.request_json END,t.request_sha256,
            EXISTS(SELECT 1 FROM transcription_runs tr WHERE tr.task_id=t.id),
            EXISTS(SELECT 1 FROM render_runs rr WHERE rr.task_id=t.id)"""+where+
            " ORDER BY t.priority DESC,t.created_at,t.id LIMIT ? OFFSET ?",
            (*args,PAGE_SIZE,page*PAGE_SIZE)).fetchall()
        policies={}
        for k,table in (("transcribe","transcription_policies"),("render","render_policies")):
            row=conn.execute(f"SELECT enabled FROM {table} WHERE campaign_id=?",(campaign_id,)).fetchone()
            policies[k]=bool(row and row[0])
        items=[]
        for identifier,task_kind,priority,attempts,raw,digest,auto_t,auto_r in rows:
            reasons=[]
            required_device=None
            if campaign.paused:
                reasons.append("campaign_paused")
            if attempts>=3:
                reasons.append("attempt_limit")
            if auto_t or auto_r:
                if campaign.automation_mode=="manual":
                    reasons.append("automatic_campaign_manual")
                if (auto_t and not policies["transcribe"]) or (auto_r and not policies["render"]):
                    reasons.append("automatic_policy_disabled")
            try:
                data=_decode_request({"campaign_id":campaign_id,"kind":task_kind,
                                      "request_json":raw,"request_sha256":digest})
                if task_kind=="transcribe":
                    required_device=data.get("device")
                    if required_device not in ("cpu","cuda"):
                        raise ValueError("Invalid device")
                else:
                    required_device="cuda" if get_profile(data.get("profile")).encoder=="h264_nvenc" else "cpu"
                    if auto_r and policies["render"] and not _automatic_dynamic_policy_matches(conn,identifier,data):
                        reasons.append("render_policy_changed")
            except (ValueError,OSError,KeyError,TypeError,OverflowError):
                required_device=None
                reasons.append("request_or_policy_invalid")
            if device is not None and required_device is not None and required_device!=device:
                reasons.append("device_mismatch")
            items.append({"id":identifier,"kind":task_kind,"priority":priority,"attempts":attempts,
                          "automatic":bool(auto_t or auto_r),"required_device":required_device,
                          "reasons":reasons,"status":"blocked" if reasons else "eligible_to_check"})
        return {"schema_version":1,"campaign_id":campaign_id,"page":page,"page_size":PAGE_SIZE,
                "total":total,"kind":kind,"device":device,"items":items,"read_only":True,
                "permission_verified":False,"resource_admission_verified":False,
                "launch_authorized":False,"publishing_enabled":False}


def report(data_dir,campaign_id,**options):
    path=Path(data_dir).expanduser()/DB_NAME
    info=path.lstat()
    if not stat.S_ISREG(info.st_mode) or not 0<info.st_size<=MAX_BYTES:
        raise ValueError("Unsupported database file")
    with closing(sqlite3.connect(path.resolve(strict=True).as_uri()+"?mode=ro",uri=True,timeout=1)) as conn:
        conn.execute("PRAGMA trusted_schema=OFF")
        conn.execute("PRAGMA query_only=ON")
        if conn.execute("PRAGMA user_version").fetchone()[0]!=SCHEMA_VERSION:
            raise ValueError("Incompatible database schema")
        return preview(conn,campaign_id,**options)
