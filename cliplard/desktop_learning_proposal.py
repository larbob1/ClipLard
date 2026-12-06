"""Fixed synthetic ranking proposal preparation; no production consumer or writes."""
import json
import time

from . import learning_preferences as learning,publication_inspection
from .desktop_validation import parse_request
from .publication_drafts import _id,_json,_digest
from .scheduler_config import _epoch

MAX_INPUT=1024
MAX_RESPONSE=8192
FIXTURES=("semantic_gain_v1","heuristic_gain_v1","flat_scores_v1","holdout_conflict_v1","insufficient_samples_v1")
_FIELDS={"campaign_id","expected_revision","expected_semantic","fixture_id"}


def _request(raw):
    r=parse_request(raw,MAX_INPUT)
    if not isinstance(r,dict) or set(r)!=_FIELDS:
        raise ValueError("Invalid synthetic learning proposal request")
    _id(r["campaign_id"])
    if (type(r["expected_revision"]) is not int or not 0<=r["expected_revision"]<=learning.MAX_REVISIONS
            or type(r["expected_semantic"]) is not int or not 0<=r["expected_semantic"]<=100
            or r["expected_semantic"]%learning.STEP or r["fixture_id"] not in FIXTURES):
        raise ValueError("Invalid synthetic learning proposal reference")
    return r


def fixture_payload(fixture_id):
    """Immutable v1 toy data; no input paths, arbitrary rows or provider data."""
    if fixture_id not in FIXTURES:
        raise ValueError("Unknown synthetic learning fixture")
    train=10 if fixture_id=="heuristic_gain_v1" else 90
    holdout=10 if fixture_id=="holdout_conflict_v1" else train
    heuristic,semantic=(50,50) if fixture_id=="flat_scores_v1" else (10,90)
    def batch(prefix,count,completed):
        return [dict(clip_id=f"{prefix}c{i:02d}",source_group=f"{prefix}s{i:02d}",
                     heuristic=heuristic,semantic=semantic,views=100,completed_views=completed)
                for i in range(count)]
    return _json({"training":batch("train",9 if fixture_id=="insufficient_samples_v1" else 10,train),
                  "holdout":batch("holdout",10,holdout),"simulated":True})


def _prepare_locked(conn,r,now):
    history=learning._history(conn,r["campaign_id"])
    if history and history[-1]["created_at"]>now:
        raise ValueError("Learning history clock regressed")
    state=learning._state(r["campaign_id"],history)
    if (state["revision"],state["semantic"])!=(r["expected_revision"],r["expected_semantic"]):
        raise ValueError("Learning revision changed; refresh inventory")
    parts,digest=learning._fixtures(fixture_payload(r["fixture_id"]))
    reviewed=learning._preview(state,parts,digest)
    evidence=reviewed["evidence"]
    result={"schema_version":1,"selection":r,"observed_at":now,"revision":state["revision"],
            "semantic":state["semantic"],"heuristic":state["heuristic"],"default_semantic":learning.DEFAULT,
            "evidence":evidence,"evidence_sha256":_digest(_json(evidence)),
            "proposal_sha256":reviewed["proposal_sha256"],
            "can_review_apply":state["revision"]<learning.MAX_REVISIONS and evidence["report"]["status"]=="review_proposal",
            "simulated":True,"read_only":True,"recorded_history_checked":True,
            "fixture_generated":True,"fixture_rows_disclosed":False,"revision_written":False,
            "automatic_apply":False,"production_enabled":False,"model_training_performed":False,
            "live_metrics_used":False,"platform_contacted":False,"publishing_enabled":False}
    if len(json.dumps(result).encode("ascii"))+1>MAX_RESPONSE:
        raise ValueError("Synthetic learning proposal too large")
    return result


def report(data_dir,raw,*,clock=time.time):
    r=_request(raw)
    now=_epoch(int(clock()))
    with publication_inspection.database(data_dir) as conn:
        with conn:
            conn.execute("BEGIN")
            return _prepare_locked(conn,r,now)
