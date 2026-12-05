"""Explicit local electricity scenario preferences, not actual tariff or billing."""
from dataclasses import asdict
import json

from .cost_reporting import Assumptions

KEY="cost_assumptions_v1"
MAX_REVISION=1000000
MAX_INPUT=1024


def decode(raw):
    if not isinstance(raw,str) or len(raw)>MAX_INPUT:
        raise ValueError("Invalid stored cost preference")
    try:
        data=json.loads(raw)
    except (ValueError,RecursionError) as exc:
        raise ValueError("Invalid stored cost preference") from exc
    if (not isinstance(data,dict) or set(data)!={"revision","assumptions"}
            or type(data["revision"]) is not int or not 1<=data["revision"]<=MAX_REVISION):
        raise ValueError("Invalid cost preference revision")
    values=data["assumptions"]
    if values is not None:
        if not isinstance(values,dict) or set(values)!={"low_watts","high_watts","rate_microunits_per_kwh","currency"}:
            raise ValueError("Invalid stored cost assumptions")
        Assumptions(**values)
    return data


def _read(conn):
    row=conn.execute("SELECT value_json FROM settings WHERE key=?",(KEY,)).fetchone()
    return decode(row[0]) if row else {"revision":0,"assumptions":None}


def _public(data):
    return {**data,"schema_version":1,"scope":"local_device",
            "assumed_not_measured":True,"publishing_enabled":False}


def status(conn):
    if conn.in_transaction:
        raise ValueError("Cost preference requires idle connection")
    with conn:
        conn.execute("BEGIN")
        return _public(_read(conn))


def save(conn,assumptions,*,expected_revision,confirmed=False):
    if (conn.in_transaction or confirmed is not True
            or type(expected_revision) is not int or not 0<=expected_revision<MAX_REVISION
            or (assumptions is not None and type(assumptions) is not Assumptions)):
        raise ValueError("Explicit cost preference revision and confirmation required")
    with conn:
        conn.execute("BEGIN IMMEDIATE")
        old=_read(conn)
        if old["revision"]!=expected_revision:
            raise ValueError("Cost preferences changed; refresh")
        data={"revision":expected_revision+1,
              "assumptions":asdict(assumptions) if assumptions is not None else None}
        raw=json.dumps(data,sort_keys=True,separators=(",",":"))
        conn.execute("""INSERT INTO settings(key,value_json) VALUES (?,?)
            ON CONFLICT(key) DO UPDATE SET value_json=excluded.value_json""",(KEY,raw))
        return _public(decode(raw))


def saved_report(conn,cid,start,end):
    """Pin a saved snapshot for this report; never silently default to a rate."""
    from .cost_reporting import report
    pref=status(conn)
    if pref["assumptions"] is None:
        raise ValueError("No saved cost assumptions configured")
    result=report(conn,cid,start,end,assumptions=Assumptions(**pref["assumptions"]))
    return {**result,"assumptions_source":"saved_device_preference",
            "assumptions_revision":pref["revision"]}
