"""Reviewed clip-relative translation sidecars. No network or model inference."""
from dataclasses import asdict
import hashlib
import json
import os
from pathlib import Path
import re
import tempfile
import time
from typing import Protocol
import unicodedata

from . import publication_drafts as drafts,clip_library
from .caption_editor import approved_cues
from .captions import Cue,build_cues,encode_srt,_stamp,_clean,MAX_BYTES
from .clip_candidates import _row as candidate_row,_check_candidate
from .scheduler_config import _epoch

MAX_INPUT=256*1024
MAX_CUES=2000
MAX_REVISIONS=1000

class TranslationProvider(Protocol):
    def translate(self,source:str,target:str,texts:tuple[str,...])->tuple[str,...]: ...

def language(value):
    # Restricted canonical language-tag subset, not a complete BCP47 registry.
    if not isinstance(value,str) or not re.fullmatch(r"[a-z]{2,3}(?:-[A-Z]{2})?",value) or value in ("und","zxx"):
        raise ValueError("Unsupported language tag")
    return value

class FixtureTranslator:
    """Tiny exact synthetic dictionary. Unsupported phrases refuse, never fabricate."""
    def translate(self,source,target,texts):
        language(source);language(target)
        dictionary={("en","es","Example."):"Ejemplo.",("en","fr","Example."):"Exemple.",
                    ("en","es","Hello."):"Hola.",("en","fr","Hello."):"Bonjour."}
        try:
            return tuple(dictionary[source,target,t] for t in texts)
        except KeyError as exc:
            raise ValueError("No exact translation fixture") from exc

def _source(conn,cid,clip_id,target,clock):
    drafts._id(cid);drafts._id(clip_id);language(target)
    provenance=drafts._provenance(conn,cid,clip_id,clock)
    clip=clip_library._row(conn,cid,clip_id)
    candidate=candidate_row(conn,cid,clip["candidate_id"])
    stored=_check_candidate(conn,cid,candidate,clock=clock)
    source=language(stored.transcript.language)
    if source.split("-")[0]==target.split("-")[0]:
        raise ValueError("Different source and target languages required")
    duration=min(candidate["end_ms"]-candidate["start_ms"],int(clip["duration_seconds"]*1000))
    linked=clip_library.caption_link(conn,clip)
    if linked:
        cues,_=approved_cues(conn,cid,candidate["id"],linked[1],linked[2],historical=True,clock=clock)
    else:
        start=candidate["start_ms"]
        cues=build_cues(stored.transcript,start,start+duration)
    if not 1<=len(cues)<=MAX_CUES:
        raise ValueError("Missing or oversized source cues")
    encode_srt(cues,duration_ms=duration)
    base=drafts._digest(drafts._json({"provenance":provenance,"source_language":source,
        "target_language":target,"duration_ms":duration,"cues":[asdict(c) for c in cues]}))
    return source,cues,duration,base

def _translated(cues,texts):
    if not isinstance(texts,(list,tuple)) or len(texts)!=len(cues):
        raise ValueError("Translation must preserve cue count")
    result=[]
    for cue,text in zip(cues,texts):
        if (not isinstance(text,str) or not text.strip() or len(text)>500 or
                any(unicodedata.category(c) in ("Cc","Cf","Cs") for c in text)):
            raise ValueError("Invalid translated cue text")
        result.append(Cue(cue.start_ms,cue.end_ms,text))
    return tuple(result)

def encode_vtt(cues,*,duration_ms):
    # Reuse the existing validation and plain text normalization. Escape ampersands
    # for WebVTT's entity parser; cue timestamps are emitted separately.
    encode_srt(cues,duration_ms=duration_ms)
    blocks=["WEBVTT\n\n"]
    for c in cues:
        text=_clean(c.text).replace("&","&amp;").replace("-->","--&gt;")
        blocks.append(f"{_stamp(c.start_ms).replace(',','.')} --> {_stamp(c.end_ms).replace(',','.')}\n{text}\n\n")
    payload="".join(blocks).encode("utf-8")
    if len(payload)>MAX_BYTES:
        raise ValueError("Oversized VTT")
    return payload

def _head(conn,clip,target):
    return conn.execute("""SELECT revision,payload_json,payload_sha256,created_at,approved_at
        FROM translation_revisions WHERE clip_id=? AND target_language=? ORDER BY revision DESC LIMIT 1""",(clip,target)).fetchone()

def _decode(row):
    if not isinstance(row[1],str) or len(row[1].encode("utf-8"))>MAX_INPUT or drafts._digest(row[1])!=row[2]:
        raise ValueError("Translation integrity failed")
    data=json.loads(row[1])
    if (not isinstance(data,dict) or set(data)!={"schema_version","base_sha256","source_language","origin","texts"}
            or type(data["schema_version"]) is not int or data["schema_version"]!=1
            or not isinstance(data["base_sha256"],str) or not re.fullmatch(r"[0-9a-f]{64}",data["base_sha256"])
            or data["origin"] not in ("manual","fixture_v1")):
        raise ValueError("Invalid stored translation")
    language(data["source_language"])
    return data

def _checked(row,source,cues,duration,base):
    data=_decode(row)
    if data["base_sha256"]!=base or data["source_language"]!=source:
        raise ValueError("Translation source changed")
    translated=_translated(cues,data["texts"])
    encode_srt(translated,duration_ms=duration)
    return translated

def open_editor(conn,cid,clip,target,*,clock=time.time):
    if conn.in_transaction:
        raise ValueError("Translation editor requires idle connection")
    with conn:
        conn.execute("BEGIN")
        source,cues,duration,base=_source(conn,cid,clip,target,clock)
        head=_head(conn,clip,target)
        current=None
        if head:
            data=_decode(head)
            stale=data["base_sha256"]!=base
            current={"revision":head[0],"sha256":head[2],"origin":data["origin"],"stale":stale,
                     "approved":not stale and head[4] is not None and head[4]<=int(clock()),
                     "cues":None if stale else [asdict(c) for c in _checked(head,source,cues,duration,base)]}
        try:
            fixture=list(FixtureTranslator().translate(source,target,tuple(c.text for c in cues)))
        except ValueError:
            fixture=None
        return {"source_language":source,"target_language":target,"source_cues":[asdict(c) for c in cues],
                "duration_ms":duration,"base_sha256":base,"current":current,"fixture_texts":fixture,
                "fixture_only":True,"publishing_enabled":False}

def save(conn,cid,clip,target,payload,*,expected_revision,expected_base_sha256,clock=time.time):
    if conn.in_transaction or type(expected_revision) is not int or not 0<=expected_revision<MAX_REVISIONS or not isinstance(payload,str) or len(payload.encode("utf-8"))>MAX_INPUT:
        raise ValueError("Invalid translation request")
    try:
        data=json.loads(payload)
    except (ValueError,RecursionError) as exc:
        raise ValueError("Invalid translation JSON") from exc
    if not isinstance(data,dict) or set(data)!={"origin","texts"} or data["origin"] not in ("manual","fixture_v1"):
        raise ValueError("Invalid translation fields")
    with conn:
        conn.execute("BEGIN IMMEDIATE")
        from .local_write_recovery import require_idle_writer_locked
        require_idle_writer_locked(conn,"subtitle")
        source,cues,duration,base=_source(conn,cid,clip,target,clock)
        head=_head(conn,clip,target)
        if expected_revision!=(head[0] if head else 0) or expected_base_sha256!=base:
            raise ValueError("Translation changed; refresh")
        if head:
            _decode(head)
        translated=_translated(cues,data["texts"])
        if data["origin"]=="fixture_v1" and tuple(data["texts"])!=FixtureTranslator().translate(source,target,tuple(c.text for c in cues)):
            raise ValueError("Fixture translation mismatch")
        encode_srt(translated,duration_ms=duration)
        raw=drafts._json({"schema_version":1,"base_sha256":base,"source_language":source,**data})
        if len(raw.encode("utf-8"))>MAX_INPUT:
            raise ValueError("Oversized translation")
        now=_epoch(int(clock()))
        if head and now<max(head[3],head[4] or 0):
            raise ValueError("Translation clock regressed")
        digest=drafts._digest(raw)
        conn.execute("INSERT INTO translation_revisions VALUES (?,?,?,?,?,?,NULL)",(clip,target,expected_revision+1,raw,digest,now))
        return {"revision":expected_revision+1,"sha256":digest,"approved":False,"publishing_enabled":False}

def approve(conn,cid,clip,target,revision,digest,*,confirmed=False,clock=time.time):
    if conn.in_transaction or confirmed is not True or type(revision) is not int:
        raise ValueError("Explicit translation review required")
    with conn:
        conn.execute("BEGIN IMMEDIATE")
        from .local_write_recovery import require_idle_writer_locked
        require_idle_writer_locked(conn,"subtitle")
        source,cues,duration,base=_source(conn,cid,clip,target,clock)
        head=_head(conn,clip,target)
        if head is None or (head[0],head[2])!=(revision,digest):
            raise ValueError("Translation revision changed")
        _checked(head,source,cues,duration,base)
        now=_epoch(int(clock()))
        if now<max(head[3],head[4] or 0):
            raise ValueError("Translation clock regressed")
        if head[4] is None:
            conn.execute("UPDATE translation_revisions SET approved_at=? WHERE clip_id=? AND target_language=? AND revision=?",(now,clip,target,revision))
        return {"revision":revision,"sha256":digest,"approved":True,"publishing_enabled":False}

def export(conn,cid,clip,target,revision,digest,destination,*,confirmed=False,clock=time.time):
    if conn.in_transaction or confirmed is not True or type(revision) is not int:
        raise ValueError("Explicit local subtitle export required")
    path=Path(destination).expanduser()
    if not path.is_absolute() or path.suffix.lower() not in (".srt",".vtt"):
        raise ValueError("Absolute SRT or VTT destination required")
    path=path.parent.resolve(strict=True)/path.name
    if path.exists() or path.is_symlink():
        raise FileExistsError("Subtitle already exists")
    with conn:
        conn.execute("BEGIN IMMEDIATE")
        source,cues,duration,base=_source(conn,cid,clip,target,clock)
        head=_head(conn,clip,target)
        if head is None or (head[0],head[2])!=(revision,digest) or head[4] is None or head[4]>int(clock()):
            raise ValueError("Current reviewed translation required")
        translated=_checked(head,source,cues,duration,base)
        encoder=encode_srt if path.suffix.lower()==".srt" else encode_vtt
        payload=encoder(translated,duration_ms=duration)
        with tempfile.TemporaryDirectory(prefix=".cliplard-translation-",dir=path.parent) as tmp:
            stage=Path(tmp)/"subtitle"
            stage.write_bytes(payload)
            if _source(conn,cid,clip,target,clock)[3]!=base:
                raise ValueError("Translation provenance changed")
            os.link(stage,path)
        return {"sha256":hashlib.sha256(payload).hexdigest(),"revision":revision,"translation_sha256":digest,
                "source_sha256":base,"target_language":target,"cue_count":len(translated),
                "format":path.suffix.lower()[1:],"size_bytes":len(payload),"publishing_enabled":False}
