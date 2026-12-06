"""Exact recorded offline publication attempt inspection; never an execution gate."""
import time

from . import desktop_slot_recovery as slots, publication_drafts as drafts
from . import publication_inspection, mock_publication_attempts as attempts
from .desktop_validation import parse_request
from .scheduler_config import _epoch

MAX_INPUT=slots.MAX_INPUT


def lookup(conn,request,*,clock=time.time):
    request=slots._request(request)
    if conn.in_transaction:
        raise ValueError("Attempt detail requires idle connection")
    now=_epoch(int(clock()))
    with conn:
        conn.execute("BEGIN")
        recovery=slots._lookup_snapshot(conn,request)
        if recovery["state"]!="matching":
            raise ValueError("Exact recorded reservation unavailable")
        slot=recovery["record"]["slot"]
        cid,did,aid=(request[k] for k in ("campaign_id","draft_id","account_id"))
        key=drafts._digest(drafts._json({"version":1,"kind":"offline_fixture",
            "draft_id":did,"campaign_id":cid,"account_id":aid,
            "payload_sha256":request["draft_sha256"],
            "provenance_sha256":request["export_provenance_sha256"],
            "scheduled_at":slot["scheduled_at"]}))
        history=attempts._history(conn,did,key)
        items=[]
        for row in history:
            if (type(row["attempt"]) is not int or
                    type(row["started_at"]) is not int or
                    type(row["updated_at"]) is not int or
                    (row["retry_at"] is not None and type(row["retry_at"]) is not int) or
                    row["started_at"]<slot["scheduled_at"]):
                raise ValueError("Invalid recorded attempt timing")
            items.append({k:row[k] for k in
                ("attempt","state","started_at","updated_at","retry_at")})
        last=items[-1] if items else None
        return {"schema_version":1,"reference":dict(request),"slot":slot,
                "as_of":now,"attempts":items,"attempt_count":len(items),
                "state":last["state"] if last else "not_started",
                "clock_regressed":now<max(slot["created_at"],last["updated_at"] if last else 0),
                "requires_reconciliation":bool(last and last["state"] in ("pending","ambiguous")),
                "read_only":True,"simulated":True,"attempt_history_checked":True,
                "draft_payload_integrity_checked":True,"media_integrity_checked":False,
                "account_readiness_checked":False,"local_eligibility_checked":False,
                "retry_authorized":False,"reconciliation_performed":False,
                "dispatch_performed":False,"platform_contacted":False,
                "publication_permission_verified":False,"published":False,
                "publishing_enabled":False}


def report(data_dir,raw,*,clock=time.time):
    request=slots._request(parse_request(raw,MAX_INPUT))
    with publication_inspection.database(data_dir) as conn:
        return lookup(conn,request,clock=clock)
