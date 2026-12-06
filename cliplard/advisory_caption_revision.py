"""Canonical private caption revision records; no database access or writes.

Shape/digest validation does not establish permission, parent authenticity or
replay equivalence. A future writer must reconstruct under its transaction.
"""
from .advisory_caption_text import MAX_CUES, _replacement, preview
from .advisory_edit_recipe import _hex, encode as encode_draft
from .advisory_caption_pages import MAX_INPUT, MAX_PAGE, parse_correction_request
from .desktop_validation import parse_request
from .long_transcription import _encode, _hash

MAX_RECORD_BYTES=18432
_FIELDS=frozenset(("schema_version","kind","campaign_id","lineage_sha256","draft_sha256",
    "compatibility_sha256","base_sha256","revision_sha256","replacements","cue_count","duration_ms",
    "srt_sha256","srt_bytes"))
_HASH_FIELDS=("lineage_sha256","draft_sha256","compatibility_sha256","base_sha256","revision_sha256","srt_sha256")


def _patches(base, replacements):
    # Reserve the largest page index so a stored revision stays pageable.
    data=parse_correction_request(_encode({"page":MAX_PAGE,"expected_base_sha256":base,
                                           "replacements":replacements}))
    if not data["replacements"]:
        raise ValueError("Cannot save an empty caption correction")
    for patch in data["replacements"]:
        _replacement(patch["text"])
    return data["replacements"]


def validate(record):
    if (type(record) is not dict or set(record)!=_FIELDS
            or type(record["schema_version"]) is not int or record["schema_version"]!=1
            or record["kind"]!="advisory-caption-revision-record-v1"
            or not _hex(record["campaign_id"],32)
            or any(not _hex(record[k],64) for k in _HASH_FIELDS)
            or type(record["cue_count"]) is not int or not 1<=record["cue_count"]<=MAX_CUES
            or type(record["duration_ms"]) is not int or not 1000<=record["duration_ms"]<=120000
            or type(record["srt_bytes"]) is not int or not 1<=record["srt_bytes"]<=1048576
            or type(record["replacements"]) is not list):
        raise ValueError("Invalid advisory caption revision record")
    patches=_patches(record["base_sha256"],record["replacements"])
    if len(patches)>record["cue_count"] or patches[-1]["index"]>=record["cue_count"]:
        raise ValueError("Advisory caption revision cue index exceeds bound")
    revision={"schema_version":1,"kind":"advisory-caption-text-revision-v1",
              "base_sha256":record["base_sha256"],"replacements":patches}
    if _hash(_encode(revision))!=record["revision_sha256"]:
        raise ValueError("Advisory caption revision fingerprint differs")
    return record


def encode(record):
    try:
        raw=_encode(validate(record))
        if len(raw.encode("utf-8"))>MAX_RECORD_BYTES:
            raise ValueError("Advisory caption revision record exceeds bound")
    except (TypeError,ValueError,UnicodeError,RecursionError):
        # Suppress parser details that could contain private text.
        raise ValueError("Invalid advisory caption revision record") from None
    return raw,_hash(raw)


def decode(raw,digest):
    if not isinstance(raw,str) or len(raw)>MAX_RECORD_BYTES or not _hex(digest,64):
        raise ValueError("Invalid advisory caption revision payload")
    try:
        value=parse_request(raw,MAX_RECORD_BYTES)
        canonical,actual=encode(value)
        if canonical!=raw or actual!=digest:
            raise ValueError("Advisory caption revision payload differs")
    except (ValueError,TypeError,UnicodeError,RecursionError):
        raise ValueError("Invalid advisory caption revision payload") from None
    return value


def build(recipe,draft_sha256,compatibility,cues,*,expected_base_sha256,
          expected_revision_sha256,replacements):
    """Reconstruct exact original cues and return private canonical record.

    The expected revision must come from a reviewed preview; no implicit
    merging or save of unreviewed patches. No permission check or write here.
    """
    if (not _hex(expected_base_sha256,64) or not _hex(expected_revision_sha256,64)
            or not _hex(draft_sha256,64) or type(replacements) is not list):
        raise ValueError("Exact caption revision selection required")
    try:
        patches=_patches(expected_base_sha256,replacements)
        result=preview(recipe,draft_sha256,compatibility,cues,
                       expected_base_sha256=expected_base_sha256,replacements=patches)
        if result["revision_sha256"]!=expected_revision_sha256:
            raise ValueError("Reviewed caption revision differs")
        record={"schema_version":1,"kind":"advisory-caption-revision-record-v1",
            "campaign_id":recipe["campaign_id"],"lineage_sha256":recipe["lineage_sha256"],
            "draft_sha256":draft_sha256,"compatibility_sha256":recipe["compatibility_sha256"],
            "base_sha256":result["base_sha256"],"revision_sha256":result["revision_sha256"],
            "replacements":patches,"cue_count":len(result["cues"]),"duration_ms":result["duration_ms"],
            "srt_sha256":result["srt_sha256"],"srt_bytes":result["srt_bytes"]}
        return encode(record)
    except (ValueError,TypeError,UnicodeError,RecursionError):
        raise ValueError("Invalid reviewed advisory caption revision") from None


def replay(raw,digest,recipe,draft_sha256,compatibility,cues):
    """Verify stored bytes against freshly reconstructed parent and output.

    Returns only the existing in-memory preview; eligibility is the caller's
    responsibility. Historical metadata listings must not return raw records.
    """
    record=decode(raw,digest)
    _,actual_draft=encode_draft(recipe)
    if (draft_sha256!=actual_draft or record["draft_sha256"]!=draft_sha256
            or any(record[k]!=recipe[k] for k in ("campaign_id","lineage_sha256","compatibility_sha256"))):
        raise ValueError("Advisory caption revision parent differs")
    rebuilt=build(recipe,draft_sha256,compatibility,cues,
        expected_base_sha256=record["base_sha256"],expected_revision_sha256=record["revision_sha256"],
        replacements=record["replacements"])
    if rebuilt!=(raw,digest):
        raise ValueError("Advisory caption revision replay differs")
    return preview(recipe,draft_sha256,compatibility,cues,
        expected_base_sha256=record["base_sha256"],replacements=record["replacements"])
