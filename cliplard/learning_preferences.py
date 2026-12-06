"""Manually reviewed synthetic ranking preferences; no production consumers."""
from dataclasses import asdict
import json
import time

from .bounded_learning import FixtureObservation, MAX_ROWS, STEP, propose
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


def _history(conn, cid):
    get_campaign(conn, cid)
    rows = conn.execute("""SELECT revision,semantic,action,evidence_json,evidence_sha256,created_at
        FROM synthetic_learning_revisions WHERE campaign_id=? ORDER BY revision LIMIT ?""",
        (cid, MAX_REVISIONS+1)).fetchall()
    if len(rows)>MAX_REVISIONS:
        raise ValueError("Learning revision capacity exceeded")
    result=[]
    previous=DEFAULT
    stamp=0
    for i,(revision,semantic,action,raw,digest,created) in enumerate(rows,1):
        if (revision!=i or type(semantic) is not int or not 0<=semantic<=100
                or _epoch(created)<stamp or not isinstance(raw,str)
                or len(raw)>4096 or _digest(raw)!=digest):
            raise ValueError("Learning history integrity failed")
        evidence=json.loads(raw)
        if not isinstance(evidence,dict):
            raise ValueError("Invalid learning evidence")
        if action=="apply":
            report=evidence.get("report")
            if (abs(semantic-previous)!=STEP or not isinstance(report,dict)
                    or report.get("baseline_semantic")!=previous
                    or report.get("proposed_semantic")!=semantic
                    or report.get("status")!="review_proposal"
                    or report.get("simulated") is not True
                    or report.get("automatic_apply") is not False
                    or report.get("publishing_enabled") is not False):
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
