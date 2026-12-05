"""Explicit synchronous probe jobs, persistent historical results and sanitized diagnostics."""
import hashlib
import json
import math
import time
from pathlib import Path
from uuid import uuid4

from .campaigns import get_campaign
from .desktop_permissions import _resolve,_snapshot
from .eligibility import local_processing_eligibility
from .media_slots import media_slot
from .media_tools import inspect_media,MediaInfo,_tool
from .processing_input import DEFAULT_MAX_BYTES

FIELDS=("id","started_at","finished_at","state","error_code","duration_seconds",
        "width","height","frame_rate","has_audio")


def _permission_digest(record):
    return hashlib.sha256(json.dumps(record,sort_keys=True,separators=(",",":"),allow_nan=False).encode()).hexdigest()


def _result(conn,identifier):
    row=conn.execute("SELECT "+",".join(FIELDS)+" FROM inspection_runs WHERE id=?",(identifier,)).fetchone()
    result=dict(zip(FIELDS,row))
    if result["has_audio"] is not None:
        result["has_audio"]=bool(result["has_audio"])
    return result


def _valid(info):
    return (isinstance(info,MediaInfo) and type(info.duration_seconds) in (int,float)
            and math.isfinite(info.duration_seconds) and info.duration_seconds>0
            and all(type(n) is int and 1<=n<=16384 for n in (info.width,info.height))
            and (info.frame_rate is None or type(info.frame_rate) in (int,float)
                 and math.isfinite(info.frame_rate) and 0<info.frame_rate<=1000)
            and type(info.has_audio) is bool)


def inspect_registered(conn,campaign_id,source_id,ffprobe,sample,*,confirmed=False,clock=time.time):
    if conn.in_transaction or confirmed is not True:
        raise ValueError("Explicit inspection confirmation required")
    _tool(ffprobe)
    path=_resolve(conn,campaign_id,source_id)
    before=_snapshot(conn,campaign_id,path)
    if before[0][0]>DEFAULT_MAX_BYTES:
        raise ValueError("Source exceeds inspection limit")
    identifier=uuid4().hex
    with media_slot(conn,"inspect",sample,clock=clock):
        with conn:
            conn.execute("BEGIN IMMEDIATE")
            now=int(clock())
            if (get_campaign(conn,campaign_id).paused or _snapshot(conn,campaign_id,path)!=before or
                    local_processing_eligibility(conn,campaign_id,path,now=now)!="eligible"):
                raise ValueError("Source not eligible")
            permission=before[1]
            conn.execute("""INSERT INTO inspection_runs
                (id,campaign_id,path,source_sha256,permission_sha256,started_at,state)
                VALUES (?,?,?,?,?,?,'running')""",
                (identifier,campaign_id,path,permission[0],_permission_digest(permission),now))
        info=None
        error=None
        try:
            info=inspect_media(conn,campaign_id,Path(path),ffprobe,clock=clock)
            if not _valid(info):
                error="invalid_result"
        except (OSError,ValueError,RuntimeError):
            error="inspection_failed"
        with conn:
            conn.execute("BEGIN IMMEDIATE")
            end=max(now,int(clock()))
            if (get_campaign(conn,campaign_id).paused or _snapshot(conn,campaign_id,path)!=before or
                    local_processing_eligibility(conn,campaign_id,path,now=end)!="eligible"):
                error="source_changed"
            if error:
                conn.execute("""UPDATE inspection_runs SET state='failed',error_code=?,finished_at=?
                    WHERE id=? AND state='running'""",(error,end,identifier))
            else:
                conn.execute("""UPDATE inspection_runs SET state='completed',finished_at=?,duration_seconds=?,
                    width=?,height=?,frame_rate=?,has_audio=? WHERE id=? AND state='running'""",
                    (end,info.duration_seconds,info.width,info.height,info.frame_rate,int(info.has_audio),identifier))
    return {"source_id":source_id,"run":_result(conn,identifier),"publishing_enabled":False}


def inspection_history(conn,campaign_id,source_id,*,page=0):
    if conn.in_transaction or type(page) is not int or not 0<=page<=40000:
        raise ValueError("Invalid inspection history request")
    with conn:
        conn.execute("BEGIN")
        path=_resolve(conn,campaign_id,source_id)
        counts=dict.fromkeys(("running","completed","failed"),0)
        for state,count in conn.execute("""SELECT state,COUNT(*) FROM inspection_runs
                WHERE campaign_id=? AND path=? GROUP BY state""",(campaign_id,path)):
            if state not in counts:
                raise ValueError("Invalid recorded inspection state")
            counts[state]=count
        total=sum(counts.values())
        page=min(page,max(0,(total-1)//25))
        ids=conn.execute("""SELECT id FROM inspection_runs WHERE campaign_id=? AND path=?
            ORDER BY started_at DESC,id LIMIT 25 OFFSET ?""",(campaign_id,path,page*25)).fetchall()
        items=[_result(conn,i[0]) for i in ids]
    return {"source_id":source_id,"page":page,"page_size":25,"total":total,"items":items,
            "state_counts":counts,"historical_only":True,"publishing_enabled":False}
