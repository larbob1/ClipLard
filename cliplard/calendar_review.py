"""Bounded offline calendar and attempt review; no dispatch or reconciliation."""
from collections import Counter
from contextlib import closing
from pathlib import Path
import sqlite3
import stat
import time

from .backup import DB_NAME
from .database_health import MAX_BYTES
from .migrations import SCHEMA_VERSION
from .campaigns import get_campaign
from . import publication_drafts as drafts,mock_accounts
from .mock_publication_attempts import _scope,_history,MAX_ATTEMPTS
from .mock_publication_schedule import _public
from .scheduler_config import _epoch
from .desktop_slot_recovery import _request as attempt_reference

PAGE_SIZE=25
CAPACITY=1000
STATES=("future","due_unstarted","reconciliation_required","cooldown",
        "retry_window_open","retry_exhausted","accepted_fixture","rejected_fixture",
        "clock_regressed","invalid_record")


def preview(conn,campaign_id,*,page=0,at_utc=None,clock=time.time,include_attempt_reference=False):
    drafts._id(campaign_id)
    if conn.in_transaction or type(page) is not int or not 0<=page<CAPACITY:
        raise ValueError("Invalid calendar review request")
    now=_epoch(int(clock()) if at_utc is None else at_utc)
    with conn:
        conn.execute("BEGIN")
        campaign=get_campaign(conn,campaign_id)
        rows=conn.execute("""SELECT * FROM mock_publication_slots WHERE campaign_id=?
            ORDER BY scheduled_at,draft_id LIMIT ?""",(campaign_id,CAPACITY+1)).fetchall()
        if len(rows)>CAPACITY:
            raise ValueError("Mock calendar capacity exceeded")
        counts=dict.fromkeys(STATES,0)
        daily=Counter()
        items=[]
        for row in rows:
            did=row[0]
            try:
                slot=_public(row)
                draft,_,key=_scope(conn,campaign_id,did)
                account=mock_accounts.detail(conn,slot["account_id"],clock=lambda:now)
                drafts._decode(draft,account)
                history=_history(conn,did,key)
                last=history[-1] if history else None
                retry=last["retry_at"] if last else None
                if any(h["started_at"]<slot["scheduled_at"] for h in history):
                    raise ValueError("Attempt predates reservation")
                if now<max(slot["created_at"],draft[7],last["updated_at"] if last else 0):
                    state="clock_regressed"
                elif not last:
                    state="future" if now<slot["scheduled_at"] else "due_unstarted"
                elif last["state"] in ("pending","ambiguous"):
                    state="reconciliation_required"
                elif last["state"]=="accepted":
                    state="accepted_fixture"
                elif last["state"]=="rejected":
                    state="rejected_fixture"
                elif len(history)>=MAX_ATTEMPTS:
                    state="retry_exhausted"
                else:
                    state="retry_window_open" if now>=retry else "cooldown"
                reference=None
                if include_attempt_reference:
                    reference=attempt_reference({"campaign_id":campaign_id,"draft_id":did,
                        "account_id":slot["account_id"],"platform":account["platform"],
                        "draft_sha256":draft[5],"export_provenance_sha256":draft[6],
                        "scheduled_at":slot["scheduled_at"],"timezone":slot["timezone"],
                        "spacing_seconds":slot["spacing_seconds"]})
                    if _epoch(draft[7])>slot["created_at"]:
                        raise ValueError("Reservation predates draft")
                daily[slot["local_time"][:10]]+=1
                blockers=[]
                if campaign.paused:
                    blockers.append("campaign_paused")
                if account["health"]!="mock_ready":
                    blockers.append("mock_account_not_ready")
                item={"draft_id":did,"scheduled_at":slot["scheduled_at"],
                      "local_time":slot["local_time"],"timezone":slot["timezone"],
                      "platform":account["platform"],"account_health":account["health"],
                      "state":state,"attempt_count":len(history),
                      "last_attempt_state":last["state"] if last else None,
                      "retry_at":retry,"recorded_blockers":blockers,
                      "requires_reconciliation":bool(last and last["state"] in ("pending","ambiguous")),
                      "published":False}
                if include_attempt_reference:
                    item["attempt_reference"]=reference
            except (ValueError,OSError,TypeError,UnicodeError,RecursionError):
                state="invalid_record"
                # Do not expose malformed IDs, paths, raw metadata or error details.
                item={"draft_id":None,"scheduled_at":None,"state":state,
                      "published":False}
            counts[state]+=1
            items.append(item)
        total=len(items)
        page=min(page,max(0,(total-1)//PAGE_SIZE))
        return {"schema_version":1,"campaign_id":campaign_id,"as_of":now,
                "campaign_paused":campaign.paused,"daily_post_limit":campaign.daily_post_limit,
                "daily_recorded_counts":[{"local_date":d,"reservations":n,
                    "exceeds_current_limit":n>campaign.daily_post_limit} for d,n in sorted(daily.items())],
                "daily_counts_exclude_invalid_records":True,
                "counts":counts,"total":total,"page":page,"page_size":PAGE_SIZE,
                "items":items[page*PAGE_SIZE:(page+1)*PAGE_SIZE],
                "local_source_and_export_checked":False,"retry_authorized":False,
                "live_account_verified":False,"read_only":True,"simulated":True,
                "reconciliation_performed":False,"dispatch_performed":False,
                "platform_contacted":False,"published":False,"publishing_enabled":False}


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
