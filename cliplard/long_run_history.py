"""Read-only bounded long-transcription run history; no media or runtime access."""
from contextlib import closing
from pathlib import Path
import re
import sqlite3
import stat

from .backup import DB_NAME
from .campaigns import get_campaign
from .database_health import MAX_BYTES
from .migrations import SCHEMA_VERSION
from .segmented_audio import plan_windows

PAGE_SIZE=25
STATES=("queued","running","completed","failed")


def preview(conn,campaign_id,*,page=0):
    if (conn.in_transaction or not isinstance(campaign_id,str) or
            not re.fullmatch(r"[0-9a-f]{32}",campaign_id) or
            type(page) is not int or not 0<=page<=40000):
        raise ValueError("Invalid long transcription history request")
    with conn:
        conn.execute("BEGIN")
        campaign=get_campaign(conn,campaign_id)
        total=conn.execute("SELECT COUNT(*) FROM long_transcription_runs WHERE campaign_id=?",
                           (campaign_id,)).fetchone()[0]
        page=min(page,max(0,(total-1)//PAGE_SIZE))
        rows=conn.execute("""WITH selected AS (
            SELECT id,simulated,device,total_ms,core_ms,context_ms,created_at,config_sha256
            FROM long_transcription_runs WHERE campaign_id=?
            ORDER BY created_at DESC,id LIMIT ? OFFSET ?)
            SELECT r.id,r.simulated,r.device,r.total_ms,r.core_ms,r.context_ms,r.created_at,r.config_sha256,
                COUNT(w.window_index),MIN(w.window_index),MAX(w.window_index),
                SUM(CASE WHEN w.state='queued' THEN 1 ELSE 0 END),
                SUM(CASE WHEN w.state='running' THEN 1 ELSE 0 END),
                SUM(CASE WHEN w.state='completed' THEN 1 ELSE 0 END),
                SUM(CASE WHEN w.state='failed' THEN 1 ELSE 0 END),
                SUM(CASE WHEN w.state='completed' THEN MIN(r.core_ms,r.total_ms-w.window_index*r.core_ms) ELSE 0 END)
            FROM selected r LEFT JOIN long_transcription_windows w ON w.run_id=r.id
            GROUP BY r.id ORDER BY r.created_at DESC,r.id""",
            (campaign_id,PAGE_SIZE,page*PAGE_SIZE)).fetchall()
        items=[]
        for identifier,simulated,device,duration,core,context,created,digest,n,first,last,q,running,done,failed,covered in rows:
            planned=plan_windows(duration,core_ms=core,context_ms=context)
            counts=dict(zip(STATES,(q,running,done,failed)))
            if (n!=len(planned) or first!=0 or last!=n-1 or sum(counts.values())!=n or running>1
                    or not 0<=covered<=duration or (done==n)!=(covered==duration)
                    or simulated not in (0,1) or device not in ("cpu","cuda")
                    or not isinstance(identifier,str) or not re.fullmatch(r"[0-9a-f]{32}",identifier)
                    or not isinstance(digest,str) or not re.fullmatch(r"[0-9a-f]{64}",digest)
                    or type(created) is not int or created<0):
                raise ValueError("Invalid long transcription journal metadata")
            items.append({"id":identifier,"simulated":bool(simulated),"device":device,
                          "config_sha256":digest,"created_at":created,"total_ms":duration,
                          "window_count":n,"window_counts":counts,"completed_core_ms":covered,
                          "complete":done==n})
    return {"schema_version":1,"campaign_id":campaign_id,"campaign_paused":campaign.paused,
            "page":page,"page_size":PAGE_SIZE,"total":total,"items":items,"read_only":True,
            "payload_integrity_verified":False,"permission_verified":False,"duration_verified":False,
            "runtime_verified":False,"launch_authorized":False,"publishing_enabled":False}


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
