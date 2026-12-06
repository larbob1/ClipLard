"""Immutable reviewed caption drafts, relative to an approved candidate.

Manual text and timing are not claimed to be original transcript evidence.
No publication permission, raw ASS input, or automatic render dispatch.
"""
from dataclasses import asdict
import json
import time

from .captions import Cue,build_cues,encode_srt
from .caption_styles import encode_ass
from .clip_candidates import _check_candidate,_row
from .crop_plans import _digest,_payload,_hex
from .timeline_editor import _base

MAX_CUES=2000
MAX_PAYLOAD=256*1024
MAX_REVISIONS=10000


def validate_cues(cues,duration_ms,mode):
    if mode not in ("words","segments") or not isinstance(cues,list) or not 1<=len(cues)<=MAX_CUES:
        raise ValueError("Invalid caption collection")
    previous=0
    result=[]
    for item in cues:
        if not isinstance(item,dict) or set(item)!={"start_ms","end_ms","text"}:
            raise ValueError("Invalid caption cue")
        cue=Cue(**item)
        if cue.start_ms<previous or cue.end_ms>duration_ms or len(cue.text)>500:
            raise ValueError("Caption overlap, range or length invalid")
        result.append(cue)
        previous=cue.end_ms
    return tuple(result)


def _head(conn,candidate_id):
    return conn.execute("""SELECT revision,payload_json,payload_sha256,created_at,approved_at
        FROM caption_revisions WHERE candidate_id=? ORDER BY revision DESC LIMIT 1""",
        (candidate_id,)).fetchone()


def _decode(stored):
    rev,raw,digest,created,approved=stored
    if not isinstance(raw,str) or len(raw.encode("utf-8"))>MAX_PAYLOAD or _digest(raw)!=digest:
        raise ValueError("Caption revision integrity failed")
    try:
        data=json.loads(raw)
    except (ValueError,TypeError,RecursionError) as exc:
        raise ValueError("Invalid caption revision") from exc
    if (not isinstance(data,dict) or set(data)!={"base_sha256","mode","cues"}
            or not _hex(data["base_sha256"])):
        raise ValueError("Invalid caption revision")
    return data


def open_editor(conn,campaign_id,candidate_id,*,mode="segments",clock=time.time):
    if conn.in_transaction or mode not in ("words","segments"):
        raise ValueError("Invalid caption editor request")
    with conn:
        conn.execute("BEGIN")
        return _open_locked(conn,campaign_id,candidate_id,mode=mode,clock=clock)


def _open_locked(conn,campaign_id,candidate_id,*,mode,clock):
    if not conn.in_transaction:
        raise ValueError("Caption operation requires active transaction")
    row,base=_base(conn,campaign_id,candidate_id,clock)
    stored=_head(conn,candidate_id)
    duration=row["end_ms"]-row["start_ms"]
    status="new"
    approved=False
    if stored:
        data=_decode(stored)
        if data["base_sha256"]==base:
            validate_cues(data["cues"],duration,data["mode"])
            return {"candidate_id":candidate_id,"revision":stored[0],"sha256":stored[2],
                    "base_sha256":base,"status":"current","approved":stored[4] is not None,
                    "mode":data["mode"],"cues":data["cues"],"duration_ms":duration,
                    "publishing_enabled":False}
        status="stale"
    transcript=_check_candidate(conn,campaign_id,row,clock=clock).transcript
    if mode=="words":
        # Individual actual word timestamps, complete segment fallback only.
        cues=[]
        for segment in transcript.segments:
            if segment.end_ms<=row["start_ms"] or segment.start_ms>=row["end_ms"]:
                continue
            if segment.words:
                from .captions import _clean
                for word in segment.words:
                    text=_clean(word.text)
                    if row["start_ms"]<=word.start_ms<word.end_ms<=row["end_ms"] and text:
                        cues.append(Cue(word.start_ms-row["start_ms"],word.end_ms-row["start_ms"],text))
            elif row["start_ms"]<=segment.start_ms<segment.end_ms<=row["end_ms"]:
                from .captions import _clean
                text=_clean(segment.text)
                if text:
                    cues.append(Cue(segment.start_ms-row["start_ms"],segment.end_ms-row["start_ms"],text))
    else:
        cues=build_cues(transcript,row["start_ms"],row["end_ms"],mode=mode)
    if len(cues)>MAX_CUES or sum(len(c.text.encode("utf-8")) for c in cues)>MAX_PAYLOAD:
        raise ValueError("Initial captions exceed editor bounds")
    return {"candidate_id":candidate_id,"revision":stored[0] if stored else 0,
            "sha256":stored[2] if stored else None,"base_sha256":base,
            "status":status,"approved":approved,"mode":mode,"cues":[asdict(c) for c in cues],
            "duration_ms":duration,"publishing_enabled":False}


def save(conn,campaign_id,candidate_id,cues,*,mode,expected_revision,expected_base_sha256,clock=time.time):
    if (conn.in_transaction or type(expected_revision) is not int or not
            0<=expected_revision<MAX_REVISIONS or not _hex(expected_base_sha256)):
        raise ValueError("Invalid caption save precondition")
    with conn:
        conn.execute("BEGIN IMMEDIATE")
        from .local_write_recovery import require_authoring_writer_locked
        require_authoring_writer_locked(conn,"caption")
        return _save_locked(conn,campaign_id,candidate_id,cues,mode=mode,expected_revision=expected_revision,expected_base_sha256=expected_base_sha256,clock=clock)


def _save_locked(conn,campaign_id,candidate_id,cues,*,mode,expected_revision,expected_base_sha256,clock):
    if not conn.in_transaction:
        raise ValueError("Caption operation requires active transaction")
    row,base=_base(conn,campaign_id,candidate_id,clock)
    head=_head(conn,candidate_id)
    if expected_revision!=(head[0] if head else 0) or expected_base_sha256!=base:
        raise ValueError("Caption editor changed; refresh before saving")
    if head:
        _decode(head)
    duration=row["end_ms"]-row["start_ms"]
    checked=validate_cues(cues,duration,mode)
    payload=_payload({"base_sha256":base,"mode":mode,"cues":[asdict(c) for c in checked]})
    if len(payload.encode("utf-8"))>MAX_PAYLOAD:
        raise ValueError("Oversized caption revision")
    now=int(clock())
    if now<row["reviewed_at"] or (head and now<max(head[3],head[4] or 0)):
        raise ValueError("Invalid revision time")
    digest=_digest(payload)
    conn.execute("INSERT INTO caption_revisions VALUES (?,?,?,?,?,NULL)",
                 (candidate_id,expected_revision+1,payload,digest,now))
    return {"revision":expected_revision+1,"sha256":digest,"base_sha256":base,"approved":False}


def approve(conn,campaign_id,candidate_id,revision,digest,*,confirmed=False,clock=time.time):
    if conn.in_transaction or confirmed is not True or type(revision) is not int or not _hex(digest):
        raise ValueError("Explicit caption approval required")
    with conn:
        conn.execute("BEGIN IMMEDIATE")
        from .local_write_recovery import require_authoring_writer_locked
        require_authoring_writer_locked(conn,"caption")
        return _approve_locked(conn,campaign_id,candidate_id,revision,digest,clock=clock)


def _approve_locked(conn,campaign_id,candidate_id,revision,digest,*,clock):
    if not conn.in_transaction:
        raise ValueError("Caption operation requires active transaction")
    row,base=_base(conn,campaign_id,candidate_id,clock)
    head=_head(conn,candidate_id)
    if not head or (head[0],head[2])!=(revision,digest):
        raise ValueError("Caption revision changed")
    data=_decode(head)
    if data["base_sha256"]!=base:
        raise ValueError("Caption provenance changed")
    cues=validate_cues(data["cues"],row["end_ms"]-row["start_ms"],data["mode"])
    encode_srt(cues,duration_ms=row["end_ms"]-row["start_ms"])
    now=int(clock())
    if now<head[3] or (head[4] is not None and now<head[4]):
        raise ValueError("Invalid approval time")
    if head[4] is None:
        conn.execute("UPDATE caption_revisions SET approved_at=? WHERE candidate_id=? AND revision=?",
                     (now,candidate_id,revision))
    return {"revision":revision,"sha256":digest,"approved":True,"publishing_enabled":False}


def approved_cues(conn,campaign_id,candidate_id,revision,digest,*,historical=False,clock=time.time):
    """Read approved cues; historical access is for existing export verification only."""
    if type(revision) is not int or not _hex(digest):
        raise ValueError("Invalid caption revision reference")
    row,base=_base(conn,campaign_id,candidate_id,clock)
    head=(_head(conn,candidate_id) if not historical else conn.execute(
        """SELECT revision,payload_json,payload_sha256,created_at,approved_at
        FROM caption_revisions WHERE candidate_id=? AND revision=?""",(candidate_id,revision)).fetchone())
    if not head or (head[0],head[2])!=(revision,digest) or head[4] is None or head[4]>int(clock()):
        raise ValueError("Approved caption revision required")
    data=_decode(head)
    if data["base_sha256"]!=base:
        raise ValueError("Caption provenance changed")
    duration=row["end_ms"]-row["start_ms"]
    return validate_cues(data["cues"],duration,data["mode"]),duration


def approved_payload(conn,campaign_id,candidate_id,revision,digest,*,style,clock=time.time):
    """Compile only the current explicitly approved revision for trusted rendering.

    Caller owns resource admission and must recheck before final export.
    This is a payload contract, not a render invocation.
    """
    cues,duration=approved_cues(conn,campaign_id,candidate_id,revision,digest,clock=clock)
    return encode_ass(cues,duration_ms=duration,style=style)
