"""Bounded read-only inspection of campaign-scoped synthetic learning history."""
import time

from . import learning_preferences as learning,publication_inspection
from .desktop_validation import parse_request
from .publication_drafts import _id,_json,_digest
from .scheduler_config import _epoch

MAX_INPUT=512
PAGE_SIZE=25
MAX_PAGE=(learning.MAX_REVISIONS-1)//PAGE_SIZE


def report(data_dir,raw,*,clock=time.time):
    r=parse_request(raw,MAX_INPUT)
    if not isinstance(r,dict) or set(r)!={"campaign_id","page"}:
        raise ValueError("Invalid learning inventory request")
    _id(r["campaign_id"])
    if type(r["page"]) is not int or not 0<=r["page"]<=MAX_PAGE:
        raise ValueError("Invalid learning inventory page")
    now=_epoch(int(clock()))
    with publication_inspection.database(data_dir) as conn:
        with conn:
            conn.execute("BEGIN")
            history=learning._history(conn,r["campaign_id"])
            if history and history[-1]["created_at"]>now:
                raise ValueError("Learning history clock regressed")
            state=learning._state(r["campaign_id"],history)
            # Return only recorded summary metadata; no raw fixture identifiers,
            # training rows, media access or proposal execution.
            ordered=list(reversed(history))
            start=r["page"]*PAGE_SIZE
            items=[{"revision":h["revision"],"semantic":h["semantic"],
                    "heuristic":100-h["semantic"],"action":h["action"],
                    "created_at":h["created_at"],
                    "evidence_sha256":_digest(_json(h["evidence"]))}
                   for h in ordered[start:start+PAGE_SIZE]]
            return {"schema_version":1,"selection":r,"observed_at":now,
                    "revision":state["revision"],"semantic":state["semantic"],
                    "heuristic":state["heuristic"],"default_semantic":learning.DEFAULT,
                    "page_size":PAGE_SIZE,"page_limit":MAX_PAGE,"total":len(history),
                    "items":items,"simulated":True,"read_only":True,
                    "recorded_history_checked":True,"evidence_payloads_disclosed":False,
                    "proposal_executed":False,"revision_written":False,"automatic_apply":False,
                    "production_enabled":False,"platform_contacted":False,
                    "publishing_enabled":False}
