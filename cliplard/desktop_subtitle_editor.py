"""Bounded desktop translation authoring; source cue timings are immutable."""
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
_APPROVE={"expected_revision","expected_base_sha256","expected_head_sha256","confirmed"}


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
    fields={"open":_SELECTION,"prepare":_SELECTION|_PREPARE,
            "save":_SELECTION|_PREPARE|{"confirmed","plan_sha256"},
            "approve":_SELECTION|_APPROVE}
    if not isinstance(mode,str) or mode not in fields or set(request)!=fields[mode]:
        raise ValueError("Invalid subtitle editor fields")
    drafts._id(request["campaign_id"]);drafts._id(request["clip_id"])
    editor.language(request["target_language"])
    if mode!="open":
        rev=request["expected_revision"]
        digest=request["expected_head_sha256"]
        low,high=(1,editor.MAX_REVISIONS) if mode=="approve" else (0,editor.MAX_REVISIONS-1)
        if (type(rev) is not int or not low<=rev<=high
                or not _hex(request["expected_base_sha256"])
                or (digest is not None if rev==0 else not _hex(digest))):
            raise ValueError("Invalid subtitle revision reference")
        if mode in ("prepare","save"):
            _texts(request["texts"])
        if mode in ("save","approve") and request["confirmed"] is not True:
            raise ValueError("Explicit subtitle confirmation required")
        if mode=="save" and not _hex(request["plan_sha256"]):
            raise ValueError("Invalid subtitle preparation digest")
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


def _confirmed_plan(request,source,cues,duration,base,current):
    plan=_plan(request,source,cues,duration,base,current)
    if plan["plan_sha256"]!=request["plan_sha256"]:
        raise ValueError("Subtitle preparation changed; prepare again")
    return plan


def _save(conn,request,source,cues,duration,base,current,now):
    plan=_confirmed_plan(request,source,cues,duration,base,current)
    raw=drafts._json({"schema_version":1,"base_sha256":base,"source_language":source,
                      "origin":"manual","texts":plan["texts"]})
    conn.execute("INSERT INTO translation_revisions VALUES (?,?,?,?,?,?,NULL)",
                 (request["clip_id"],request["target_language"],plan["next_revision"],
                  raw,plan["payload_sha256"],now))
    return {"revision":plan["next_revision"],"sha256":plan["payload_sha256"],
            "base_sha256":base,"source_language":source,"origin":"manual",
            "texts":plan["texts"],"created_at":now,"approved_at":None,
            "stale":False,"approved":False},plan


def _check_approval(request,source,cues,duration,base,current):
    if (current is None or current["revision"]!=request["expected_revision"]
            or current["sha256"]!=request["expected_head_sha256"]
            or base!=request["expected_base_sha256"] or current["stale"]
            or current["approved_at"] is not None):
        raise ValueError("Exact unapproved subtitle revision required")
    if current["origin"]=="fixture_v1" and tuple(current["texts"])!=editor.FixtureTranslator().translate(
            source,request["target_language"],tuple(c.text for c in cues)):
        raise ValueError("Stored fixture translation changed")
    # The same snapshot already checked the saved payload against immutable cues.
    encode_srt(editor._translated(cues,current["texts"]),duration_ms=duration)


def _approve(conn,request,source,cues,duration,base,current,now):
    _check_approval(request,source,cues,duration,base,current)
    changed=conn.execute("""UPDATE translation_revisions SET approved_at=?
        WHERE clip_id=? AND target_language=? AND revision=? AND payload_sha256=?
        AND approved_at IS NULL""",(now,request["clip_id"],request["target_language"],
        current["revision"],current["sha256"])).rowcount
    if changed!=1:
        raise ValueError("Subtitle approval changed")
    return {**current,"approved":True,"approved_at":now}


def _write_reference(request,source,cues,duration,base,current,fixture):
    """Project only exact confirmed write identity from a checked snapshot."""
    mode=request["mode"]
    if mode not in ("save","approve") or request.get("confirmed") is not True:
        raise ValueError("Confirmed write request required")
    if mode=="save":
        plan=_confirmed_plan(request,source,cues,duration,base,current)
        revision,digest=plan["next_revision"],plan["payload_sha256"]
    else:
        _check_approval(request,source,cues,duration,base,current)
        revision,digest=current["revision"],current["sha256"]
    return {**{"campaign_id":request["campaign_id"],"clip_id":request["clip_id"],"target_language":request["target_language"]},"mode":mode,"revision":revision,"sha256":digest,"base_sha256":base}


def _report_locked(conn,request,now,*,expected_reference=None):
    if not conn.in_transaction:
        raise ValueError("Editor body requires active transaction")
    cid,clip,target=(request[k] for k in ("campaign_id","clip_id","target_language"))
    mode=request["mode"]
    write=mode in ("save","approve")
    source,cues,duration,base,current,fixture=_snapshot(conn,cid,clip,target,now)
    if expected_reference is not None and _write_reference(request,source,cues,duration,base,current,fixture)!=expected_reference:
        raise ValueError("Admitted write reference changed")
    plan=None
    if mode=="prepare":
        plan=_plan(request,source,cues,duration,base,current)
    elif mode=="save":
        current,plan=_save(conn,request,source,cues,duration,base,current,now)
    elif mode=="approve":
        current=_approve(conn,request,source,cues,duration,base,current,now)
    # Validate the complete receipt before leaving the transaction.
    # A response-size failure rolls back the write.
    return _bounded({"schema_version":1,"mode":mode,"campaign_id":cid,
            "clip_id":clip,"source_language":source,"target_language":target,
            "observed_at":now,"duration_ms":duration,"base_sha256":base,
            "source_cues":[asdict(c) for c in cues],"current":current,
            "fixture_texts":fixture,"plan":plan,"read_only":not write,
            "source_and_export_checked":True,"timing_preserved":True,
            "revision_written":mode=="save","approval_written":mode=="approve","sidecar_written":False,
            "translation_accuracy_verified":False,"model_inference_performed":False,
            "platform_contacted":False,"publication_permission_verified":False,
            "published":False,"publishing_enabled":False})


def report(data_dir,raw,*,clock=time.time):
    request=_request(raw)
    cid,clip,target=(request[k] for k in ("campaign_id","clip_id","target_language"))
    mode=request["mode"]
    write=mode in ("save","approve")
    now=_epoch(int(clock()))
    opener=publication_inspection.confirmed_write_database if write else publication_inspection.database
    with opener(data_dir) as conn:
        with conn:
            conn.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            if write:
                from .local_write_recovery import require_idle_writer_locked
                require_idle_writer_locked(conn,"subtitle")
            return _report_locked(conn,request,now)
