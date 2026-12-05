"""Bounded local diagnostics. No free text, command arguments, paths or IDs."""
from contextlib import closing
import json
import os
from pathlib import Path
import sqlite3
import time

from .events import _EVENTS,emit_event
from .migrations import SCHEMA_VERSION

CAPACITY=1000
SEVERITIES=("info","warning","error")
# Existing allowlist plus explicit codes for new workflows.
_CODES=frozenset(_EVENTS)|{"scheduler.completed","quality.completed","workflow_policy.saved"}
CATEGORIES=tuple(sorted({code.split(".")[0] for code in _CODES}))


def _classification(event):
    if not isinstance(event,str) or event not in _CODES:
        raise ValueError("Unsupported diagnostic event")
    return ("error" if event.endswith(".failed") else "warning" if event.endswith(".deferred") else "info",
            event.split(".")[0])


def record(conn,event,*,clock=time.time):
    severity,category=_classification(event)
    if conn.in_transaction:
        raise ValueError("Activity record requires idle connection")
    now=int(clock())
    if not 0<=now<=4102444800:
        raise ValueError("Invalid activity timestamp")
    with conn:
        conn.execute("BEGIN IMMEDIATE")
        seq=conn.execute("SELECT COALESCE(MAX(sequence),0)+1 FROM activity_events").fetchone()[0]
        if type(seq) is not int or not 1<=seq<=9007199254740991:
            raise ValueError("Invalid activity sequence")
        slot=(seq-1)%CAPACITY+1
        conn.execute("""INSERT INTO activity_events VALUES (?,?,?,?,?,?)
            ON CONFLICT(slot) DO UPDATE SET sequence=excluded.sequence,timestamp=excluded.timestamp,
            event=excluded.event,severity=excluded.severity,category=excluded.category""",
            (slot,seq,now,event,severity,category))


def emit_local(data_dir,event,*,persist=True,**counts):
    """Keep existing stderr contract; diagnostic failure cannot undo committed work."""
    # New persistent-only codes need no extension to the legacy stderr contract.
    _classification(event)
    emit_event(event if event in _EVENTS else "settings.completed",**counts)
    if not persist:
        return
    try:
        # Diagnostics must neither initialize nor upgrade an application database.
        path=(Path(data_dir).expanduser()/"cliplard.sqlite3").resolve(strict=True)
        if not path.is_file():
            return
        with closing(sqlite3.connect(path.as_uri()+"?mode=rw",uri=True,timeout=1)) as conn:
            if conn.execute("PRAGMA user_version").fetchone()[0]!=SCHEMA_VERSION:
                return
            conn.execute("PRAGMA trusted_schema=OFF")
            record(conn,event)
    except (OSError,sqlite3.Error,ValueError):
        # Fixed text only; never print exception details or paths.
        emit_event("command.failed")


def page(conn,*,severity="all",category="all",before=None,limit=50):
    if (severity not in ("all",*SEVERITIES) or category not in ("all",*CATEGORIES)
            or type(limit) is not int or not 1<=limit<=100
            or (before is not None and (type(before) is not int or not 1<=before<=9007199254740991))):
        raise ValueError("Invalid activity filter")
    conditions=[]
    params=[]
    if severity!="all":
        conditions.append("severity=?");params.append(severity)
    if category!="all":
        conditions.append("category=?");params.append(category)
    if before is not None:
        conditions.append("sequence<?");params.append(before)
    where=" WHERE "+" AND ".join(conditions) if conditions else ""
    rows=conn.execute("SELECT sequence,timestamp,event,severity,category FROM activity_events"+where+
                      " ORDER BY sequence DESC LIMIT ?",(*params,limit+1)).fetchall()
    items=[]
    for seq,stamp,event,level,cat in rows[:limit]:
        # Reject tampered rows instead of forwarding arbitrary stored strings.
        if (type(seq) is not int or not 1<=seq<=9007199254740991 or
                type(stamp) is not int or not 0<=stamp<=4102444800 or
                _classification(event)!=(level,cat)):
            raise ValueError("Invalid stored diagnostic event")
        items.append({"sequence":seq,"timestamp":stamp,"event":event,"severity":level,"category":cat})
    return {"schema_version":1,"items":items,"next_before":items[-1]["sequence"] if len(rows)>limit else None,
            "capacity":CAPACITY,"categories":list(CATEGORIES),"publishing_enabled":False}


def export(conn,destination,*,severity="all",category="all"):
    """Exclusive-create JSON report; no database modification or overwrite."""
    if conn.in_transaction:
        raise ValueError("Activity export requires idle connection")
    path=Path(destination).expanduser()
    if not path.is_absolute() or path.suffix.lower()!=".json":
        raise ValueError("Absolute JSON destination required")
    with conn:
        conn.execute("BEGIN")
        result=page(conn,severity=severity,category=category,limit=100)
        items=list(result["items"])
        before=result["next_before"]
        while before is not None and len(items)<CAPACITY:
            current=page(conn,severity=severity,category=category,before=before,limit=100)
            items.extend(current["items"])
            before=current["next_before"]
    payload=json.dumps({"schema_version":1,"capacity":CAPACITY,"events":items,
                        "publishing_enabled":False},indent=2).encode("utf-8")
    fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|getattr(os,"O_BINARY",0),0o600)
    # Do not delete paths after a failed write: ownership could have changed.
    with os.fdopen(fd,"wb") as stream:
        stream.write(payload)
    return {"exported":len(items),"publishing_enabled":False}
