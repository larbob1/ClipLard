"""Manually reviewed synthetic ranking preferences; no production consumers."""
from dataclasses import asdict
import json
import time

from .bounded_learning import FixtureObservation, MAX_ROWS, MIN_GROUPS, MIN_GAIN, STEP, propose
from .desktop_validation import parse_request
from .crop_plans import _hex
from .campaigns import get_campaign
from .publication_drafts import _id, _json, _digest
from .scheduler_config import _epoch
from .semantic_ranking import RankingWeights

MAX_INPUT = 131072
MAX_REVISIONS = 1000
DEFAULT = RankingWeights().semantic


def _idle(conn, cid):
    if conn.in_transaction:
        raise ValueError("Learning requires an idle connection")
    _id(cid)


def _valid_review_evidence(evidence,previous,semantic):
    """Validate persisted review structure, not the unavailable original rows."""
    if set(evidence)!={"fixture_sha256","report"} or not _hex(evidence["fixture_sha256"]):
        return False
    report=evidence["report"]
    fields={"schema_version","simulated","publishing_enabled","automatic_apply","training_count",
            "holdout_count","baseline_semantic","proposed_semantic","evaluated_semantic",
            "training_loss","holdout_loss","minimum_mean_squared_gain","status"}
    if not isinstance(report,dict) or set(report)!=fields:
        return False
    if (type(report["schema_version"]) is not int or report["schema_version"]!=1
            or report["simulated"] is not True or report["automatic_apply"] is not False
            or report["publishing_enabled"] is not False or report["status"]!="review_proposal"
            or type(report["minimum_mean_squared_gain"]) is not int
            or report["minimum_mean_squared_gain"]!=MIN_GAIN
            or any(type(report[k]) is not int for k in ("baseline_semantic","proposed_semantic","evaluated_semantic"))
            or report["baseline_semantic"]!=previous or report["proposed_semantic"]!=semantic
            or report["evaluated_semantic"]!=semantic or abs(semantic-previous)!=STEP):
        return False
    for count_key,loss_key in (("training_count","training_loss"),("holdout_count","holdout_loss")):
        count=report[count_key]
        loss=report[loss_key]
        if (type(count) is not int or not MIN_GROUPS<=count<=MAX_ROWS
                or not isinstance(loss,dict) or set(loss)!={"baseline_sum","candidate_sum"}
                or any(type(v) is not int or not 0<=v<=100000000*count for v in loss.values())
                or loss["baseline_sum"]-loss["candidate_sum"]<MIN_GAIN*count):
            return False
    return True


def _history(conn, cid):
    get_campaign(conn, cid)
    rows = conn.execute("""SELECT revision,semantic,action,
        CASE WHEN typeof(evidence_json)='text' AND length(CAST(evidence_json AS BLOB))<=4096
             THEN evidence_json END,evidence_sha256,created_at
        FROM synthetic_learning_revisions WHERE campaign_id=? ORDER BY revision LIMIT ?""",
        (cid, MAX_REVISIONS+1)).fetchall()
    if len(rows)>MAX_REVISIONS:
        raise ValueError("Learning revision capacity exceeded")
    result=[]
    previous=DEFAULT
    stamp=0
    for i,(revision,semantic,action,raw,digest,created) in enumerate(rows,1):
        if (type(revision) is not int or revision!=i or type(semantic) is not int
                or not 0<=semantic<=100 or semantic%STEP or _epoch(created)<stamp
                or not isinstance(raw,str) or not _hex(digest) or _digest(raw)!=digest):
            raise ValueError("Learning history integrity failed")
        evidence=parse_request(raw,4096)
        if not isinstance(evidence,dict) or _json(evidence)!=raw:
            raise ValueError("Invalid or noncanonical learning evidence")
        if action=="apply":
            if not _valid_review_evidence(evidence,previous,semantic):
                raise ValueError("Invalid stored learning proposal")
        elif action!="reset" or semantic!=DEFAULT or evidence!={}:
            raise ValueError("Invalid learning reset")
        result.append({"revision":revision,"semantic":semantic,"action":action,
                       "evidence":evidence,"created_at":created})
        previous,stamp=semantic,created
    return result


def _state(cid, history):
    semantic=history[-1]["semantic"] if history else DEFAULT
    return {"campaign_id":cid,"revision":len(history),"semantic":semantic,
            "heuristic":100-semantic,"simulated":True,"production_enabled":False,
            "publishing_enabled":False}


def status(conn,cid):
    _idle(conn,cid)
    with conn:
        conn.execute("BEGIN")
        history=_history(conn,cid)
        return {**_state(cid,history),"history":history}


def _fixtures(payload):
    if not isinstance(payload,str) or len(payload.encode("utf-8"))>MAX_INPUT:
        raise ValueError("Invalid learning fixture input")
    try:
        data=json.loads(payload)
    except (ValueError,RecursionError) as exc:
        raise ValueError("Invalid learning fixture JSON") from exc
    if (not isinstance(data,dict) or set(data)!={"training","holdout","simulated"}
            or data["simulated"] is not True):
        raise ValueError("Explicit synthetic fixtures required")
    parts=[]
    for name in ("training","holdout"):
        values=data[name]
        if not isinstance(values,list) or not 1<=len(values)<=MAX_ROWS:
            raise ValueError("Invalid fixture partition")
        rows=[]
        for item in values:
            if not isinstance(item,dict) or set(item)!={"clip_id","source_group","heuristic","semantic","views","completed_views"}:
                raise ValueError("Invalid fixture observation fields")
            rows.append(FixtureObservation(**item))
        parts.append(sorted(rows,key=lambda row:row.clip_id))
    digest=_digest(_json({"training":[asdict(row) for row in parts[0]],
                          "holdout":[asdict(row) for row in parts[1]]}))
    return parts,digest


def _preview(state,parts,digest):
    report=propose(*parts,baseline=RankingWeights(state["heuristic"],state["semantic"]),simulated=True)
    evidence={"fixture_sha256":digest,"report":report}
    token=_digest(_json({"campaign_id":state["campaign_id"],"revision":state["revision"],
                         "evidence":evidence}))
    return {**state,"evidence":evidence,"proposal_sha256":token}


def preview(conn,cid,payload):
    _idle(conn,cid)
    parts,digest=_fixtures(payload)
    with conn:
        conn.execute("BEGIN")
        return _preview(_state(cid,_history(conn,cid)),parts,digest)


def _change(conn,cid,expected_revision,confirmed,action,payload,expected_sha256,clock):
    _idle(conn,cid)
    if (confirmed is not True or type(expected_revision) is not int
            or not 0<=expected_revision<MAX_REVISIONS):
        raise ValueError("Explicit revision and confirmation required")
    if action=="apply":
        parts,digest=_fixtures(payload)
    with conn:
        conn.execute("BEGIN IMMEDIATE")
        history=_history(conn,cid)
        state=_state(cid,history)
        if state["revision"]!=expected_revision:
            raise ValueError("Learning revision changed; refresh")
        now=_epoch(int(clock()))
        if history and now<history[-1]["created_at"]:
            raise ValueError("Learning clock regressed")
        if action=="apply":
            reviewed=_preview(state,parts,digest)
            report=reviewed["evidence"]["report"]
            if (reviewed["proposal_sha256"]!=expected_sha256
                    or report["status"]!="review_proposal"):
                raise ValueError("Reviewed proposal changed or was rejected")
            semantic=report["proposed_semantic"]
            evidence=reviewed["evidence"]
        else:
            semantic,evidence=DEFAULT,{}
        return _state(cid,_append_locked(conn,cid,history,action,semantic,evidence,now))


def _append_locked(conn,cid,history,action,semantic,evidence,now):
    """Shared append inside the caller's already acquired write transaction."""
    if not conn.in_transaction or len(history)>=MAX_REVISIONS or action not in ("apply","reset"):
        raise ValueError("Learning append requires a valid write transaction")
    raw=_json(evidence)
    conn.execute("INSERT INTO synthetic_learning_revisions VALUES (?,?,?,?,?,?,?)",
                 (cid,len(history)+1,semantic,action,raw,_digest(raw),now))
    after=_history(conn,cid)
    expected={"revision":len(history)+1,"semantic":semantic,"action":action,
              "evidence":evidence,"created_at":now}
    if after!=[*history,expected]:
        raise ValueError("Learning append receipt mismatch")
    return after


def apply(conn,cid,payload,*,expected_revision,expected_sha256,confirmed=False,clock=time.time):
    return _change(conn,cid,expected_revision,confirmed,"apply",payload,expected_sha256,clock)


def reset(conn,cid,*,expected_revision,confirmed=False,clock=time.time):
    return _change(conn,cid,expected_revision,confirmed,"reset",None,None,clock)
