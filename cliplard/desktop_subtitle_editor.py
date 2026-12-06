"""Bounded read-only desktop translation authoring; source cue timings are immutable."""
from dataclasses import asdict
import hashlib
import time
import unicodedata

from . import translation as editor,publication_drafts as drafts,publication_inspection
from .captions import encode_srt
from .crop_plans import _hex
from .desktop_validation import parse_request
from .scheduler_config import _epoch

MAX_INPUT=32768
# Native stdout is capped at 65536 bytes. Keep room for JSON whitespace/newline.
MAX_RESPONSE=60000
_SELECTION={"mode","campaign_id","clip_id","target_language"}
_PREPARE={"expected_revision","expected_base_sha256","expected_head_sha256","texts"}


def _texts(value):
    if (not isinstance(value,list) or not 1<=len(value)<=editor.MAX_CUES
            or any(not isinstance(t,str) or not t.strip() or len(t)>500
                   or any(unicodedata.category(c) in ("Cc","Cf","Cs") for c in t) for t in value)):
        raise ValueError("Invalid subtitle text collection")
    return value


def _request(raw):
    request=parse_request(raw,MAX_INPUT)
    if not isinstance(request,dict):
        raise ValueError("Invalid subtitle editor request")
    mode=request.get("mode")
    if mode not in ("open","prepare") or set(request)!=(_SELECTION if mode=="open" else _SELECTION|_PREPARE):
        raise ValueError("Invalid subtitle editor fields")
    drafts._id(request["campaign_id"]);drafts._id(request["clip_id"])
    editor.language(request["target_language"])
    if mode=="prepare":
        rev=request["expected_revision"]
        digest=request["expected_head_sha256"]
        if (type(rev) is not int or not 0<=rev<editor.MAX_REVISIONS
                or not _hex(request["expected_base_sha256"])
                or (digest is not None if rev==0 else not _hex(digest))):
            raise ValueError("Invalid subtitle revision reference")
        _texts(request["texts"])
    return request


def _snapshot(conn,cid,clip,target,now):
    if not conn.in_transaction:
        raise ValueError("Subtitle snapshot requires active transaction")
    source,cues,duration,base=editor._source(conn,cid,clip,target,lambda:now)
    row=conn.execute("""SELECT revision,
        CASE WHEN typeof(payload_json)='text' AND length(CAST(payload_json AS BLOB))<=?
             THEN payload_json ELSE NULL END,
        payload_sha256,created_at,approved_at FROM translation_revisions
        WHERE clip_id=? AND target_language=? ORDER BY revision DESC LIMIT 1""",
        (editor.MAX_INPUT,clip,target)).fetchone()
    current=None
    if row is not None:
        revision,raw,digest,created,approved=row
        if (type(revision) is not int or not 1<=revision<=editor.MAX_REVISIONS
                or not isinstance(raw,str) or not _hex(digest)
                or type(created) is not int or not 0<=created<=now
                or approved is not None and (type(approved) is not int or not created<=approved<=now)):
            raise ValueError("Invalid subtitle revision head")
        data=editor._decode(row)
        _texts(data["texts"])
        if drafts._json(data)!=raw:
            raise ValueError("Noncanonical subtitle revision")
        stale=data["base_sha256"]!=base
        if not stale:
            editor._checked(row,source,cues,duration,base)
        current={"revision":revision,"sha256":digest,"base_sha256":data["base_sha256"],
                 "source_language":data["source_language"],"origin":data["origin"],
                 "texts":data["texts"],"created_at":created,"approved_at":approved,
                 "stale":stale,"approved":not stale and approved is not None}
    try:
        fixture=list(editor.FixtureTranslator().translate(source,target,tuple(c.text for c in cues)))
    except ValueError:
        fixture=None
    return source,cues,duration,base,current,fixture


def _plan(request,source,cues,duration,base,current):
    revision=current["revision"] if current else 0
    digest=current["sha256"] if current else None
    if (request["expected_revision"]!=revision or request["expected_head_sha256"]!=digest
            or request["expected_base_sha256"]!=base or revision>=editor.MAX_REVISIONS):
        raise ValueError("Subtitle editor changed; reload before preparing")
    texts=request["texts"]
    translated=editor._translated(cues,texts)
    payload=encode_srt(translated,duration_ms=duration)
    raw=drafts._json({"schema_version":1,"base_sha256":base,"source_language":source,
                      "origin":"manual","texts":texts})
    if len(raw.encode("utf-8"))>editor.MAX_INPUT:
        raise ValueError("Oversized canonical subtitle revision")
    plan={"campaign_id":request["campaign_id"],"clip_id":request["clip_id"],
          "source_language":source,"target_language":request["target_language"],
          "base_sha256":base,"expected_revision":revision,"expected_head_sha256":digest,
          "expected_head_approved_at":current["approved_at"] if current else None,
          "next_revision":revision+1,"payload_sha256":drafts._digest(raw),
          "subtitle_payload_sha256":hashlib.sha256(payload).hexdigest(),
          "cue_count":len(cues),"duration_ms":duration,"origin":"manual","texts":texts}
    return {**plan,"plan_sha256":drafts._digest(drafts._json(plan))}


def _bounded(result):
    # __main__ uses default json.dumps spacing and ASCII escaping.
    import json
    if len(json.dumps(result).encode("utf-8"))+1>MAX_RESPONSE:
        raise ValueError("Subtitle desktop snapshot too large; use the existing local CLI")
    return result


def report(data_dir,raw,*,clock=time.time):
    request=_request(raw)
    cid,clip,target=(request[k] for k in ("campaign_id","clip_id","target_language"))
    now=_epoch(int(clock()))
    with publication_inspection.database(data_dir) as conn:
        with conn:
            conn.execute("BEGIN")
            source,cues,duration,base,current,fixture=_snapshot(conn,cid,clip,target,now)
            plan=_plan(request,source,cues,duration,base,current) if request["mode"]=="prepare" else None
            return _bounded({"schema_version":1,"mode":request["mode"],"campaign_id":cid,
                    "clip_id":clip,"source_language":source,"target_language":target,
                    "observed_at":now,"duration_ms":duration,"base_sha256":base,
                    "source_cues":[asdict(c) for c in cues],"current":current,
                    "fixture_texts":fixture,"plan":plan,"read_only":True,
                    "source_and_export_checked":True,"timing_preserved":True,
                    "revision_written":False,"approval_written":False,"sidecar_written":False,
                    "translation_accuracy_verified":False,"model_inference_performed":False,
                    "platform_contacted":False,"publication_permission_verified":False,
                    "published":False,"publishing_enabled":False})
