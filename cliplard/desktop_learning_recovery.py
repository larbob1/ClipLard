"""Read-only observation of an exact synthetic preference revision.

A matching historical record is not evidence of which caller appended it.
An absent record is not proof that a pending or interrupted write failed.
"""
import json
import time

from . import learning_preferences as learning,publication_inspection
from .crop_plans import _hex
from .desktop_learning_change import _reference
from .desktop_validation import parse_request
from .publication_drafts import _id,_json,_digest
from .scheduler_config import _epoch

MAX_INPUT=2048
MAX_RESPONSE=8192
_FIELDS={"campaign_id","revision","semantic","action","evidence_sha256","review_sha256","reviewed_at","previous_head"}
_HEAD_FIELDS={"revision","semantic","heuristic","action","created_at","evidence_sha256"}
_EMPTY=_digest(_json({}))


def _weight(value):
    return type(value) is int and 0<=value<=100 and value%learning.STEP==0


def _request(raw):
    r=parse_request(raw,MAX_INPUT)
    if not isinstance(r,dict) or set(r)!=_FIELDS:
        raise ValueError("Invalid learning recovery reference")
    _id(r["campaign_id"])
    revision=r["revision"]
    semantic=r["semantic"]
    reviewed=_epoch(r["reviewed_at"])
    if (type(revision) is not int or not 1<=revision<=learning.MAX_REVISIONS
            or not _weight(semantic) or r["action"] not in ("apply","reset")
            or not _hex(r["evidence_sha256"]) or not _hex(r["review_sha256"])):
        raise ValueError("Invalid learning recovery reference")
    previous=r["previous_head"]
    if revision==1:
        if previous is not None:
            raise ValueError("Invalid initial learning reference")
        baseline=learning.DEFAULT
    else:
        if (not isinstance(previous,dict) or set(previous)!=_HEAD_FIELDS
                or type(previous["revision"]) is not int or previous["revision"]!=revision-1
                or not _weight(previous["semantic"]) or type(previous["heuristic"]) is not int
                or previous["heuristic"]!=100-previous["semantic"]
                or previous["action"] not in ("apply","reset")
                or _epoch(previous["created_at"])>reviewed or not _hex(previous["evidence_sha256"])):
            raise ValueError("Invalid previous learning reference")
        baseline=previous["semantic"]
        if previous["action"]=="reset":
            if baseline!=learning.DEFAULT or previous["evidence_sha256"]!=_EMPTY:
                raise ValueError("Invalid previous reset reference")
        elif previous["evidence_sha256"]==_EMPTY or revision==2 and abs(baseline-learning.DEFAULT)!=learning.STEP:
            raise ValueError("Invalid previous apply reference")
    if r["action"]=="reset":
        if semantic!=learning.DEFAULT or r["evidence_sha256"]!=_EMPTY:
            raise ValueError("Invalid expected reset reference")
    elif abs(semantic-baseline)!=learning.STEP or r["evidence_sha256"]==_EMPTY:
        raise ValueError("Invalid expected apply reference")
    return r


def report(data_dir,raw,*,clock=time.time):
    r=_request(raw)
    now=_epoch(int(clock()))
    if now<r["reviewed_at"]:
        raise ValueError("Learning recovery clock regressed")
    with publication_inspection.database(data_dir) as conn:
        with conn:
            conn.execute("BEGIN")
            history=learning._history(conn,r["campaign_id"])
            if history and history[-1]["created_at"]>now:
                raise ValueError("Learning history clock regressed")
            rev=r["revision"]
            target=_reference(history[rev-1]) if len(history)>=rev else None
            previous=_reference(history[rev-2]) if rev>1 and len(history)>=rev-1 else None
            head=_reference(history[-1]) if history else None
            previous_matches=previous==r["previous_head"]
            matching=(target is not None and previous_matches
                      and target["semantic"]==r["semantic"] and target["action"]==r["action"]
                      and target["evidence_sha256"]==r["evidence_sha256"]
                      and target["created_at"]>=r["reviewed_at"])
            status="absent" if target is None else "matching" if matching else "conflicting"
            result={"schema_version":1,"reference":r,"observed_at":now,
                    "target":target,"previous":previous,"head":head,
                    "previous_matches":previous_matches,"status":status,
                    "simulated":True,"read_only":True,"recorded_history_checked":True,
                    "evidence_payloads_disclosed":False,"review_digest_persisted":False,
                    "write_attempt_verified":False,"absence_proves_failure":False,
                    "revision_written":False,"automatic_apply":False,"production_enabled":False,
                    "model_training_performed":False,"live_metrics_used":False,
                    "platform_contacted":False,"publishing_enabled":False}
            if len(json.dumps(result).encode("ascii"))+1>MAX_RESPONSE:
                raise ValueError("Learning recovery observation too large")
            return result
