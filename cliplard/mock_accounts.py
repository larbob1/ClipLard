"""Offline fixture accounts. No real identity, tokens, OAuth or network access."""
import json
import re
import time
from uuid import uuid4

PLATFORMS=("youtube","instagram","facebook","tiktok","snapchat")
CAPACITY=100
LIFETIME=3600
MAX_EPOCH=4102444800
MAX_INPUT=2048


def capabilities():
    return [{"platform":p,"mock_authorization":True,"mock_preview":True,
             "live_connection":False,"live_publication":False,"eligibility_verified":False}
            for p in PLATFORMS]


def _now(clock):
    now=int(clock())
    if not 0<=now<=MAX_EPOCH-LIFETIME:
        raise ValueError("Invalid fixture time")
    return now


def _public(row,now):
    aid,platform,state,revision,updated,expires=row
    if (not isinstance(aid,str) or not re.fullmatch(r"[0-9a-f]{32}",aid)
            or platform not in PLATFORMS or state not in ("disconnected","authorized","revoked")
            or type(revision) is not int or not 1<=revision<=1000000
            or type(updated) is not int or not 0<=updated<=MAX_EPOCH
            or (state=="authorized")!=(expires is not None)
            or (expires is not None and (type(expires) is not int or not updated<expires<=MAX_EPOCH))):
        raise ValueError("Invalid fixture record")
    health="clock_regressed" if now<updated else (
        "expired" if state=="authorized" and now>=expires else
        "mock_ready" if state=="authorized" else state)
    return {"id":aid,"platform":platform,"state":state,"health":health,
            "revision":revision,"updated_at":updated,"expires_at":expires,
            "simulated":True,"eligibility_verified":False,"publishing_enabled":False}


def _row(conn,aid):
    if not isinstance(aid,str) or not re.fullmatch(r"[0-9a-f]{32}",aid):
        raise ValueError("Invalid fixture identifier")
    row=conn.execute("SELECT id,platform,state,revision,updated_at,expires_at FROM mock_accounts WHERE id=?",(aid,)).fetchone()
    if row is None:
        raise ValueError("Unknown fixture account")
    return row


def detail(conn,aid,*,clock=time.time):
    return _public(_row(conn,aid),_now(clock))


def snapshot(conn,*,clock=time.time):
    if conn.in_transaction:
        raise ValueError("Account snapshot requires idle connection")
    now=_now(clock)
    with conn:
        conn.execute("BEGIN")
        rows=conn.execute("""SELECT id,platform,state,revision,updated_at,expires_at
            FROM mock_accounts ORDER BY platform,id LIMIT ?""",(CAPACITY+1,)).fetchall()
        if len(rows)>CAPACITY:
            raise ValueError("Fixture capacity exceeded")
        return {"schema_version":1,"accounts":[_public(r,now) for r in rows],
                "capabilities":capabilities(),"capacity":CAPACITY,"as_of":now,
                "simulated":True,"publishing_enabled":False}


def change(conn,payload,*,clock=time.time):
    if conn.in_transaction or not isinstance(payload,str) or len(payload.encode("utf-8"))>MAX_INPUT:
        raise ValueError("Invalid fixture request")
    try:
        data=json.loads(payload)
    except (ValueError,RecursionError) as exc:
        raise ValueError("Invalid fixture JSON") from exc
    if not isinstance(data,dict) or data.get("confirmed") is not True:
        raise ValueError("Explicit fixture confirmation required")
    action=data.get("action")
    if not isinstance(action,str) or action not in ("create","authorize","refresh","disconnect","revoke"):
        raise ValueError("Invalid fixture action")
    fields={"action","confirmed","platform"} if action=="create" else {"action","confirmed","id","revision"}
    if set(data)!=fields:
        raise ValueError("Unsupported fixture fields")
    now=_now(clock)
    with conn:
        conn.execute("BEGIN IMMEDIATE")
        if action=="create":
            if data["platform"] not in PLATFORMS:
                raise ValueError("Unsupported mock platform")
            if conn.execute("SELECT COUNT(*) FROM mock_accounts").fetchone()[0]>=CAPACITY:
                raise ValueError("Fixture capacity exceeded")
            aid=uuid4().hex
            conn.execute("INSERT INTO mock_accounts VALUES (?,?,'disconnected',1,?,NULL)",(aid,data["platform"],now))
        else:
            aid=data["id"]
            current=_public(_row(conn,aid),now)
            if (type(data["revision"]) is not int or data["revision"]!=current["revision"]
                    or current["revision"]>=1000000 or current["health"]=="clock_regressed"):
                raise ValueError("Fixture changed or clock regressed; refresh")
            state=current["state"]
            # Revoked fixtures remain terminal; a new fixture is explicit.
            if action=="authorize" and state=="disconnected":
                new_state="authorized"
            elif action=="refresh" and state=="authorized":
                new_state="authorized"
            elif action=="disconnect" and state=="authorized":
                new_state="disconnected"
            elif action=="revoke" and state in ("disconnected","authorized"):
                new_state="revoked"
            else:
                raise ValueError("Invalid mock transition")
            expires=now+LIFETIME if new_state=="authorized" else None
            conn.execute("""UPDATE mock_accounts SET state=?,revision=revision+1,updated_at=?,expires_at=?
                            WHERE id=?""",(new_state,now,expires,aid))
        return _public(_row(conn,aid),now)
