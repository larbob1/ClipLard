"""Validated local-time supervisor windows and durable campaign pacing."""
from datetime import datetime,timezone
import hashlib
import json
import re
import time
from zoneinfo import ZoneInfo,ZoneInfoNotFoundError

from .campaigns import get_campaign

MAX_INPUT=4096
MAX_EPOCH=4102444800
DEFAULT={"timezone":"UTC","windows":[],"min_interval_seconds":0,"max_active_tasks":1}


def _zone(name):
    if not isinstance(name,str) or len(name)>100 or not re.fullmatch(r"[A-Za-z0-9_+-]+(?:/[A-Za-z0-9_+-]+)*",name):
        raise ValueError("Invalid timezone")
    if name=="UTC":
        return timezone.utc
    try:
        return ZoneInfo(name)
    except (ZoneInfoNotFoundError,ValueError) as exc:
        raise ValueError("Timezone data unavailable or invalid") from exc


def _validate(config):
    if not isinstance(config,dict) or set(config)!=set(DEFAULT):
        raise ValueError("Invalid schedule fields")
    _zone(config["timezone"])
    for k,low,high in (("min_interval_seconds",0,86400),("max_active_tasks",1,8)):
        if type(config[k]) is not int or not low<=config[k]<=high:
            raise ValueError("Invalid schedule limit")
    windows=config["windows"]
    if not isinstance(windows,list) or len(windows)>14:
        raise ValueError("Invalid processing windows")
    for w in windows:
        if (not isinstance(w,dict) or set(w)!={"days","start_minute","end_minute"}
                or not isinstance(w["days"],list) or not 1<=len(w["days"])<=7
                or any(type(day) is not int or not 0<=day<=6 for day in w["days"])
                or len(set(w["days"]))!=len(w["days"])
                or type(w["start_minute"]) is not int or not 0<=w["start_minute"]<1440
                or type(w["end_minute"]) is not int or not 0<=w["end_minute"]<=1440
                or w["start_minute"]==w["end_minute"]):
            raise ValueError("Invalid processing window")
    return config


def _epoch(value):
    if type(value) is not int or not 0<=value<=MAX_EPOCH:
        raise ValueError("Invalid UTC timestamp")
    return value


def _raw(config):
    return json.dumps(config,sort_keys=True,separators=(",",":"))


def _digest(raw):
    return hashlib.sha256(raw.encode()).hexdigest()


def _read(conn,campaign_id):
    row=conn.execute("""SELECT revision,payload_json,payload_sha256,last_dispatch
        FROM scheduler_campaign_schedules WHERE campaign_id=?""",(campaign_id,)).fetchone()
    if row is None:
        return None
    rev,raw,digest,last=row
    if not isinstance(raw,str) or len(raw.encode())>MAX_INPUT or _digest(raw)!=digest:
        raise ValueError("Schedule integrity failed")
    if last is not None:
        _epoch(last)
    return rev,_validate(json.loads(raw)),digest,last


def configure(conn,campaign_id,config,*,expected_revision,confirmed=False):
    if conn.in_transaction or confirmed is not True or type(expected_revision) is not int or not 0<=expected_revision<1000000:
        raise ValueError("Explicit schedule configuration required")
    _validate(config)
    raw=_raw(config)
    if len(raw.encode())>MAX_INPUT:
        raise ValueError("Oversized schedule")
    with conn:
        conn.execute("BEGIN IMMEDIATE")
        get_campaign(conn,campaign_id)
        if conn.execute("SELECT state FROM scheduler_state WHERE id=1").fetchone()[0] not in ("ready","stopped"):
            raise ValueError("Stop or recover active supervisor before editing")
        previous=conn.execute("SELECT revision,last_dispatch FROM scheduler_campaign_schedules WHERE campaign_id=?",
                              (campaign_id,)).fetchone()
        if expected_revision!=(previous[0] if previous else 0):
            raise ValueError("Schedule changed; refresh")
        last=previous[1] if previous else None
        conn.execute("""INSERT INTO scheduler_campaign_schedules VALUES (?,?,?,?,?)
            ON CONFLICT(campaign_id) DO UPDATE SET revision=excluded.revision,
            payload_json=excluded.payload_json,payload_sha256=excluded.payload_sha256""",
            (campaign_id,expected_revision+1,raw,_digest(raw),last))
        return {"revision":expected_revision+1,"config":config,"last_dispatch":last,"publishing_enabled":False}


def _inside(local,windows):
    if not windows:
        return True
    day=local.weekday()
    minute=local.hour*60+local.minute
    for w in windows:
        start,end=w["start_minute"],w["end_minute"]
        if start<end:
            if day in w["days"] and start<=minute<end:
                return True
        elif (day in w["days"] and minute>=start) or ((day-1)%7 in w["days"] and minute<end):
            return True
    return False


def _active(conn,campaign_id,now):
    # Preserve each category and its lease predicate in a single snapshot.
    # These are recorded active tasks, not a process-liveness measurement.
    return conn.execute("""SELECT
        (SELECT COUNT(*) FROM media_tasks WHERE campaign_id=? AND state='running')
        + (SELECT COUNT(*) FROM crop_generation_tasks WHERE campaign_id=? AND state='running')
        + (SELECT COUNT(*) FROM long_transcription_windows w JOIN long_transcription_runs r
            ON w.run_id=r.id WHERE r.campaign_id=? AND w.state='running')
        + (SELECT COUNT(*) FROM jobs j JOIN campaign_sources s ON j.source_id=s.id
            WHERE s.campaign_id=? AND j.state='running' AND j.lease_until>?)""",
        (campaign_id,campaign_id,campaign_id,campaign_id,now)).fetchone()[0]


def evaluate(conn,campaign_id,now):
    """Evaluate only supervisor dispatch, not independent manual work."""
    _epoch(now)
    campaign=get_campaign(conn,campaign_id)
    row=_read(conn,campaign_id)
    reasons=[]
    if campaign.paused or campaign.automation_mode=="manual":
        reasons.append("campaign_inactive")
    if row is None:
        return {"configured":False,"revision":0,"config":None,"last_dispatch":None,
                "allowed":not reasons,"reasons":reasons,"at_utc":now,"local_time":None,
                "active_tasks":None,"publishing_enabled":False}
    rev,config,digest,last=row
    local=datetime.fromtimestamp(now,timezone.utc).astimezone(_zone(config["timezone"]))
    active=_active(conn,campaign_id,now)
    if not _inside(local,config["windows"]):
        reasons.append("outside_window")
    if last is not None and now<last:
        reasons.append("clock_regressed")
    elif last is not None and now-last<config["min_interval_seconds"]:
        reasons.append("pacing")
    if active>=config["max_active_tasks"]:
        reasons.append("campaign_concurrency")
    return {"configured":True,"revision":rev,"config":config,"last_dispatch":last,
            "allowed":not reasons,"reasons":reasons,"at_utc":now,"local_time":local.isoformat(),
            "active_tasks":active,"publishing_enabled":False}


def preview(conn,campaign_id,*,at_utc=None,clock=time.time):
    if conn.in_transaction:
        raise ValueError("Schedule preview requires idle connection")
    now=int(clock()) if at_utc is None else at_utc
    with conn:
        conn.execute("BEGIN")
        return evaluate(conn,campaign_id,now)


def record_dispatch(conn,campaign_id,now,revision):
    if not conn.in_transaction:
        raise ValueError("Dispatch requires writer ownership")
    _epoch(now)
    if revision and conn.execute("""UPDATE scheduler_campaign_schedules SET last_dispatch=?
        WHERE campaign_id=? AND revision=?""",(now,campaign_id,revision)).rowcount!=1:
        raise ValueError("Schedule revision changed")
