"""Pure advisory caption text correction contract; no persistence or export.

Callers must reconstruct the saved draft and original cues under current
eligibility checks. A digest is an identity check, not an authorization.
"""
import hashlib
import unicodedata

from .advisory_edit_recipe import encode,match_report,_hex
from .captions import Cue,_clean,encode_srt
from .clip_time_map import ClipTimeMap
from .long_transcription import _encode,_hash

MAX_CUES=2000
MAX_TEXT_CHARS=500
MAX_PAYLOAD=256*1024
_IDENTITY_FIELDS=("schema_version","kind","campaign_id","run_id","review_sha256","proposal_sha256",
    "lineage_sha256","clip_transcript_sha256","simulated","all_completed_windows_have_evidence",
    "source_audio_ms","proposal_source_start_ms","proposal_source_end_ms","trim_start_ms","trim_end_ms",
    "source_start_ms","source_end_ms","duration_ms","mode","cue_count","cue_coverage_ms",
    "cue_intervals_sha256","srt_sha256","srt_bytes")
_DISABLED=("runtime_verified","media_duration_verified","editing_authorized","caption_export_authorized",
    "candidate_creation_authorized","rendering_enabled","publishing_enabled")
_TRUE=("expected_compatibility_matched","read_only","advisory_only","caption_timing_checked")
_BIDI_CONTROLS=frozenset(chr(n) for n in (0x061c,0x200e,0x200f,*range(0x202a,0x202f),*range(0x2066,0x206a)))


def _bounded(value):
    raw=_encode(value)
    if len(raw.encode("utf-8"))>MAX_PAYLOAD:
        raise ValueError("Advisory caption editor payload exceeds bound")
    return raw


def _rows(cues,mapping):
    if type(cues) is not tuple or len(cues)>MAX_CUES:
        raise ValueError("Advisory caption editor cue count exceeds bound")
    rows=[]
    previous=0
    text_bytes=0
    for index,cue in enumerate(cues):
        if not isinstance(cue,Cue) or cue.start_ms<previous or len(cue.text)>MAX_TEXT_CHARS:
            raise ValueError("Invalid advisory caption editor cue")
        start,end=mapping.to_source(cue.start_ms,cue.end_ms)
        text_bytes+=len(cue.text.encode("utf-8"))
        if text_bytes>MAX_PAYLOAD:
            raise ValueError("Advisory caption editor text exceeds bound")
        rows.append({"index":index,"start_ms":cue.start_ms,"end_ms":cue.end_ms,
            "source_start_ms":start,"source_end_ms":end,"text":cue.text})
        previous=cue.end_ms
    return rows


def _base(recipe,draft_sha256,compatibility,cues):
    _,digest=encode(recipe)
    if not _hex(draft_sha256,64) or digest!=draft_sha256:
        raise ValueError("Advisory draft fingerprint differs")
    if (not isinstance(compatibility,dict)
            or set(compatibility)!=set((*_IDENTITY_FIELDS,*_TRUE,*_DISABLED,"srt_compatible","compatibility_sha256"))
            or type(compatibility["schema_version"]) is not int or compatibility["schema_version"]!=1
            or compatibility["kind"]!="advisory-caption-trim-v1"
            or any(compatibility[k] is not True for k in _TRUE)
            or any(compatibility[k] is not False for k in _DISABLED)
            or not match_report(recipe,compatibility)):
        raise ValueError("Exact advisory compatibility required")
    identity={k:compatibility[k] for k in _IDENTITY_FIELDS}
    if _hash(_encode(identity))!=recipe["compatibility_sha256"]:
        raise ValueError("Advisory compatibility fingerprint differs")
    mapping=ClipTimeMap(recipe["source_audio_ms"],recipe["proposal_source_start_ms"],
        recipe["proposal_source_end_ms"]).trim(recipe["trim_start_ms"],recipe["trim_end_ms"])
    rows=_rows(cues,mapping)
    intervals=[[row["source_start_ms"],row["source_end_ms"]] for row in rows]
    payload=encode_srt(cues,duration_ms=mapping.duration_ms) if cues else b""
    checks={"source_start_ms":mapping.source_start_ms,"source_end_ms":mapping.source_end_ms,
        "duration_ms":mapping.duration_ms,"cue_count":len(cues),
        "cue_coverage_ms":sum(c.end_ms-c.start_ms for c in cues),
        "cue_intervals_sha256":_hash(_encode(intervals)),
        "srt_sha256":hashlib.sha256(payload).hexdigest() if cues else None,"srt_bytes":len(payload)}
    if any(type(compatibility[k]) is not type(v) or compatibility[k]!=v for k,v in checks.items()) or compatibility["srt_compatible"] is not bool(cues):
        raise ValueError("Original advisory caption evidence differs")
    manifest={"schema_version":1,"kind":"advisory-caption-text-base-v1","draft_sha256":digest,
        "compatibility_sha256":recipe["compatibility_sha256"],"cues":rows}
    return mapping,rows,_hash(_bounded(manifest))


def _replacement(text):
    if (not isinstance(text,str) or not 1<=len(text)<=MAX_TEXT_CHARS or not text.strip()
            or any(unicodedata.category(c) in ("Cc","Cs") or c in _BIDI_CONTROLS for c in text)
            or _clean(text)!=text or "-->" in text):
        raise ValueError("Invalid plain caption replacement")
    return text


def preview(recipe,draft_sha256,compatibility,cues,*,replacements=None,expected_base_sha256=None):
    """Return an in-memory text correction preview against exact original cues.

    Replacements are ordered, unique cue indices with the original cue hash.
    Timing, number of cues and source origin are immutable in this version.
    Never expose this internal helper as an eligibility or production token.
    """
    mapping,rows,base_sha256=_base(recipe,draft_sha256,compatibility,cues)
    if expected_base_sha256 is not None and expected_base_sha256!=base_sha256:
        raise ValueError("Advisory caption base changed")
    if replacements is None:
        replacements=[]
    if type(replacements) is not list or len(replacements)>len(cues) or (replacements and expected_base_sha256 is None):
        raise ValueError("Exact caption base required for replacements")
    revised=list(cues)
    checked=[]
    previous=-1
    text_bytes=0
    for item in replacements:
        if not isinstance(item,dict) or set(item)!={"index","expected_cue_sha256","text"}:
            raise ValueError("Invalid advisory caption replacement")
        index=item["index"]
        if type(index) is not int or not previous<index<len(cues):
            raise ValueError("Duplicate or out-of-order advisory caption replacement")
        cue_sha256=_hash(_encode(rows[index]))
        if item["expected_cue_sha256"]!=cue_sha256:
            raise ValueError("Original advisory cue changed")
        text=_replacement(item["text"])
        if text==cues[index].text:
            raise ValueError("No-op advisory caption replacement")
        text_bytes+=len(text.encode("utf-8"))
        if text_bytes>MAX_PAYLOAD:
            raise ValueError("Advisory caption replacements exceed bound")
        revised[index]=Cue(cues[index].start_ms,cues[index].end_ms,text)
        checked.append({"index":index,"expected_cue_sha256":cue_sha256,"text":text})
        previous=index
    result=tuple(revised)
    revised_rows=_rows(result,mapping)
    revision={"schema_version":1,"kind":"advisory-caption-text-revision-v1",
        "base_sha256":base_sha256,"replacements":checked}
    revision_sha256=_hash(_bounded(revision))
    _bounded(revised_rows)
    payload=encode_srt(result,duration_ms=mapping.duration_ms) if result else b""
    changed={p["index"] for p in checked}
    return {"schema_version":1,"draft_sha256":draft_sha256,"base_sha256":base_sha256,
        "revision_sha256":revision_sha256,"changed_count":len(checked),"duration_ms":mapping.duration_ms,
        "cues":[{**row,"original_cue_sha256":_hash(_encode(original)),"manually_changed":row["index"] in changed}
            for row,original in zip(revised_rows,rows)],
        "srt_sha256":hashlib.sha256(payload).hexdigest() if result else None,"srt_bytes":len(payload),
        "advisory_only":True,"read_only":True,"timing_unchanged":True,
        "current_eligibility_checked":False,"persisted":False,"transcript_modified":False,
        **{key:False for key in _DISABLED}}
