"""Pure coordinate preparation for a future separate production adapter.

Never reads a database, probes media, executes an encoder or grants authority.
The original seek clock and trimmed subtitle clock are deliberately distinct.
"""
from dataclasses import dataclass,field
import hashlib

from .advisory_caption_revision import replay
from .advisory_caption_text import preview
from .advisory_edit_recipe import _hex
from .captions import Cue,encode_srt
from .clip_time_map import ClipTimeMap
from .long_transcription import _encode,_hash


@dataclass(frozen=True)
class CoordinateProjection:
    """Private in-memory projection; no serialization or worker entry point."""
    source_map:ClipTimeMap
    captions:tuple[Cue,...]=field(repr=False)
    manifest_json:str
    manifest_sha256:str


def prepare(recipe,draft_sha256,compatibility,original_cues,*,expected_base_sha256,
            expected_revision_sha256,record_sha256,record_json=None):
    """Rebuild one exact original or saved revision; no silent fallback.

    Input record bytes must come from a separately authorized exact snapshot.
    This pure function cannot establish current eligibility or persistence.
    No additional trim is inferred from subtitle coverage.
    """
    if (not _hex(expected_base_sha256,64) or not _hex(expected_revision_sha256,64)
            or (record_sha256 is None and record_json is not None)
            or (record_sha256 is not None and (not _hex(record_sha256,64)
                                               or not isinstance(record_json,str)))):
        raise ValueError("Invalid coordinate projection selection")
    if record_sha256 is None:
        result=preview(recipe,draft_sha256,compatibility,original_cues,
                       expected_base_sha256=expected_base_sha256)
    else:
        result=replay(record_json,record_sha256,recipe,draft_sha256,compatibility,original_cues)
    if (result["base_sha256"]!=expected_base_sha256 or
            result["revision_sha256"]!=expected_revision_sha256):
        raise ValueError("Coordinate projection caption selection differs")
    mapping=ClipTimeMap(recipe["source_audio_ms"],recipe["proposal_source_start_ms"],
        recipe["proposal_source_end_ms"]).trim(recipe["trim_start_ms"],recipe["trim_end_ms"])
    captions=[]
    intervals=[]
    previous=0
    for index,row in enumerate(result["cues"]):
        cue=Cue(row["start_ms"],row["end_ms"],row["text"])
        absolute=mapping.to_source(cue.start_ms,cue.end_ms)
        if (row["index"]!=index or cue.start_ms<previous
                or absolute!=(row["source_start_ms"],row["source_end_ms"])
                or mapping.to_local(*absolute)!=(cue.start_ms,cue.end_ms)):
            raise ValueError("Coordinate projection interval differs")
        intervals.append(list(absolute))
        captions.append(cue)
        previous=cue.end_ms
    captions=tuple(captions)
    intervals_digest=_hash(_encode(intervals))
    payload=encode_srt(captions,duration_ms=mapping.duration_ms) if captions else b""
    srt_digest=hashlib.sha256(payload).hexdigest() if captions else None
    if (intervals_digest!=compatibility["cue_intervals_sha256"]
            or result["duration_ms"]!=mapping.duration_ms
            or len(captions)!=compatibility["cue_count"]
            or srt_digest!=result["srt_sha256"] or len(payload)!=result["srt_bytes"]):
        raise ValueError("Coordinate projection output differs")
    manifest={"schema_version":1,"kind":"advisory-coordinate-projection-v1",
        "campaign_id":recipe["campaign_id"],"run_id":recipe["run_id"],
        "lineage_sha256":recipe["lineage_sha256"],"draft_sha256":draft_sha256,
        "compatibility_sha256":recipe["compatibility_sha256"],
        "caption_selection":"original" if record_sha256 is None else "saved_revision",
        "record_sha256":record_sha256,"base_sha256":expected_base_sha256,
        "revision_sha256":expected_revision_sha256,
        "recorded_source_coverage_ms":mapping.source_audio_ms,
        "source_seek_ms":mapping.source_start_ms,"source_end_ms":mapping.source_end_ms,
        "output_duration_ms":mapping.duration_ms,"caption_time_basis":"trim_relative_ms",
        "cue_count":len(captions),"changed_count":result["changed_count"],
        "source_intervals_sha256":intervals_digest,"srt_sha256":srt_digest,"srt_bytes":len(payload),
        "simulated":compatibility["simulated"],
        "all_completed_windows_have_evidence":compatibility["all_completed_windows_have_evidence"],
        "advisory_only":True,"coordinate_arithmetic_checked":True,
        "current_eligibility_checked":False,"runtime_verified":False,"media_duration_verified":False,
        "production_lineage_verified":False,"legacy_insert_authorized":False,
        "candidate_creation_authorized":False,"caption_export_authorized":False,
        "rendering_enabled":False,"publishing_enabled":False}
    raw=_encode(manifest)
    return CoordinateProjection(mapping,captions,raw,_hash(raw))
