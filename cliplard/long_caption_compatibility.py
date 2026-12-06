"""Read-only advisory caption/trim compatibility; no text or media export."""
import re
import time

from .captions import build_cues,build_emphasis_cues,encode_srt
from .clip_time_map import ClipTimeMap
from .long_attempt_evidence import _read_report
from .long_clip_lineage import _validate_selection,_projection_snapshot
from .long_transcription import merged_run,_encode,_hash


def preview(conn,campaign_id,run_id,*,expected_review_sha256,proposal_sha256,
            expected_lineage_sha256,trim_start_ms,trim_end_ms,mode="segments",
            min_ms=15000,target_ms=30000,max_ms=60000,keywords=(),limit=5,
            expected_compatibility_sha256=None,clock=time.time):
    """Revalidate exact lineage and derive a bounded, text-free caption report."""
    if expected_lineage_sha256 is None:
        raise ValueError("Exact lineage fingerprint required")
    _validate_selection(campaign_id,run_id,expected_review_sha256,proposal_sha256,expected_lineage_sha256)
    if (type(trim_start_ms) is not int or type(trim_end_ms) is not int
            or not 0<=trim_start_ms<=trim_end_ms-1000<=119000
            or mode not in ("segments","words","emphasis")
            or (expected_compatibility_sha256 is not None and
                (not isinstance(expected_compatibility_sha256,str) or
                 re.fullmatch(r"[0-9a-f]{64}",expected_compatibility_sha256) is None))):
        raise ValueError("Invalid advisory caption selection")
    snapshot=merged_run(conn,campaign_id,run_id,clock=clock,include_lineage=True)
    result,_=_compatibility_snapshot(snapshot,campaign_id,run_id,
        expected_review_sha256=expected_review_sha256,proposal_sha256=proposal_sha256,
        expected_lineage_sha256=expected_lineage_sha256,trim_start_ms=trim_start_ms,trim_end_ms=trim_end_ms,
        mode=mode,min_ms=min_ms,target_ms=target_ms,max_ms=max_ms,keywords=keywords,limit=limit,
        expected_compatibility_sha256=expected_compatibility_sha256)
    return result


def _compatibility_snapshot(snapshot,campaign_id,run_id,**options):
    """Metadata-only compatibility; never expose cues through existing callers."""
    result,lineage,_=_compatibility_cues_snapshot(snapshot,campaign_id,run_id,**options)
    return result,lineage


def _compatibility_cues_snapshot(snapshot,campaign_id,run_id,*,expected_review_sha256,proposal_sha256,
                            expected_lineage_sha256,trim_start_ms,trim_end_ms,mode,
                            min_ms,target_ms,max_ms,keywords,limit,expected_compatibility_sha256):
    """Internal shared reconstruction of exact compatibility and original cues."""
    lineage,clip=_projection_snapshot(snapshot,campaign_id,run_id,
        expected_review_sha256=expected_review_sha256,proposal_sha256=proposal_sha256,
        expected_lineage_sha256=expected_lineage_sha256,min_ms=min_ms,target_ms=target_ms,
        max_ms=max_ms,keywords=keywords,limit=limit)
    mapping=ClipTimeMap(lineage["source_audio_ms"],lineage["source_start_ms"],lineage["source_end_ms"])
    trim=mapping.trim(trim_start_ms,trim_end_ms)
    if mode=="emphasis":
        cues=build_emphasis_cues(clip,trim_start_ms,trim_end_ms)
    else:
        cues=build_cues(clip,trim_start_ms,trim_end_ms,mode=mode)
    if len(cues)>10000:
        raise ValueError("Advisory caption cue count exceeds bound")
    previous=0
    covered=0
    intervals=[]
    for cue in cues:
        if cue.start_ms<previous:
            raise ValueError("Overlapping advisory captions")
        source_start,source_end=trim.to_source(cue.start_ms,cue.end_ms)
        intervals.append([source_start,source_end])
        covered+=cue.end_ms-cue.start_ms
        previous=cue.end_ms
    # encode_srt validates output bounds and neutralizes markup; never return
    # bytes or write a file. Empty captions are a valid advisory observation.
    payload=encode_srt(cues,duration_ms=trim.duration_ms) if cues else b""
    import hashlib
    identity={"schema_version":1,"kind":"advisory-caption-trim-v1",
        "campaign_id":campaign_id,"run_id":run_id,"review_sha256":expected_review_sha256,
        "proposal_sha256":proposal_sha256,"lineage_sha256":expected_lineage_sha256,
        "clip_transcript_sha256":lineage["clip_transcript_sha256"],
        "simulated":lineage["simulated"],"all_completed_windows_have_evidence":lineage["all_completed_windows_have_evidence"],
        "source_audio_ms":mapping.source_audio_ms,"proposal_source_start_ms":mapping.source_start_ms,
        "proposal_source_end_ms":mapping.source_end_ms,"trim_start_ms":trim_start_ms,"trim_end_ms":trim_end_ms,
        "source_start_ms":trim.source_start_ms,"source_end_ms":trim.source_end_ms,
        "duration_ms":trim.duration_ms,"mode":mode,"cue_count":len(cues),"cue_coverage_ms":covered,
        "cue_intervals_sha256":_hash(_encode(intervals)),"srt_sha256":hashlib.sha256(payload).hexdigest() if cues else None,
        "srt_bytes":len(payload)}
    digest=_hash(_encode(identity))
    if expected_compatibility_sha256 is not None and digest!=expected_compatibility_sha256:
        raise ValueError("Advisory caption compatibility changed")
    return {**identity,"compatibility_sha256":digest,"expected_compatibility_matched":expected_compatibility_sha256 is not None,
        "read_only":True,"advisory_only":True,"caption_timing_checked":True,"srt_compatible":bool(cues),
        "runtime_verified":False,"media_duration_verified":False,"editing_authorized":False,
        "caption_export_authorized":False,"candidate_creation_authorized":False,
        "rendering_enabled":False,"publishing_enabled":False},lineage,cues


def report(data_dir,campaign_id,run_id,**options):
    return _read_report(data_dir,campaign_id,run_id,preview,**options)
