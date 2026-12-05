"""Read-only query-plan diagnostics for fixed application query shapes.

Plans are advisory: no user SQL, query execution, ANALYZE, index creation,
benchmark claim, or raw planner text in the response.
"""
from contextlib import closing
from pathlib import Path
import re
import sqlite3
import stat
import time

from .backup import DB_NAME
from .database_health import EXPECTED_SCHEMA_VERSION, INDEXES, MAX_BYTES
from .migrations import SCHEMA_VERSION

MAX_SECONDS=3
MAX_STEPS=128
CID="0"*32
# Representative synthetic bindings; no private record values are read.
QUERIES=(
    ("discovery_claim", """SELECT j.id FROM jobs j JOIN campaign_sources s ON s.id=j.source_id
        JOIN campaigns c ON c.id=s.campaign_id
        WHERE j.state='queued' AND j.available_at<=? AND j.attempts<j.max_attempts
        AND s.enabled=1 AND c.paused=0 AND c.automation_mode!='manual'
        ORDER BY j.priority DESC, j.created_at, j.id LIMIT 1""",(1000,)),
    ("discovery_history","SELECT id FROM jobs ORDER BY created_at DESC,id LIMIT 200",()),
    ("campaign_media_tasks","SELECT * FROM media_tasks WHERE campaign_id=? ORDER BY priority DESC,created_at,id LIMIT 200",(CID,)),
    ("media_next", """SELECT t.id FROM media_tasks t JOIN campaigns c ON c.id=t.campaign_id
        WHERE t.state='queued' AND t.attempts<3 AND t.kind=? AND c.paused=0
        AND (? IS NULL OR t.campaign_id=?)
        AND (?=0 OR EXISTS (SELECT 1 FROM transcription_runs tr WHERE tr.task_id=t.id)
                 OR EXISTS (SELECT 1 FROM render_runs rr WHERE rr.task_id=t.id))
        AND NOT EXISTS (SELECT 1 FROM render_runs rr LEFT JOIN render_policies rp
            ON rp.campaign_id=t.campaign_id WHERE rr.task_id=t.id
            AND (COALESCE(rp.enabled,0)=0 OR c.automation_mode='manual'))
        AND NOT EXISTS (SELECT 1 FROM transcription_runs tr LEFT JOIN transcription_policies tp
            ON tp.campaign_id=t.campaign_id WHERE tr.task_id=t.id
            AND (COALESCE(tp.enabled,0)=0 OR c.automation_mode='manual'))
        ORDER BY t.priority DESC,t.created_at,t.id LIMIT 200""",("transcribe",CID,CID,1)),
    ("inspection_history","""SELECT id FROM inspection_runs WHERE campaign_id=? AND path=?
        ORDER BY started_at DESC,id LIMIT 25 OFFSET ?""",(CID,"fixture.mp4",0)),
    ("inspection_cost","""SELECT state,started_at,finished_at FROM inspection_runs
        WHERE campaign_id=? AND started_at<? AND (finished_at IS NULL OR finished_at>=?)
        ORDER BY started_at,id LIMIT ?""",(CID,1000,0,10001)),
    ("worker_runtime","""SELECT t.kind,t.attempts,r.attempt,r.state,r.elapsed_ms
        FROM media_runtime_attempts r JOIN media_tasks t ON t.id=r.task_id
        WHERE t.campaign_id=? AND r.started_at>=? AND r.started_at<?
        ORDER BY r.started_at,r.task_id,r.attempt LIMIT ?""",(CID,0,1000,10001)),
    ("cache_retention","SELECT COUNT(*) FROM transcription_cache WHERE campaign_id=? AND last_used<?",(CID,1000)),
    ("mock_calendar","SELECT scheduled_at,timezone,spacing_seconds FROM mock_publication_slots WHERE campaign_id=? ORDER BY scheduled_at LIMIT 1001",(CID,)),
)


def summarize(rows):
    if not rows or len(rows)>MAX_STEPS:
        raise ValueError("Invalid query plan size")
    result={"steps":len(rows),"scan_steps":0,"search_steps":0,"temporary_sort_steps":0,
            "automatic_index_steps":0,"known_indexes":[],"unclassified_steps":0}
    found=set()
    for row in rows:
        detail=row[3]
        if not isinstance(detail,str):
            raise ValueError("Invalid query plan")
        if detail.startswith("SCAN "):
            result["scan_steps"]+=1
        elif detail.startswith("SEARCH "):
            result["search_steps"]+=1
        elif detail.startswith("USE TEMP B-TREE"):
            result["temporary_sort_steps"]+=1
        else:
            result["unclassified_steps"]+=1
        if re.search(r"\bUSING AUTOMATIC\b",detail):
            result["automatic_index_steps"]+=1
        match=re.search(r"\bUSING (?:COVERING )?INDEX ([A-Za-z0-9_]+)(?:\s|$)",detail)
        if match and match[1] in INDEXES:
            found.add(match[1])
    result["known_indexes"]=sorted(found)
    return result


def report(data_dir):
    result={"schema_version":1,"database_schema":None,"status":"incomplete",
            "read_only":True,"queries_executed":False,"index_changes":False,
            "benchmark_performed":False,"publishing_enabled":False,"plans":[],"reason":None,
            "limitations":["synthetic_bindings","planner_output_varies_by_sqlite_and_statistics",
                           "scan_does_not_imply_full_table_scan","no_latency_or_index_recommendation_guarantee"]}
    deadline=time.monotonic()+MAX_SECONDS
    expired=False
    def progress():
        nonlocal expired
        expired=time.monotonic()>=deadline
        return int(expired)
    try:
        path=Path(data_dir).expanduser()/DB_NAME
        info=path.lstat()
        if not stat.S_ISREG(info.st_mode) or not 0<info.st_size<=MAX_BYTES:
            return {**result,"reason":"unsupported_database_file"}
        with closing(sqlite3.connect(path.resolve(strict=True).as_uri()+"?mode=ro",uri=True,timeout=1)) as conn:
            conn.set_progress_handler(progress,1000)
            conn.execute("PRAGMA trusted_schema=OFF")
            conn.execute("PRAGMA query_only=ON")
            conn.execute("BEGIN")
            result["database_schema"]=conn.execute("PRAGMA user_version").fetchone()[0]
            if result["database_schema"]!=SCHEMA_VERSION or SCHEMA_VERSION!=EXPECTED_SCHEMA_VERSION:
                return {**result,"status":"incompatible","reason":"schema_version_mismatch"}
            for key,sql,bindings in QUERIES:
                if progress():
                    return {**result,"reason":"check_budget_exceeded"}
                rows=conn.execute("EXPLAIN QUERY PLAN "+sql,bindings).fetchmany(MAX_STEPS+1)
                result["plans"].append({"query":key,**summarize(rows)})
            result["status"]="complete"
    except FileNotFoundError:
        result.update(status="missing",reason="database_missing")
    except (sqlite3.Error,OSError,ValueError):
        result["reason"]="check_budget_exceeded" if expired else "query_plan_unavailable"
    return result
