"""Read-only exact approved translation sidecar preparation.

No destination selection, file writes, translation inference or publishing.
Payload text is returned only as bounded, eligible translated cues so a
desktop verifier can independently reconstruct both canonical encodings.
"""
from dataclasses import asdict
import hashlib
import json
import time

from . import translation,publication_drafts as drafts,publication_inspection
from .captions import encode_srt
from .crop_plans import _hex
from .desktop_subtitle_editor import _snapshot
from .desktop_validation import parse_request
from .scheduler_config import _epoch

MAX_INPUT=2048
MAX_RESPONSE=60000
_FIELDS={"campaign_id","clip_id","target_language","revision","translation_sha256","source_sha256","approved_at","format"}


def _request(raw):
    r=parse_request(raw,MAX_INPUT)
    if not isinstance(r,dict) or set(r)!=_FIELDS:
        raise ValueError("Invalid subtitle sidecar preparation fields")
    drafts._id(r["campaign_id"])
    drafts._id(r["clip_id"])
    translation.language(r["target_language"])
    if (type(r["revision"]) is not int or not 1<=r["revision"]<=translation.MAX_REVISIONS
            or not _hex(r["translation_sha256"]) or not _hex(r["source_sha256"])
            or r["format"] not in ("srt","vtt")):
        raise ValueError("Invalid subtitle sidecar reference")
    _epoch(r["approved_at"])
    return r


def _prepare_locked(conn,r,now):
    source,cues,duration,base,current,_fixture=_snapshot(
        conn,r["campaign_id"],r["clip_id"],r["target_language"],now)
    if (current is None or not current["approved"] or current["stale"]
            or current["revision"]!=r["revision"] or current["sha256"]!=r["translation_sha256"]
            or base!=r["source_sha256"] or current["approved_at"]!=r["approved_at"]):
        raise ValueError("Exact current approved translation required")
    translated=translation._translated(cues,current["texts"])
    encoder=encode_srt if r["format"]=="srt" else translation.encode_vtt
    payload=encoder(translated,duration_ms=duration)
    plan={**r,"source_language":source,"origin":current["origin"],
          "duration_ms":duration,"cue_count":len(translated),
          "payload_sha256":hashlib.sha256(payload).hexdigest(),"size_bytes":len(payload)}
    plan={**plan,"plan_sha256":drafts._digest(drafts._json(plan))}
    result={"schema_version":1,"selection":r,"observed_at":now,"plan":plan,
            "translated_cues":[asdict(c) for c in translated],
            "read_only":True,"source_and_export_checked":True,"timing_preserved":True,
            "approval_checked":True,"destination_selected":False,"sidecar_written":False,
            "revision_written":False,"approval_written":False,"translation_accuracy_verified":False,
            "model_inference_performed":False,"platform_contacted":False,
            "publication_permission_verified":False,"published":False,"publishing_enabled":False}
    if len(json.dumps(result).encode("ascii"))+1>MAX_RESPONSE:
        raise ValueError("Subtitle sidecar preparation too large; use existing local CLI")
    return result,payload


def report(data_dir,raw,*,clock=time.time):
    r=_request(raw)
    now=_epoch(int(clock()))
    with publication_inspection.database(data_dir) as conn:
        with conn:
            conn.execute("BEGIN")
            result,_payload=_prepare_locked(conn,r,now)
            return result
