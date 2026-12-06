"""Canonical, text-free advisory edit recipes; no database or production writes."""
import json
import re

from .clip_time_map import ClipTimeMap
from .long_transcription import _encode,_hash

MAX_RECIPE_BYTES=4096
_DIGESTS=("review_sha256","proposal_sha256","lineage_sha256","compatibility_sha256")
_FIELDS=frozenset(("schema_version","kind","campaign_id","run_id",*_DIGESTS,
    "min_ms","target_ms","max_ms","limit","source_audio_ms","proposal_source_start_ms",
    "proposal_source_end_ms","trim_start_ms","trim_end_ms","mode"))


def _hex(value,size):
    return isinstance(value,str) and re.fullmatch(r"[0-9a-f]{%d}"%size,value) is not None


def validate(recipe):
    """Validate only shape and coordinate bounds, never current source eligibility."""
    if not isinstance(recipe,dict) or set(recipe)!=_FIELDS:
        raise ValueError("Invalid advisory edit recipe fields")
    if (type(recipe["schema_version"]) is not int or recipe["schema_version"]!=1
            or recipe["kind"]!="advisory-edit-recipe-v1"
            or any(not _hex(recipe[k],32) for k in ("campaign_id","run_id"))
            or any(not _hex(recipe[k],64) for k in _DIGESTS)
            or any(type(recipe[k]) is not int for k in ("min_ms","target_ms","max_ms","limit"))
            or not 1000<=recipe["min_ms"]<=recipe["target_ms"]<=recipe["max_ms"]<=120000
            or not 1<=recipe["limit"]<=50
            or recipe["mode"] not in ("segments","words","emphasis")):
        raise ValueError("Invalid advisory edit recipe selection")
    mapping=ClipTimeMap(recipe["source_audio_ms"],recipe["proposal_source_start_ms"],recipe["proposal_source_end_ms"])
    if not recipe["min_ms"]<=mapping.duration_ms<=recipe["max_ms"]:
        raise ValueError("Advisory proposal outside review length bounds")
    mapping.trim(recipe["trim_start_ms"],recipe["trim_end_ms"])
    return recipe


def encode(recipe):
    payload=_encode(validate(recipe))
    if len(payload.encode("utf-8"))>MAX_RECIPE_BYTES:
        raise ValueError("Advisory edit recipe exceeds bound")
    return payload,_hash(payload)


def decode(payload,digest):
    """Reject noncanonical JSON, duplicate keys, corruption and unknown fields."""
    if (not isinstance(payload,str) or len(payload)>MAX_RECIPE_BYTES or not _hex(digest,64)):
        raise ValueError("Invalid advisory edit recipe payload")
    try:
        if len(payload.encode("utf-8"))>MAX_RECIPE_BYTES or _hash(payload)!=digest:
            raise ValueError("Advisory edit recipe digest mismatch")
        recipe=json.loads(payload)
        canonical,actual=encode(recipe)
    except (ValueError,TypeError,RecursionError) as exc:
        raise ValueError("Invalid advisory edit recipe") from exc
    if canonical!=payload or actual!=digest:
        raise ValueError("Noncanonical advisory edit recipe")
    return recipe


def build(compatibility,*,min_ms,target_ms,max_ms,limit,keywords=()):
    """Capture a trusted compatibility result and its original review settings.

    A future writer must recompute the report from these settings inside its
    own transaction. This helper alone does not prove settings match the digest.
    The initial recipe intentionally excludes custom keyword text.
    """
    if type(keywords) is not tuple or keywords:
        raise ValueError("Advisory edit recipes require keyword-free review")
    if (not isinstance(compatibility,dict) or compatibility.get("schema_version")!=1
            or compatibility.get("kind")!="advisory-caption-trim-v1"
            or compatibility.get("read_only") is not True
            or compatibility.get("advisory_only") is not True
            or compatibility.get("caption_timing_checked") is not True
            or any(compatibility.get(k) is not False for k in ("runtime_verified","media_duration_verified",
                "editing_authorized","caption_export_authorized","candidate_creation_authorized","rendering_enabled","publishing_enabled"))):
        raise ValueError("Expected advisory compatibility result")
    recipe={"schema_version":1,"kind":"advisory-edit-recipe-v1",
        **{k:compatibility.get(k) for k in ("campaign_id","run_id",*_DIGESTS,"source_audio_ms",
            "proposal_source_start_ms","proposal_source_end_ms","trim_start_ms","trim_end_ms","mode")},
        "min_ms":min_ms,"target_ms":target_ms,"max_ms":max_ms,"limit":limit}
    return encode(recipe)


def replay_options(recipe):
    """Return exact preview arguments; callers must use fresh journal validation."""
    validate(recipe)
    return {"expected_review_sha256":recipe["review_sha256"],"proposal_sha256":recipe["proposal_sha256"],
        "expected_lineage_sha256":recipe["lineage_sha256"],"expected_compatibility_sha256":recipe["compatibility_sha256"],
        **{k:recipe[k] for k in ("min_ms","target_ms","max_ms","limit","trim_start_ms","trim_end_ms","mode")},
        "keywords":()}


def match_report(recipe,report):
    """Check replayed metadata against recipe, not a production authorization."""
    validate(recipe)
    return (isinstance(report,dict) and report.get("expected_compatibility_matched") is True
            and all(report.get(k)==recipe[k] for k in ("campaign_id","run_id",*_DIGESTS,
                "source_audio_ms","proposal_source_start_ms","proposal_source_end_ms","trim_start_ms","trim_end_ms","mode")))
