"""Offline reconciliation fixtures; no remote calls, uploads, or automatic retries."""
import time

from . import publication_drafts as drafts,mock_accounts
from .scheduler_config import _epoch
from .mock_publication_schedule import _public as slot_public

MAX_ATTEMPTS=3
MIN_COOLDOWN=60
MAX_COOLDOWN=86400
OUTCOMES=("ambiguous","accepted","not_found","rate_limited","rejected")


def _scope(conn,cid,did):
    drafts._id(cid)
    drafts._id(did)
    draft=conn.execute("SELECT * FROM publication_drafts WHERE campaign_id=? AND id=?",(cid,did)).fetchone()
    slot=conn.execute("SELECT * FROM mock_publication_slots WHERE campaign_id=? AND draft_id=?",(cid,did)).fetchone()
    if draft is None or slot is None or slot[2]!=draft[3]:
        raise ValueError("Unknown mock reservation")
    slot_public(slot)
    # No attempt number or timestamp: every retry retains the same logical key.
    key=drafts._digest(drafts._json({"version":1,"kind":"offline_fixture",
        "draft_id":did,"campaign_id":cid,"account_id":draft[3],
        "payload_sha256":draft[5],"provenance_sha256":draft[6],"scheduled_at":slot[3]}))
    return draft,slot,key


def _history(conn,did,key):
    rows=conn.execute("""SELECT attempt,idempotency_key,state,started_at,updated_at,retry_at
        FROM mock_publication_attempts WHERE draft_id=? ORDER BY attempt LIMIT 4""",(did,)).fetchall()
    if len(rows)>MAX_ATTEMPTS:
        raise ValueError("Invalid attempt count")
    prior=None
    items=[]
    for n,k,state,started,updated,retry in rows:
        if (n!=len(items)+1 or k!=key or state not in ("pending",*OUTCOMES)
                or not 0<=started<=updated<=4102444800
                or (state in ("not_found","rate_limited"))!=(retry is not None)
                or (retry is not None and not updated+MIN_COOLDOWN<=retry<=min(4102444800,updated+MAX_COOLDOWN))
                or (prior is not None and (prior["state"] not in ("not_found","rate_limited") or started<prior["retry_at"]))):
            raise ValueError("Invalid mock attempt history")
        prior={"attempt":n,"idempotency_key":k,"state":state,"started_at":started,"updated_at":updated,"retry_at":retry}
        items.append(prior)
    return items


def _status(cid,did,key,items,now):
    last=items[-1] if items else None
    state=last["state"] if last else "not_started"
    return {"campaign_id":cid,"draft_id":did,"idempotency_key":key,"attempts":items,
            "state":state,"requires_reconciliation":state in ("pending","ambiguous"),
            "retry_window_open":bool(last and len(items)<MAX_ATTEMPTS and last["retry_at"] is not None and now>=last["retry_at"]),
            "as_of":now,"simulated":True,"published":False,"publishing_enabled":False}


def status(conn,cid,did,*,clock=time.time):
    if conn.in_transaction:
        raise ValueError("Attempt status requires idle connection")
    now=_epoch(int(clock()))
    with conn:
        conn.execute("BEGIN")
        _,_,key=_scope(conn,cid,did)
        return _status(cid,did,key,_history(conn,did,key),now)


def begin(conn,cid,did,*,expected_attempt,confirmed=False,clock=time.time):
    if conn.in_transaction or confirmed is not True or type(expected_attempt) is not int or not 0<=expected_attempt<MAX_ATTEMPTS:
        raise ValueError("Explicit mock attempt confirmation required")
    now=_epoch(int(clock()))
    with conn:
        conn.execute("BEGIN IMMEDIATE")
        draft,slot,key=_scope(conn,cid,did)
        items=_history(conn,did,key)
        if len(items)!=expected_attempt:
            raise ValueError("Attempt history changed")
        if now<slot[3]:
            raise ValueError("Mock reservation is not due")
        if items:
            previous=items[-1]
            if previous["state"] not in ("not_found","rate_limited") or now<previous["retry_at"]:
                raise ValueError("Mock retry blocked pending reconciliation or cooldown")
        account=mock_accounts.detail(conn,draft[3],clock=lambda:now)
        drafts._decode(draft,account)
        if account["health"]!="mock_ready" or now<draft[7]:
            raise ValueError("Mock account not ready")
        if drafts._provenance(conn,cid,draft[2],lambda:now)!=draft[6]:
            raise ValueError("Draft provenance changed")
        conn.execute("INSERT INTO mock_publication_attempts VALUES (?,?,?,'pending',?,?,NULL)",
                     (did,len(items)+1,key,now,now))
        # Pending is durable. No external operation takes place.
        return _status(cid,did,key,_history(conn,did,key),now)


def reconcile(conn,cid,did,*,attempt,expected_state,outcome,cooldown_seconds=None,confirmed=False,clock=time.time):
    """Record an explicit synthetic observation, even if eligibility was revoked.

    An observed accepted fixture is terminal; it never means actually published.
    Reconciliation may inspect a prior attempt without starting another.
    """
    if (conn.in_transaction or confirmed is not True or type(attempt) is not int or not 1<=attempt<=MAX_ATTEMPTS
            or expected_state not in ("pending","ambiguous") or outcome not in OUTCOMES):
        raise ValueError("Explicit mock reconciliation required")
    if outcome in ("not_found","rate_limited"):
        if type(cooldown_seconds) is not int or not MIN_COOLDOWN<=cooldown_seconds<=MAX_COOLDOWN:
            raise ValueError("Invalid mock cooldown")
    elif cooldown_seconds is not None:
        raise ValueError("Unexpected mock cooldown")
    now=_epoch(int(clock()))
    with conn:
        conn.execute("BEGIN IMMEDIATE")
        _,_,key=_scope(conn,cid,did)
        items=_history(conn,did,key)
        if not items or len(items)!=attempt:
            raise ValueError("Attempt history changed")
        last=items[-1]
        if last["state"]!=expected_state or now<last["updated_at"]:
            raise ValueError("Attempt state changed or clock regressed")
        retry=_epoch(now+cooldown_seconds) if cooldown_seconds is not None else None
        conn.execute("""UPDATE mock_publication_attempts SET state=?,updated_at=?,retry_at=?
            WHERE draft_id=? AND attempt=? AND state=?""",(outcome,now,retry,did,attempt,expected_state))
        return _status(cid,did,key,_history(conn,did,key),now)
