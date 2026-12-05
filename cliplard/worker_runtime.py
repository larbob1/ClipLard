"""Durable attempt-level local runtime telemetry, not energy measurement."""
import re

from .campaigns import get_campaign

MAX_MS=7*86400*1000
MAX_ROWS=10000
MAX_WINDOW=31*86400
MAX_EPOCH=4102444800


def _epoch(value):
    if type(value) is not int or not 0<=value<=MAX_EPOCH:
        raise ValueError("Invalid UTC timestamp")
    return value


def _id(value):
    if not isinstance(value,str) or not re.fullmatch(r"[0-9a-f]{32}",value):
        raise ValueError("Invalid campaign identifier")
    return value


def read_monotonic(clock):
    """Optional telemetry must not change task outcomes or swallow interrupts."""
    try:
        value=clock()
    except Exception:
        return None
    return value if type(value) is int and value>=0 else None


def elapsed_ms(start_ns,end_ns):
    """Unknown on invalid, regressing or implausibly long monotonic intervals."""
    if (type(start_ns) is not int or type(end_ns) is not int
            or not 0<=start_ns<=end_ns):
        return None
    delta=(end_ns-start_ns)//1000000
    return delta if delta<=MAX_MS else None


def start(conn,task_id,attempt,stamp):
    if not conn.in_transaction:
        raise ValueError("Runtime start requires transaction")
    conn.execute("INSERT INTO media_runtime_attempts VALUES (?,?,?,'running',NULL)",
                 (task_id,attempt,_epoch(stamp)))


def finish(conn,task_id,attempt,state,duration):
    if not conn.in_transaction or state not in ("completed","failed","review_required","interrupted"):
        raise ValueError("Invalid runtime finish")
    if duration is not None and (type(duration) is not int or not 0<=duration<=MAX_MS):
        raise ValueError("Invalid runtime duration")
    if state=="interrupted" and duration is not None:
        raise ValueError("Interrupted runtime is unknown")
    # Pre-migration running tasks have no journal row. Do not fabricate one.
    row=conn.execute("SELECT state FROM media_runtime_attempts WHERE task_id=? AND attempt=?",
                     (task_id,attempt)).fetchone()
    if row is None:
        return
    if row[0]!="running":
        raise ValueError("Runtime attempt already closed")
    conn.execute("UPDATE media_runtime_attempts SET state=?,elapsed_ms=? WHERE task_id=? AND attempt=?",
                 (state,duration,task_id,attempt))


def report(conn,cid,start_utc,end_utc):
    """Summarize attempts by admission timestamp, not prorated active intervals."""
    if conn.in_transaction:
        raise ValueError("Runtime report requires idle connection")
    _id(cid)
    start_utc,end_utc=_epoch(start_utc),_epoch(end_utc)
    if not 0<end_utc-start_utc<=MAX_WINDOW:
        raise ValueError("Select an interval of up to 31 days")
    with conn:
        conn.execute("BEGIN")
        return _report_locked(conn,cid,start_utc,end_utc)


def _report_locked(conn,cid,start_utc,end_utc):
    if not conn.in_transaction:
        raise ValueError("Report requires active read transaction")
    get_campaign(conn,cid)
    rows=conn.execute("""SELECT t.kind,t.attempts,r.attempt,r.state,r.elapsed_ms
        FROM media_runtime_attempts r JOIN media_tasks t ON t.id=r.task_id
        WHERE t.campaign_id=? AND r.started_at>=? AND r.started_at<?
        ORDER BY r.started_at,r.task_id,r.attempt LIMIT ?""",
        (cid,start_utc,end_utc,MAX_ROWS+1)).fetchall()
    if len(rows)>MAX_ROWS:
        raise ValueError("Runtime report row limit exceeded")
    result={kind:{"attempt_count":0,"known_count":0,"unknown_count":0,
                  "summed_task_ms":None,"outcomes":{s:0 for s in
                  ("running","completed","failed","review_required","interrupted")}}
            for kind in ("transcribe","render")}
    for kind,attempts,attempt,state,ms in rows:
        if (kind not in result or type(attempt) is not int or not 1<=attempt<=attempts<=3
                or state not in result[kind]["outcomes"]
                or (ms is not None and (type(ms) is not int or not 0<=ms<=MAX_MS
                                        or state in ("running","interrupted")))):
            raise ValueError("Invalid runtime history")
        item=result[kind]
        item["attempt_count"]+=1
        item["outcomes"][state]+=1
        if ms is None:
            item["unknown_count"]+=1
        else:
            item["known_count"]+=1
            item["summed_task_ms"]=(item["summed_task_ms"] or 0)+ms
    return {"schema_version":1,"campaign_id":cid,"start_utc":start_utc,"end_utc":end_utc,
            "coverage":"journaled_queued_media_attempts_only","selection":"admission_time",
            "by_kind":result,"measured_energy":False,"complete_cost":False,
            "overlap_deduplicated":False,"publishing_enabled":False,
            "limitations":["legacy_attempts_not_backfilled","direct_and_other_workers_excluded",
                           "concurrent_task_times_not_device_time","interrupted_duration_unknown",
                           "whole_attempts_not_prorated"]}
