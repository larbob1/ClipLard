"""Explicit revision-bound synthetic learning apply/reset; no production consumer."""
import json
import time

from . import learning_preferences as learning,publication_inspection
from .crop_plans import _hex
from .desktop_learning_proposal import FIXTURES,fixture_payload
from .desktop_validation import parse_request
from .publication_drafts import _id,_json,_digest
from .scheduler_config import _epoch

MAX_INPUT=2048
MAX_RESPONSE=8192
_BASE={"mode","campaign_id","expected_revision","expected_semantic"}


def _request(raw):
    r=parse_request(raw,MAX_INPUT)
    if not isinstance(r,dict) or r.get("mode") not in ("prepare_reset","apply","reset"):
        raise ValueError("Invalid learning change mode")
    mode=r["mode"]
    fields=(_BASE|{"confirmed","fixture_id","proposal_sha256","evidence_sha256"} if mode=="apply"
            else _BASE|{"confirmed","plan_sha256"} if mode=="reset" else _BASE)
    if set(r)!=fields:
        raise ValueError("Invalid learning change fields")
    _id(r["campaign_id"])
    if (type(r["expected_revision"]) is not int or not 0<=r["expected_revision"]<learning.MAX_REVISIONS
            or type(r["expected_semantic"]) is not int or not 0<=r["expected_semantic"]<=100
            or r["expected_semantic"]%learning.STEP):
        raise ValueError("Invalid learning change reference")
    if mode!="prepare_reset" and r["confirmed"] is not True:
        raise ValueError("Explicit synthetic preference confirmation required")
    if mode=="apply" and (r["fixture_id"] not in FIXTURES or not _hex(r["proposal_sha256"]) or not _hex(r["evidence_sha256"])):
        raise ValueError("Exact reviewed synthetic proposal required")
    if mode=="reset" and not _hex(r["plan_sha256"]):
        raise ValueError("Exact reviewed reset plan required")
    return r


def _reset_plan(state):
    plan={"campaign_id":state["campaign_id"],"expected_revision":state["revision"],
          "expected_semantic":state["semantic"],"next_revision":state["revision"]+1,
          "next_semantic":learning.DEFAULT,"action":"reset","evidence_sha256":_digest(_json({}))}
    return {**plan,"plan_sha256":_digest(_json(plan))}


def _reference(row):
    if row is None:
        return None
    return {"revision":row["revision"],"semantic":row["semantic"],
            "heuristic":100-row["semantic"],"action":row["action"],
            "created_at":row["created_at"],"evidence_sha256":_digest(_json(row["evidence"]))}


def report(data_dir,raw,*,clock=time.time):
    r=_request(raw)
    mode=r["mode"]
    write=mode!="prepare_reset"
    now=_epoch(int(clock()))
    opener=publication_inspection.confirmed_write_database if write else publication_inspection.database
    with opener(data_dir) as conn:
        with conn:
            conn.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            history=learning._history(conn,r["campaign_id"])
            state=learning._state(r["campaign_id"],history)
            if (state["revision"],state["semantic"])!=(r["expected_revision"],r["expected_semantic"]):
                raise ValueError("Learning revision changed; refresh")
            if history and history[-1]["created_at"]>now:
                raise ValueError("Learning clock regressed")
            previous=_reference(history[-1] if history else None)
            if mode=="apply":
                parts,digest=learning._fixtures(fixture_payload(r["fixture_id"]))
                reviewed=learning._preview(state,parts,digest)
                evidence=reviewed["evidence"]
                evaluation=evidence["report"]
                if (evaluation["status"]!="review_proposal" or reviewed["proposal_sha256"]!=r["proposal_sha256"]
                        or _digest(_json(evidence))!=r["evidence_sha256"]):
                    raise ValueError("Reviewed proposal changed or was rejected")
                semantic=evaluation["proposed_semantic"]
                action="apply"
                plan={"campaign_id":r["campaign_id"],"expected_revision":state["revision"],
                      "expected_semantic":state["semantic"],"next_revision":state["revision"]+1,
                      "next_semantic":semantic,"action":action,"fixture_id":r["fixture_id"],
                      "evidence_sha256":r["evidence_sha256"],"proposal_sha256":r["proposal_sha256"]}
                plan={**plan,"plan_sha256":_digest(_json(plan))}
            else:
                action="reset"
                semantic=learning.DEFAULT
                evidence={}
                plan=_reset_plan(state)
                if write and r["plan_sha256"]!=plan["plan_sha256"]:
                    raise ValueError("Reviewed reset plan changed")
            head=previous
            if write:
                after=learning._append_locked(conn,r["campaign_id"],history,action,semantic,evidence,now)
                head=_reference(after[-1])
                expected={"revision":plan["next_revision"],"semantic":semantic,"heuristic":100-semantic,
                          "action":action,"created_at":now,"evidence_sha256":plan["evidence_sha256"]}
                if head!=expected or _reference(after[-2] if len(after)>1 else None)!=previous:
                    raise ValueError("Learning change receipt mismatch")
            result={"schema_version":1,"selection":r,"observed_at":now,"previous_head":previous,
                    "head":head,"plan":plan,"simulated":True,"read_only":not write,
                    "recorded_history_checked":True,"revision_written":write,
                    "automatic_apply":False,"production_enabled":False,"model_training_performed":False,
                    "live_metrics_used":False,"platform_contacted":False,"publishing_enabled":False}
            if len(json.dumps(result).encode("ascii"))+1>MAX_RESPONSE:
                raise ValueError("Learning change receipt too large")
            return result
