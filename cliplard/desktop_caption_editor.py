"""Bounded desktop short-candidate caption revision authoring, never rendering."""
from dataclasses import asdict
import hashlib
import json
import time

from . import caption_editor as editor,publication_inspection
from .captions import encode_srt
from .caption_styles import STYLES,encode_ass
from .crop_plans import _hex,_payload,_digest
from .desktop_validation import parse_request,safe_text
from .publication_drafts import _id
from .scheduler_config import _epoch

MAX_INPUT=32768
MAX_RESPONSE=60000
MAX_CUES=100
MAX_HISTORY=25
_SCOPE={"mode","campaign_id","candidate_id"}
_OPEN={"caption_mode"}
_FENCE={"expected_revision","expected_head_sha256","expected_base_sha256","expected_approved_at"}
_EDIT=_FENCE|{"caption_mode","cues"}


def _request(raw):
    r=parse_request(raw,MAX_INPUT)
    if not isinstance(r,dict) or not isinstance(r.get("mode"),str):
        raise ValueError("Invalid caption editor request")
    mode=r["mode"]
    fields={"open":_SCOPE|_OPEN,"prepare":_SCOPE|_EDIT,
            "save":_SCOPE|_EDIT|{"confirmed","plan_sha256"},
            "approve":_SCOPE|_FENCE|{"confirmed"}}
    if mode not in fields or set(r)!=fields[mode]:
        raise ValueError("Invalid caption editor fields")
    _id(r["campaign_id"])
    _id(r["candidate_id"])
    if mode!="approve" and r["caption_mode"] not in ("segments","words"):
        raise ValueError("Invalid caption mode")
    if mode!="open":
        rev=r["expected_revision"]
        if (type(rev) is not int or not 0<=rev<=editor.MAX_REVISIONS
                or not _hex(r["expected_base_sha256"])
                or (r["expected_head_sha256"] is not None if rev==0 else not _hex(r["expected_head_sha256"]))):
            raise ValueError("Invalid caption revision fence")
        approved=r["expected_approved_at"]
        if approved is not None:
            _epoch(approved)
            if rev==0:
                raise ValueError("Invalid absent approval")
        if mode in ("prepare","save"):
            if rev>=editor.MAX_REVISIONS:
                raise ValueError("Caption revision limit reached")
            _cues(r["cues"],120000,r["caption_mode"])
        if mode in ("save","approve") and r["confirmed"] is not True:
            raise ValueError("Explicit caption confirmation required")
        if mode=="save" and not _hex(r["plan_sha256"]):
            raise ValueError("Exact caption plan required")
        if mode=="approve" and (rev==0 or approved is not None):
            raise ValueError("Unapproved saved head required")
    return r


def _cues(cues,duration,mode,*,allow_empty=False):
    if not isinstance(cues,list) or len(cues)>MAX_CUES or any(
            not isinstance(c,dict) or not safe_text(c.get("text"),500) for c in cues):
        raise ValueError("Unsupported desktop caption collection")
    if not cues and allow_empty:
        return ()
    return editor.validate_cues(cues,duration,mode)


def _reference(row,now):
    rev,digest,created,approved=row
    if (type(rev) is not int or not 1<=rev<=editor.MAX_REVISIONS or not _hex(digest)
            or type(created) is not int or not 0<=created<=now
            or approved is not None and (type(approved) is not int or not created<=approved<=now)):
        raise ValueError("Invalid recorded caption reference")
    return {"revision":rev,"sha256":digest,"created_at":created,"approved_at":approved}


def _head(conn,candidate,now):
    stored=conn.execute("""SELECT revision,
        CASE WHEN typeof(payload_json)='text' AND length(CAST(payload_json AS BLOB))<=?
             THEN payload_json END,payload_sha256,created_at,approved_at
        FROM caption_revisions WHERE candidate_id=? ORDER BY revision DESC LIMIT 1""",
        (editor.MAX_PAYLOAD,candidate)).fetchone()
    if stored is None:
        return None,None
    head=_reference((stored[0],*stored[2:]),now)
    data=editor._decode(stored)
    if _payload(data)!=stored[1]:
        raise ValueError("Noncanonical caption revision")
    _cues(data["cues"],120000,data["mode"])
    return {**head,"base_sha256":data["base_sha256"]},data


def _history(conn,candidate,now):
    rows=conn.execute("""SELECT revision,payload_sha256,created_at,approved_at
        FROM caption_revisions WHERE candidate_id=? ORDER BY revision DESC LIMIT ?""",
        (candidate,MAX_HISTORY+1)).fetchall()
    refs=[_reference(row,now) for row in rows]
    if any(a["revision"]<=b["revision"] or a["created_at"]<b["created_at"]
           for a,b in zip(refs,refs[1:])):
        raise ValueError("Invalid caption history order")
    return refs[:MAX_HISTORY],len(refs)>MAX_HISTORY


def _preview(cues,duration):
    srt=encode_srt(cues,duration_ms=duration)
    styles=[]
    dropped=sum(c.end_ms//10<=(c.start_ms+9)//10 for c in cues)
    for style in sorted(STYLES):
        try:
            payload=encode_ass(cues,duration_ms=duration,style=style)
        except ValueError:
            styles.append({"style":style,"status":"unavailable","sha256":None,"bytes":0})
        else:
            styles.append({"style":style,"status":"compiled","sha256":hashlib.sha256(payload).hexdigest(),"bytes":len(payload)})
    return {"srt_sha256":hashlib.sha256(srt).hexdigest(),"srt_bytes":len(srt),
            "ass_rounding_dropped_cues":dropped,"styles":styles}


def _snapshot(conn,cid,candidate,mode,now):
    # Bound and validate stored head before the legacy editor reads it.
    head,_=_head(conn,candidate,now)
    session=editor._open_locked(conn,cid,candidate,mode=mode,clock=lambda:now)
    duration=session["duration_ms"]
    if type(duration) is not int or not 1000<=duration<=120000 or not _hex(session["base_sha256"]):
        raise ValueError("Invalid caption candidate duration")
    if session["revision"]!=(head["revision"] if head else 0) or session["sha256"]!=(head["sha256"] if head else None):
        raise ValueError("Caption head changed")
    _cues(session["cues"],duration,session["mode"],allow_empty=session["status"]!="current")
    history,truncated=_history(conn,candidate,now)
    if bool(history)!=bool(head) or head and any(history[0][k]!=head[k] for k in history[0]):
        raise ValueError("Inconsistent caption history")
    return session,head,history,truncated


def _fence(r,session,head):
    if (r["expected_base_sha256"]!=session["base_sha256"] or
            r["expected_revision"]!=(head["revision"] if head else 0) or
            r["expected_head_sha256"]!=(head["sha256"] if head else None) or
            r["expected_approved_at"]!=(head["approved_at"] if head else None)):
        raise ValueError("Caption editor changed; reload")


def report(data_dir,raw,*,clock=time.time):
    r=_request(raw)
    cid,candidate,mode=(r[k] for k in ("campaign_id","candidate_id","mode"))
    now=_epoch(int(clock()))
    write=mode in ("save","approve")
    opener=publication_inspection.confirmed_write_database if write else publication_inspection.database
    with opener(data_dir) as conn:
        with conn:
            conn.execute("BEGIN IMMEDIATE" if write else "BEGIN")
            if write:
                from .local_write_recovery import require_authoring_writer_locked
                require_authoring_writer_locked(conn,"caption")
            return _report_locked(conn,r,now)


def _report_locked(conn,r,now,*,reference_only=False,expected_reference=None):
    """Trusted caller owns the transaction; reference-only never mutates."""
    if not conn.in_transaction:
        raise ValueError("Authoring operation requires active transaction")
    _epoch(now)
    cid,candidate,mode=(r[k] for k in ("campaign_id","candidate_id","mode"))
    write=mode in ("save","approve")
    if (reference_only or expected_reference is not None) and not write:
        raise ValueError("Confirmed authoring write required")
    # Scope before any candidate-specific payload inspection.
    editor._base(conn,cid,candidate,lambda:now)
    session,head,history,truncated=_snapshot(conn,cid,candidate,r.get("caption_mode","segments"),now)
    plan=None
    if mode!="open":
        _fence(r,session,head)
    if mode in ("prepare","save"):
        cues=_cues(r["cues"],session["duration_ms"],r["caption_mode"])
        payload=_payload({"base_sha256":session["base_sha256"],"mode":r["caption_mode"],"cues":[asdict(c) for c in cues]})
        plan={"campaign_id":cid,"candidate_id":candidate,"base_sha256":session["base_sha256"],
              "expected_revision":r["expected_revision"],"expected_head_sha256":r["expected_head_sha256"],
              "expected_approved_at":r["expected_approved_at"],"next_revision":r["expected_revision"]+1,
              "caption_mode":r["caption_mode"],"duration_ms":session["duration_ms"],
              "cues":[asdict(c) for c in cues],"payload_sha256":_digest(payload),
              "preview":_preview(cues,session["duration_ms"])}
        plan={**plan,"plan_sha256":_digest(_payload(plan))}
        if mode=="save":
            if plan["plan_sha256"]!=r["plan_sha256"]:
                raise ValueError("Caption preparation changed")
            reference={"campaign_id":cid,"candidate_id":candidate,"operation":"save",
                       "revision":plan["next_revision"],"sha256":plan["payload_sha256"],
                       "base_sha256":plan["base_sha256"],"plan_sha256":plan["plan_sha256"]}
            if reference_only:
                return reference
            if expected_reference is not None and reference!=expected_reference:
                raise ValueError("Caption admission reference changed")
            saved=editor._save_locked(conn,cid,candidate,plan["cues"],mode=r["caption_mode"],
                expected_revision=r["expected_revision"],expected_base_sha256=session["base_sha256"],clock=lambda:now)
            session,head,history,truncated=_snapshot(conn,cid,candidate,r["caption_mode"],now)
            if (saved["revision"]!=plan["next_revision"] or saved["sha256"]!=plan["payload_sha256"]
                    or head["sha256"]!=plan["payload_sha256"] or head["revision"]!=plan["next_revision"]
                    or head["approved_at"] is not None or head["created_at"]!=now
                    or head["base_sha256"]!=reference["base_sha256"] or session["cues"]!=plan["cues"]):
                raise ValueError("Caption save receipt mismatch")
    elif mode=="approve":
        if session["status"]!="current" or head is None or head["approved_at"] is not None:
            raise ValueError("Current unapproved caption revision required")
        reference={"campaign_id":cid,"candidate_id":candidate,"operation":"approve",
                   "revision":head["revision"],"sha256":head["sha256"],
                   "base_sha256":session["base_sha256"],"plan_sha256":None}
        if reference_only:
            return reference
        if expected_reference is not None and reference!=expected_reference:
            raise ValueError("Caption admission reference changed")
        editor._approve_locked(conn,cid,candidate,head["revision"],head["sha256"],clock=lambda:now)
        session,head,history,truncated=_snapshot(conn,cid,candidate,session["mode"],now)
        if (head["revision"]!=r["expected_revision"] or head["sha256"]!=r["expected_head_sha256"]
                or head["base_sha256"]!=reference["base_sha256"]
                or head["approved_at"]!=now or not session["approved"]):
            raise ValueError("Caption approval receipt mismatch")
    result={"schema_version":1,"mode":mode,"campaign_id":cid,"candidate_id":candidate,
            "observed_at":now,"duration_ms":session["duration_ms"],"base_sha256":session["base_sha256"],
            "status":session["status"],"caption_mode":session["mode"],"cues":session["cues"],
            "head":head,"history":history,"history_truncated":truncated,"plan":plan,
            "read_only":not write,"source_and_permission_checked":True,
            "revision_written":mode=="save","approval_written":mode=="approve",
            "source_modified":False,"transcript_modified":False,"candidate_approval_modified":False,
            "style_saved":False,"media_rendered":False,"rendering_enabled":False,
            "launch_authorized":False,"publishing_enabled":False}
    if len(json.dumps(result).encode("ascii"))+1>MAX_RESPONSE:
        raise ValueError("Caption editor response too large; use existing local CLI")
    return result


def _write_reference(conn,r,now):
    return _report_locked(conn,r,now,reference_only=True)
