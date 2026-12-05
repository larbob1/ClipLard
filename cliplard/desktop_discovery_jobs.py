"""Read-only discovery job history and revision-checked queued cancellation."""
import hashlib
import json
from pathlib import Path
import re
import time

from .jobs import get_job,cancel

PAGE_SIZE=25
STATES=("queued","running","completed","failed","cancelled")
FIELDS=("id","source_id","state","priority","created_at","available_at","attempts","max_attempts","lease_until")


def _id(value):
    if not isinstance(value,str) or not re.fullmatch(r"[0-9a-f]{32}",value):
        raise ValueError("Invalid identifier")
    return value


def _revision(job):
    # Deliberately exclude private lease tokens, including from derived hashes.
    payload={k:job[k] for k in FIELDS}
    return hashlib.sha256(json.dumps(payload,sort_keys=True,separators=(",",":")).encode()).hexdigest()


def list_discovery_jobs(conn,*,page=0,state="all",search="",clock=time.time):
    if (conn.in_transaction or type(page) is not int or not 0<=page<=40000 or
            state not in ("all",*STATES) or not isinstance(search,str) or len(search)>100 or
            any(ord(c)<32 or ord(c)==127 or 0xD800<=ord(c)<=0xDFFF for c in search)):
        raise ValueError("Invalid discovery queue filters")
    now=int(clock())
    where=""" FROM jobs j JOIN campaign_sources s ON s.id=j.source_id
        JOIN campaigns c ON c.id=s.campaign_id
        WHERE (?='all' OR j.state=?)
        AND (?='' OR instr(lower(c.name),lower(?))>0 OR c.id=?)"""
    args=(state,state,search,search,search)
    with conn:
        conn.execute("BEGIN")
        total=conn.execute("SELECT COUNT(*)"+where,args).fetchone()[0]
        page=min(page,max(0,(total-1)//PAGE_SIZE))
        fields=FIELDS+("campaign_id","campaign_name","folder","source_enabled","campaign_paused","automation_mode")
        rows=conn.execute("""SELECT j.id,j.source_id,j.state,j.priority,j.created_at,j.available_at,
            j.attempts,j.max_attempts,j.lease_until,c.id,c.name,s.folder,s.enabled,c.paused,c.automation_mode"""+
            where+" ORDER BY j.created_at DESC,j.id LIMIT ? OFFSET ?",(*args,PAGE_SIZE,page*PAGE_SIZE))
        items=[]
        for raw in rows:
            row=dict(zip(fields,raw))
            folder=Path(row.pop("folder"))
            row["folder_name"]=(folder.name or folder.anchor)[:255]
            row["revision"]=_revision(row)
            row["source_enabled"]=bool(row["source_enabled"])
            row["campaign_paused"]=bool(row["campaign_paused"])
            if row["state"]=="running":
                row["readiness"]="lease_expired" if row["lease_until"]<=now else "lease_active"
            elif row["state"]=="queued":
                if row["campaign_paused"] or not row["source_enabled"] or row["automation_mode"]=="manual":
                    row["readiness"]="policy_blocked"
                elif row["attempts"]>=row["max_attempts"]:
                    row["readiness"]="attempt_limit"
                else:
                    row["readiness"]="waiting" if row["available_at"]>now else "eligible_to_claim"
            else:
                row["readiness"]="terminal"
            items.append(row)
    return {"schema_version":1,"page":page,"page_size":PAGE_SIZE,"total":total,
            "observed_at":now,"items":items,"publishing_enabled":False}


def cancel_discovery_job(conn,campaign_id,job_id,revision,*,confirmed=False):
    if (conn.in_transaction or confirmed is not True or not isinstance(revision,str) or
            not re.fullmatch(r"[0-9a-f]{64}",revision)):
        raise ValueError("Explicit cancellation confirmation required")
    _id(campaign_id)
    _id(job_id)
    with conn:
        conn.execute("BEGIN IMMEDIATE")
        job=get_job(conn,job_id)
        scope=conn.execute("SELECT campaign_id FROM campaign_sources WHERE id=?",(job["source_id"],)).fetchone()
        if scope!=(campaign_id,) or job["state"]!="queued" or _revision(job)!=revision:
            raise ValueError("Job changed or not queued; refresh")
        cancel(conn,job_id)
    return {"id":job_id,"state":"cancelled","publishing_enabled":False}
