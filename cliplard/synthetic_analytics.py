"""Immutable synthetic UTC-day increments. No provider access or real metrics."""
import json
import time

from . import publication_drafts as drafts,mock_publication_attempts as attempts,clip_library
from .campaigns import get_campaign
from .scheduler_config import _epoch

DAY=86400
CAPACITY=10000
MAX_INPUT=4096
LIMITS={"views":1000000000,"likes":1000000000,"comments":1000000000,
        "shares":1000000000,"watch_ms":100000000000,"completed_views":1000000000}


def _day(value):
    value=_epoch(value)
    if value%DAY or value>4102444800-DAY:
        raise ValueError("Expected UTC day boundary")
    return value


def _metrics(value):
    if not isinstance(value,dict) or set(value)!=set(LIMITS):
        raise ValueError("Invalid metric fields")
    for k,limit in LIMITS.items():
        v=value[k]
        if v is not None and (type(v) is not int or not 0<=v<=limit):
            raise ValueError("Invalid metric value")
    if all(v is None for v in value.values()):
        raise ValueError("At least one known metric required")
    if value["views"] is not None and value["completed_views"] is not None and value["completed_views"]>value["views"]:
        raise ValueError("Completed views exceed views")
    if value["views"]==0 and value["watch_ms"] not in (None,0):
        raise ValueError("Watch time without views")
    return value


def _accepted(conn,cid,did):
    _,_,key=attempts._scope(conn,cid,did)
    history=attempts._history(conn,did,key)
    if not history or history[-1]["state"]!="accepted":
        raise ValueError("Accepted synthetic attempt required")
    return history[-1]["updated_at"]


def _decode(raw,digest):
    if not isinstance(raw,str) or len(raw.encode("utf-8"))>MAX_INPUT or drafts._digest(raw)!=digest:
        raise ValueError("Synthetic metric integrity failed")
    data=json.loads(raw)
    return _metrics(data)


def import_day(conn,payload,*,clock=time.time):
    """One immutable increment per draft and completed UTC day, replay safe."""
    if conn.in_transaction or not isinstance(payload,str) or len(payload.encode("utf-8"))>MAX_INPUT:
        raise ValueError("Invalid synthetic import")
    try:
        data=json.loads(payload)
    except (ValueError,RecursionError) as exc:
        raise ValueError("Invalid synthetic metric JSON") from exc
    if (not isinstance(data,dict) or set(data)!={"campaign_id","draft_id","day_utc","metrics","simulated","confirmed"}
            or data["simulated"] is not True or data["confirmed"] is not True):
        raise ValueError("Explicit synthetic import confirmation required")
    cid,did=(drafts._id(data[k]) for k in ("campaign_id","draft_id"))
    day=_day(data["day_utc"])
    now=_epoch(int(clock()))
    if day+DAY>now:
        raise ValueError("Metric day is incomplete or in the future")
    raw=drafts._json(_metrics(data["metrics"]))
    digest=drafts._digest(raw)
    with conn:
        conn.execute("BEGIN IMMEDIATE")
        get_campaign(conn,cid)
        accepted=_accepted(conn,cid,did)
        if accepted>=day+DAY:
            raise ValueError("Metric day predates accepted fixture")
        old=conn.execute("SELECT payload_json,payload_sha256,imported_at FROM synthetic_daily_metrics WHERE draft_id=? AND day_utc=?",(did,day)).fetchone()
        if old:
            _decode(old[0],old[1])
            if old[:2]!=(raw,digest) or old[2]>now:
                raise ValueError("Conflicting metric replay or clock regression")
            state="unchanged"
        else:
            count=conn.execute("""SELECT COUNT(*) FROM synthetic_daily_metrics m JOIN publication_drafts d
                ON d.id=m.draft_id WHERE d.campaign_id=?""",(cid,)).fetchone()[0]
            if count>=CAPACITY:
                raise ValueError("Synthetic analytics capacity reached")
            conn.execute("INSERT INTO synthetic_daily_metrics VALUES (?,?,?,?,?)",(did,day,raw,digest,now))
            state="imported"
        return {"state":state,"draft_id":did,"day_utc":day,"payload_sha256":digest,
                "simulated":True,"publishing_enabled":False}


def _rows(conn,cid,*,clip_id=None,start_day=None,end_day=None):
    """Internal read transaction helper. End boundary exclusive."""
    drafts._id(cid)
    get_campaign(conn,cid)
    clauses=["d.campaign_id=?"]
    params=[cid]
    if clip_id is not None:
        drafts._id(clip_id)
        clip_library._row(conn,cid,clip_id)  # Scope only; no media or rights change.
        clauses.append("d.clip_id=?")
        params.append(clip_id)
    if start_day is not None:
        clauses.append("m.day_utc>=?")
        params.append(_day(start_day))
    if end_day is not None:
        clauses.append("m.day_utc<?")
        params.append(_day(end_day))
    if start_day is not None and end_day is not None and start_day>=end_day:
        raise ValueError("Invalid metric interval")
    rows=conn.execute("""SELECT m.draft_id,d.clip_id,m.day_utc,m.payload_json,m.payload_sha256,m.imported_at
        FROM synthetic_daily_metrics m JOIN publication_drafts d ON d.id=m.draft_id WHERE """+
        " AND ".join(clauses)+" ORDER BY m.day_utc,m.draft_id LIMIT ?",(*params,CAPACITY+1)).fetchall()
    if len(rows)>CAPACITY:
        raise ValueError("Analytics capacity exceeded")
    result=[]
    for did,clip,day,raw,digest,imported in rows:
        _day(day)
        if not day+DAY<=_epoch(imported):
            raise ValueError("Invalid stored import timestamp")
        result.append({"draft_id":did,"clip_id":clip,"day_utc":day,"metrics":_decode(raw,digest)})
    return result


def _aggregate(rows):
    totals=dict.fromkeys(LIMITS,0)
    known=dict.fromkeys(LIMITS,0)
    draft_ids=set()
    clip_ids=set()
    for row in rows:
        draft_ids.add(row["draft_id"])
        clip_ids.add(row["clip_id"])
        for key in LIMITS:
            value=row["metrics"][key]
            if value is not None:
                totals[key]+=value
                known[key]+=1
    return {"row_count":len(rows),"draft_count":len(draft_ids),"clip_count":len(clip_ids),
            "metrics":{key:{"sum":totals[key] if known[key] else None,
                            "known_rows":known[key],"missing_rows":len(rows)-known[key]}
                       for key in LIMITS}}


def summary(conn,cid,*,clip_id=None,start_day=None,end_day=None):
    if conn.in_transaction:
        raise ValueError("Analytics summary requires idle connection")
    with conn:
        conn.execute("BEGIN")
        rows=_rows(conn,cid,clip_id=clip_id,start_day=start_day,end_day=end_day)
        return {"schema_version":1,"campaign_id":cid,"clip_id":clip_id,"start_day":start_day,"end_day":end_day,
                **_aggregate(rows),"simulated":True,"metric_kind":"daily_increment",
                "publishing_enabled":False}
