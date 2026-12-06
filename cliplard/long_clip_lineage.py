"""Advisory clip-local projection with source-relative lineage; no production writes."""
import re
import time

from .highlights import _review_merged
from .long_transcription import merged_run,_encode,_hash
from .long_attempt_evidence import _read_report
from .transcription import Transcript,Segment,Word


def _project(merged,start,end):
    if (type(start) is not int or type(end) is not int
            or not 0<=start<end<=merged.audio_ms or not 1000<=end-start<=120000):
        raise ValueError("Invalid projection range")
    segments=[]
    for item in merged.segments:
        if item.end_ms<=start or item.start_ms>=end:
            continue
        if item.start_ms<start or item.end_ms>end:
            raise ValueError("Projection cuts a recorded segment")
        segments.append(Segment(item.start_ms-start,item.end_ms-start,item.text,
            tuple(Word(w.start_ms-start,w.end_ms-start,w.text) for w in item.words)))
    if not segments or segments[0].start_ms!=0 or segments[-1].end_ms!=end-start:
        raise ValueError("Projection boundaries do not match recorded segments")
    clip=Transcript(merged.language,end-start,tuple(segments))
    payload=_encode(clip.to_dict())
    if len(payload.encode("utf-8"))>4*1024**2:
        raise ValueError("Projection exceeds legacy payload bound")
    return clip,_hash(payload)


def preview(conn,campaign_id,run_id,*,expected_review_sha256,proposal_sha256,
            min_ms=15000,target_ms=30000,max_ms=60000,keywords=(),limit=5,
            expected_lineage_sha256=None,clock=time.time):
    for value,size in ((campaign_id,32),(run_id,32),(expected_review_sha256,64),(proposal_sha256,64)):
        if not isinstance(value,str) or re.fullmatch(r"[0-9a-f]{%d}"%size,value) is None:
            raise ValueError("Invalid lineage selection")
    if expected_lineage_sha256 is not None and (not isinstance(expected_lineage_sha256,str)
            or re.fullmatch(r"[0-9a-f]{64}",expected_lineage_sha256) is None):
        raise ValueError("Invalid lineage digest")
    snapshot=merged_run(conn,campaign_id,run_id,clock=clock,include_lineage=True)
    review=_review_merged(snapshot,campaign_id,run_id,min_ms=min_ms,max_ms=max_ms,
        target_ms=target_ms,keywords=keywords,limit=limit,expected_review_sha256=expected_review_sha256)
    proposal=next((p for p in review["candidates"] if p["proposal_sha256"]==proposal_sha256),None)
    if proposal is None:
        raise ValueError("Proposal not present in exact review")
    start,end=proposal["start_ms"],proposal["end_ms"]
    clip,digest=_project(snapshot["merged"],start,end)
    identity=snapshot["lineage"]
    manifest={"schema_version":1,"kind":"advisory-clip-projection-v1",
        "campaign_id":campaign_id,"run_id":run_id,"journal_sha256":review["journal_sha256"],
        "review_sha256":review["review_sha256"],"proposal_sha256":proposal_sha256,
        "attempt_evidence_sha256":review["attempt_evidence_sha256"],
        "config_sha256":identity["config_sha256"],"permission_sha256":identity["permission_sha256"],
        "simulated":review["simulated"],"all_completed_windows_have_evidence":review["all_completed_windows_have_evidence"],
        "source_audio_ms":review["audio_ms"],"source_start_ms":start,"source_end_ms":end,
        "clip_audio_ms":clip.audio_ms,"clip_transcript_sha256":digest,
        "segment_count":len(clip.segments),"word_count":sum(len(s.words) for s in clip.segments)}
    # Clip-relative payload is intentionally not returned or stored. Legacy
    # transcript rows describe a source prefix, not a clipped time origin.
    lineage_sha256=_hash(_encode(manifest))
    if expected_lineage_sha256 is not None and expected_lineage_sha256!=lineage_sha256:
        raise ValueError("Clip lineage changed")
    return {**manifest,"lineage_sha256":lineage_sha256,
        "expected_lineage_matched":expected_lineage_sha256 is not None,
        "read_only":True,"runtime_verified":False,"media_duration_verified":False,
        "production_lineage_verified":False,"legacy_insert_authorized":False,
        "candidate_creation_authorized":False,"publishing_enabled":False}


def report(data_dir,campaign_id,run_id,**options):
    return _read_report(data_dir,campaign_id,run_id,preview,**options)
