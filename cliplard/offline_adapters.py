"""Synthetic provider contracts only. No provider SDK, network or live API claims."""
from dataclasses import dataclass,asdict
from types import MappingProxyType
import json
import os
from pathlib import Path
import time

from . import publication_drafts as drafts, mock_publication_attempts as attempts
from . import clip_library

MAX_INPUT=2048

@dataclass(frozen=True)
class FixtureContract:
    platform:str
    fixture_version:str
    outcome_field:str

# Deliberately synthetic envelopes, not representations of current API responses.
CONTRACTS=MappingProxyType({p:FixtureContract(p,p+"-fixture-v1",field) for p,field in (
    ("youtube","video_fixture_status"),("instagram","reel_fixture_status"),
    ("facebook","reel_fixture_status"),("tiktok","clip_fixture_status"),
    ("snapchat","story_fixture_status"))})
_CODES=MappingProxyType({"fixture_accepted":"accepted","fixture_missing":"not_found",
    "fixture_uncertain":"ambiguous","fixture_throttled":"rate_limited","fixture_rejected":"rejected"})


def capabilities():
    return {"schema_version":1,"adapters":[{**asdict(c),"simulated":True,
        "manual_review_manifest":True,"live_access":False,"publishing_enabled":False}
        for c in CONTRACTS.values()],"publishing_enabled":False}


def normalize(platform,payload):
    if not isinstance(platform,str) or platform not in CONTRACTS or not isinstance(payload,str) or len(payload.encode("utf-8"))>MAX_INPUT:
        raise ValueError("Invalid adapter fixture")
    try:
        value=json.loads(payload)
    except (ValueError,RecursionError) as exc:
        raise ValueError("Invalid fixture JSON") from exc
    contract=CONTRACTS[platform]
    if (not isinstance(value,dict) or value.get("fixture_version")!=contract.fixture_version or
            value.get("simulated") is not True):
        raise ValueError("Invalid fixture envelope")
    code=value.get(contract.outcome_field)
    if not isinstance(code,str) or code not in _CODES:
        raise ValueError("Unknown fixture outcome")
    outcome=_CODES[code]
    has_cooldown=outcome in ("rate_limited","not_found")
    fields={"fixture_version","simulated",contract.outcome_field}
    if has_cooldown:
        fields.add("cooldown_seconds")
    if set(value)!=fields:
        raise ValueError("Unsupported fixture fields")
    delay=value.get("cooldown_seconds")
    if has_cooldown and (type(delay) is not int or not attempts.MIN_COOLDOWN<=delay<=attempts.MAX_COOLDOWN):
        raise ValueError("Invalid fixture cooldown")
    return {"platform":platform,"fixture_version":contract.fixture_version,
            "outcome":outcome,"cooldown_seconds":delay,"simulated":True,
            "published":False,"publishing_enabled":False}


def reconcile_fixture(conn,cid,did,*,attempt,expected_state,payload,confirmed=False,clock=time.time):
    if conn.in_transaction or confirmed is not True:
        raise ValueError("Explicit fixture reconciliation required")
    # Platform identity comes from the stored draft/account, not the caller.
    drafts._id(cid)
    drafts._id(did)
    row=conn.execute("""SELECT a.platform FROM publication_drafts d JOIN mock_accounts a
        ON a.id=d.account_id WHERE d.campaign_id=? AND d.id=?""",(cid,did)).fetchone()
    if row is None:
        raise ValueError("Unknown fixture draft")
    result=normalize(row[0],payload)
    return attempts.reconcile(conn,cid,did,attempt=attempt,expected_state=expected_state,
        outcome=result["outcome"],cooldown_seconds=result["cooldown_seconds"],confirmed=True,clock=clock)


def manual_review_manifest(conn,cid,did,destination,*,confirmed=False,clock=time.time):
    """Write a local review-only manifest, never media or upload instructions."""
    if conn.in_transaction or confirmed is not True:
        raise ValueError("Explicit local review export required")
    path=Path(destination).expanduser()
    if not path.is_absolute() or path.suffix.lower()!=".json":
        raise ValueError("Absolute JSON destination required")
    result=drafts.preview(conn,cid,did,clock=clock)
    if not result["mock_ready"]:
        raise ValueError("Draft review checks failed")
    draft=result["draft"]
    with conn:
        conn.execute("BEGIN IMMEDIATE")
        stored=conn.execute("SELECT * FROM publication_drafts WHERE campaign_id=? AND id=?",(cid,did)).fetchone()
        if stored is None or stored[5]!=draft["payload_sha256"] or drafts._provenance(conn,cid,stored[2],clock)!=stored[6]:
            raise ValueError("Draft provenance changed")
        row=clip_library._row(conn,cid,stored[2])
        manifest={"schema_version":1,"kind":"local_review_only","draft_id":did,
            "platform_fixture":draft["platform"],"metadata":draft["metadata"],
            "output_sha256":row["output_sha256"],"size_bytes":row["size_bytes"],
            "simulated":True,"publication_permission_verified":False,
            "published":False,"publishing_enabled":False}
        raw=json.dumps(manifest,ensure_ascii=True,indent=2).encode("utf-8")
        fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL|getattr(os,"O_BINARY",0),0o600)
        with os.fdopen(fd,"wb") as stream:
            stream.write(raw)
    return {"manifest_created":True,"kind":"local_review_only","publishing_enabled":False}
