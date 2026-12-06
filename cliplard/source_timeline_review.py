"""Experimental source-bound composition of narrow native metadata reviews.

Caller owns the verified private snapshot, permission and reservation.
No worker hook, production decode, source acquisition or authority upgrade.
Native frame probes may decode internally. Direct edit, reference, timing and
chunk-layout metadata reconciliation does not establish actual sample bytes,
codec payload semantics, trusted native enumeration or audiovisual content sync.
"""
import hashlib
import json
from pathlib import Path

from .av_timeline import probe_av_headers
from .audio_timeline_stream import probe_stream
from .video_timeline_stream import probe_video_stream
from .mov_edit_review import inspect_mov_edits
from .mov_sample_timing import MAX_SAMPLES,MAX_TICKS
from .mov_chunk_layout import MAX_CHUNKS
from fractions import Fraction
from .eligibility import _fingerprint as _source_fingerprint
from .transcription_runtime_review import _fingerprint as _tool_fingerprint
from .long_execution_receipt import _hex,_integer,MAX_SOURCE_BYTES,MAX_AUDIO_MS
from .media_tools import _tool

SELECTION_FIELDS={"stream_index","sample_rate","channels","time_base_num",
                  "time_base_den","origin_ms","duration_ms"}


def _check_source(snapshot,identity):
    if snapshot.stat().st_size!=identity["source_size_bytes"]:
        raise ValueError("Timeline source snapshot changed")
    digest,size,_=_source_fingerprint(snapshot)
    if (digest,size)!=(identity["source_sha256"],identity["source_size_bytes"]):
        raise ValueError("Timeline source snapshot changed")


def review_source_timeline(ffprobe,snapshot,*,source_identity,duration_ms,
                           expected_review_sha256=None,confirmed=False,cancelled=None):
    if (confirmed is not True or not _integer(duration_ms,1,MAX_AUDIO_MS)
            or type(source_identity) is not dict
            or set(source_identity)!={"source_sha256","source_size_bytes"}
            or not _hex(source_identity["source_sha256"],64)
            or not _integer(source_identity["source_size_bytes"],1,MAX_SOURCE_BYTES)
            or (expected_review_sha256 is not None and not _hex(expected_review_sha256,64))
            or (cancelled is not None and not callable(cancelled))):
        raise ValueError("Explicit verified timeline review required")
    identity=source_identity.copy()
    snapshot=Path(snapshot)
    tool=_tool(ffprobe)
    before=_tool_fingerprint(tool)

    def boundary():
        if cancelled is not None and cancelled():
            raise ValueError("Timeline review cancelled")
        _check_source(snapshot,identity)
        if _tool_fingerprint(tool)!=before:
            raise ValueError("Timeline probe executable changed")
        if cancelled is not None and cancelled():
            raise ValueError("Timeline review cancelled")

    def check_tool(report):
        if report.get("probe_executable")!=before:
            raise ValueError("Timeline probe executable differs")

    result={"schema_version":6,"kind":"source-bound-timeline-review-v6",
        "status":"incomplete","reason":None,"duration_ms":duration_ms,
        **identity,"probe_executable":before,"header_sha256":None,"audio_timeline_sha256":None,
        "video_timeline_sha256":None,"edit_sha256":None,
        "sample_timing_sha256":None,"sample_timing_checked":False,
        "container_preflight_checked":False,"preflight_reconciled":False,
        "direct_local_references_checked":False,"data_references_verified":False,
        "chunk_layout_checked":False,"cross_track_layout_checked":False,
        "chunk_layout_sha256":None,"media_bytes_verified":False,
        "review_sha256":None,"expected_review_matched":False,
        "direct_edits_checked":False,"container_timing_verified":False,
        "declared_intervals_match":False,"audio_metadata_continuity_checked":False,
        "video_metadata_continuity_checked":False,
        "source_boundaries_matched":False,"native_continuity_verified":False,
        "av_sync_verified":False,"runtime_verified":False,"trusted_producer_verified":False,
        "admission_allowed":False,"cache_authorized":False,
        "rendering_enabled":False,"publishing_enabled":False}

    def finish(status,reason):
        boundary()
        return {**result,"status":status,"reason":reason,"source_boundaries_matched":True}

    boundary()
    if snapshot.suffix.lower() not in (".mov",".mp4",".m4v"):
        return finish("unsupported","container_unsupported")
    edits=inspect_mov_edits(snapshot,duration_ms=duration_ms,confirmed=True,
        derive_sample_expectations=True,check_local_references=True,check_chunk_layout=True)
    if edits["status"]!="matched":
        return finish(edits["status"],"mov_preflight_"+str(edits["reason"]))
    if (any(edits.get(flag) is not True for flag in ("container_preflight_checked",
                "direct_edits_checked","sample_timing_checked","direct_local_references_checked",
                "chunk_layout_checked","cross_track_layout_checked"))
            or any(not _hex(edits.get(key),64) for key in
                ("edit_sha256","sample_timing_sha256","chunk_layout_sha256"))):
        raise ValueError("Invalid matched container preflight")
    candidate=edits.get("derived_sample_expectations")
    if (type(candidate) is not dict or set(candidate)!={"soun","vide"}
            or any(type(row) is not dict
                   or set(row)!={"expected_samples","expected_ticks","expected_delta"}
                   or not _integer(row["expected_samples"],1,MAX_SAMPLES)
                   or not _integer(row["expected_ticks"],1,MAX_TICKS)
                   or not _integer(row["expected_delta"],1,2**32-1)
                   or row["expected_samples"]*row["expected_delta"]!=row["expected_ticks"]
                   for row in candidate.values())):
        raise ValueError("Invalid derived sample expectations")
    # Detach pins from the mutable diagnostic object before any native call.
    candidate={handler:row.copy() for handler,row in candidate.items()}
    pins={key:edits[key] for key in ("edit_sha256","sample_timing_sha256","chunk_layout_sha256")}
    tracks=edits.get("tracks")
    if (type(tracks) is not list or len(tracks)!=2
            or any(type(row) is not dict or row.get("handler") not in ("soun","vide")
                   or row.get("edit") not in ("absent","identity")
                   or not _integer(row.get("track_id"),1,10**9)
                   or not _integer(row.get("media_timescale"),1,10**9)
                   or not _integer(row.get("media_duration"),1,2**53-1)
                   for row in tracks)):
        raise ValueError("Invalid matched direct edit tracks")
    by_handler={row["handler"]:row for row in tracks}
    if set(by_handler)!={"soun","vide"} or any(
            Fraction(row["media_duration"],row["media_timescale"])!=Fraction(duration_ms,1000)
            for row in tracks):
        raise ValueError("Invalid matched direct edit timing")
    if any(candidate[handler]["expected_ticks"]!=row["media_duration"]
           for handler,row in by_handler.items()):
        raise ValueError("Invalid derived media timing")
    result["container_preflight_checked"]=True
    boundary()
    header=probe_av_headers(tool,snapshot,duration_ms=duration_ms,confirmed=True,cancelled=cancelled)
    check_tool(header)
    if header["status"]!="matched":
        return finish(header["status"],"av_header_"+str(header["reason"]))
    selection=header["audio_frame_selection"]
    if (type(selection) is not dict or set(selection)!=SELECTION_FIELDS
            or selection["duration_ms"]!=duration_ms or selection["origin_ms"]!=0
            or selection["stream_index"]!=header["audio_index"]
            or header["declared_intervals_match"] is not True
            or not _hex(header["header_sha256"],64)):
        raise ValueError("Invalid matched A/V header review")
    # Explicit track IDs must agree with the independently parsed tkhd IDs.
    if (header.get("audio_track_id")!=by_handler["soun"]["track_id"]
            or header.get("video_track_id")!=by_handler["vide"]["track_id"]):
        return finish("mismatch","mov_native_track_id_changed")
    if (Fraction(selection["time_base_num"],selection["time_base_den"])!=
            Fraction(1,by_handler["soun"]["media_timescale"])
            or header.get("video_time_base")!=[1,by_handler["vide"]["media_timescale"]]):
        return finish("mismatch","mov_header_media_grid_changed")
    if (selection["sample_rate"]!=by_handler["soun"]["media_timescale"]
            or candidate["soun"]["expected_delta"]!=1):
        return finish("mismatch","preflight_audio_grid_changed")
    result.update(header_sha256=header["header_sha256"],declared_intervals_match=True)
    boundary()
    audio=probe_stream(tool,snapshot,stream_index=selection["stream_index"],
        origin_ms=0,duration_ms=duration_ms,confirmed=True,cancelled=cancelled)
    check_tool(audio)
    if audio["status"]!="matched":
        return finish(audio["status"],"audio_timeline_"+str(audio["reason"]))
    timeline=audio["timeline"]
    if (type(timeline) is not dict or any(timeline.get(k)!=v for k,v in selection.items())
            or timeline.get("metadata_continuity_checked") is not True
            or not _hex(timeline.get("timeline_sha256"),64)
            or not _integer(timeline.get("covered_samples"),1,MAX_SAMPLES)
            or timeline.get("expected_samples")!=timeline.get("covered_samples")
            or timeline.get("covered_samples")!=duration_ms*selection["sample_rate"]//1000):
        return finish("mismatch","audio_header_selection_changed")
    boundary()
    video=probe_video_stream(tool,snapshot,stream_index=header["video_index"],
        duration_ms=duration_ms,confirmed=True,cancelled=cancelled)
    check_tool(video)
    if video["status"]!="matched":
        return finish(video["status"],"video_timeline_"+str(video["reason"]))
    visual=video["timeline"]
    if (type(visual) is not dict or visual.get("stream_index")!=header["video_index"]
            or visual.get("origin_ms")!=0 or visual.get("duration_ms")!=duration_ms
            or visual.get("metadata_continuity_checked") is not True
            or not _hex(visual.get("timeline_sha256"),64)
            or not all(_integer(visual.get(k),1,2**53-1) for k in
                ("time_base_num","time_base_den","covered_ticks","expected_ticks",
                 "checked_frames","expected_frames","frame_period_ticks"))
            or [visual["time_base_num"],visual["time_base_den"]]!=header["video_time_base"]
            or visual["covered_ticks"]!=visual["expected_ticks"]
            or visual["checked_frames"]!=visual["expected_frames"]
            or visual["checked_frames"]*visual["frame_period_ticks"]!=visual["covered_ticks"]
            or Fraction(visual["covered_ticks"]*visual["time_base_num"],visual["time_base_den"])
                !=Fraction(duration_ms,1000)):
        return finish("mismatch","video_header_selection_changed")
    boundary()
    final=probe_av_headers(tool,snapshot,duration_ms=duration_ms,
        expected_header_sha256=header["header_sha256"],confirmed=True,cancelled=cancelled)
    check_tool(final)
    if (final["status"]!="matched" or final.get("expected_header_matched") is not True
            or final.get("header_sha256")!=header["header_sha256"]
            or final.get("audio_frame_selection")!=selection
            or final.get("video_index")!=header["video_index"]
            or final.get("audio_track_id")!=header["audio_track_id"]
            or final.get("video_track_id")!=header["video_track_id"]
            or final.get("video_time_base")!=header["video_time_base"]):
        return finish("mismatch","av_header_changed")
    # MOV PCM samples are individual source samples, not decoder frame
    # records. Video samples are the checked progressive presentation frames.
    audio_delta,remainder=divmod(by_handler["soun"]["media_timescale"],selection["sample_rate"])
    if remainder or not _integer(audio_delta,1,2**32-1):
        return finish("unsupported","sample_audio_grid_unsupported")
    expectations={
        "soun":{"expected_samples":timeline["covered_samples"],
                "expected_ticks":timeline["covered_samples"]*audio_delta,
                "expected_delta":audio_delta},
        "vide":{"expected_samples":visual["checked_frames"],
                "expected_ticks":visual["covered_ticks"],
                "expected_delta":visual["frame_period_ticks"]}}
    if any(not _integer(row["expected_samples"],1,MAX_SAMPLES)
           or not _integer(row["expected_ticks"],1,MAX_TICKS)
           or not _integer(row["expected_delta"],1,2**32-1)
           or row["expected_ticks"]!=by_handler[handler]["media_duration"]
           or row["expected_samples"]*row["expected_delta"]!=row["expected_ticks"]
           for handler,row in expectations.items()):
        return finish("mismatch","sample_native_coverage_changed")
    if expectations!=candidate:
        return finish("mismatch","preflight_native_coverage_changed")
    boundary()
    final_edits=inspect_mov_edits(snapshot,duration_ms=duration_ms,confirmed=True,
        expected_edit_sha256=pins["edit_sha256"],sample_expectations=expectations,
        expected_sample_sha256=pins["sample_timing_sha256"],
        expected_layout_sha256=pins["chunk_layout_sha256"],
        check_local_references=True,check_chunk_layout=True)
    if final_edits["status"]!="matched":
        if final_edits.get("reason")=="edit_fingerprint_changed":
            return finish("mismatch","mov_edits_changed")
        return finish(final_edits["status"],"mov_sample_"+str(final_edits["reason"]))
    if (final_edits.get("expected_edit_matched") is not True
            or final_edits.get("direct_edits_checked") is not True
            or final_edits.get("edit_sha256")!=edits["edit_sha256"]
            or final_edits.get("tracks")!=tracks):
        return finish("mismatch","mov_edits_changed")
    sample_tracks=final_edits.get("sample_tracks")
    if (final_edits.get("sample_timing_checked") is not True
            or not _hex(final_edits.get("sample_timing_sha256"),64)
            or type(sample_tracks) is not list or len(sample_tracks)!=2
            or any(type(row) is not dict or row.get("handler") not in expectations
                   for row in sample_tracks)):
        return finish("mismatch","sample_timing_evidence_missing")
    sample_by_handler={row["handler"]:row for row in sample_tracks}
    if set(sample_by_handler)!=set(expectations) or any(
            row.get("track_id")!=by_handler[handler]["track_id"]
            or row.get("sample_count")!=expectations[handler]["expected_samples"]
            or row.get("duration_ticks")!=expectations[handler]["expected_ticks"]
            or row.get("sample_delta")!=expectations[handler]["expected_delta"]
            or row.get("composition_offsets_absent") is not True
            or not _hex(row.get("stts_sha256"),64)
            for handler,row in sample_by_handler.items()):
        return finish("mismatch","sample_timing_evidence_changed")
    if (final_edits.get("direct_local_references_checked") is not True
            or any(row.get("direct_local_reference_checked") is not True
                   or not _hex(row.get("reference_sha256"),64)
                   for row in sample_by_handler.values())):
        return finish("mismatch","local_reference_evidence_missing")
    layout_tracks=final_edits.get("layout_tracks")
    if (final_edits.get("chunk_layout_checked") is not True
            or final_edits.get("cross_track_layout_checked") is not True
            or not _hex(final_edits.get("chunk_layout_sha256"),64)
            or type(layout_tracks) is not list or len(layout_tracks)!=2
            or any(type(row) is not dict or row.get("handler") not in expectations
                   for row in layout_tracks)):
        return finish("mismatch","chunk_layout_evidence_missing")
    layout_by_handler={row["handler"]:row for row in layout_tracks}
    if (set(layout_by_handler)!=set(expectations) or any(
            not _integer(row.get("track_id"),1,10**9)
            or row["track_id"]!=by_handler[handler]["track_id"]
            or not _integer(row.get("sample_count"),1,MAX_SAMPLES)
            or row["sample_count"]!=expectations[handler]["expected_samples"]
            or not _integer(row.get("checked_chunks"),1,MAX_CHUNKS)
            or row["checked_chunks"]>row["sample_count"]
            or not _integer(row.get("covered_bytes"),row["sample_count"],identity["source_size_bytes"])
            or not _hex(row.get("layout_sha256"),64)
            for handler,row in layout_by_handler.items())):
        return finish("mismatch","chunk_layout_evidence_changed")
    if (layout_by_handler["soun"]["covered_bytes"]!=2*expectations["soun"]["expected_samples"]
            or sum(row["covered_bytes"] for row in layout_tracks)>identity["source_size_bytes"]):
        return finish("mismatch","chunk_layout_byte_coverage_changed")
    if (final_edits.get("expected_sample_matched") is not True
            or final_edits.get("expected_layout_matched") is not True
            or any(final_edits.get(key)!=value for key,value in pins.items())):
        return finish("mismatch","preflight_fingerprint_changed")
    result.update(edit_sha256=pins["edit_sha256"],direct_edits_checked=True,
                  preflight_reconciled=True,
                  direct_local_references_checked=True,chunk_layout_checked=True,
                  cross_track_layout_checked=True,chunk_layout_sha256=final_edits["chunk_layout_sha256"],
                  sample_timing_sha256=final_edits["sample_timing_sha256"],
                  sample_timing_checked=True,
                  audio_timeline_sha256=timeline["timeline_sha256"],
                  audio_metadata_continuity_checked=True,
                  video_timeline_sha256=visual["timeline_sha256"],
                  video_metadata_continuity_checked=True)
    bound={"schema_version":6,"kind":result["kind"],**identity,
        "chunk_layout_sha256":final_edits["chunk_layout_sha256"],
        "sample_timing_sha256":final_edits["sample_timing_sha256"],
        "edit_sha256":pins["edit_sha256"],
        "duration_ms":duration_ms,"probe_executable":before,
        "header_sha256":header["header_sha256"],"audio_timeline_sha256":timeline["timeline_sha256"],
        "video_timeline_sha256":visual["timeline_sha256"]}
    result["review_sha256"]=hashlib.sha256(json.dumps(bound,sort_keys=True,separators=(",",":"),
        ensure_ascii=True,allow_nan=False).encode("ascii")).hexdigest()
    if expected_review_sha256 is not None:
        if result["review_sha256"]!=expected_review_sha256:
            return finish("mismatch","review_fingerprint_changed")
        result["expected_review_matched"]=True
    return finish("matched",None)
