"""Bounded exact-grid review of supplied audio frame timing metadata.

No decoder, subprocess, file access or worker hook. A future trusted adapter
must establish stream selection, complete frame enumeration, timestamps,
codec delay/discard semantics and video-relative origin independently.
Passing supplied metadata is not native continuity or A/V sync attestation.
"""
import hashlib
import json

from .long_execution_receipt import MAX_AUDIO_MS,_integer,_hex

RATES=(16000,44100,48000)
MAX_FRAMES=500000
MAX_TICK=2**53-1
FIELDS={"stream_index","pts","nb_samples","sample_rate","channels"}


def _encode(value):
    return json.dumps(value,sort_keys=True,separators=(",",":"),ensure_ascii=True,
                      allow_nan=False).encode("ascii")


def review_frames(frames,*,stream_index,sample_rate,channels,time_base_num,
                  time_base_den,origin_ms,duration_ms,expected_timeline_sha256=None):
    """Review a narrow mono PCM-compatible exact timestamp grid.

    Origin is independently supplied, in container-relative milliseconds,
    not inferred from the first observed frame. The entire expected audio
    interval must be represented by contiguous decoded sample counts.
    A coarser time base or fractional endpoint is explicitly unsupported.
    Only bounded aggregates/digests are returned; input rows are not retained.
    """
    if (not _integer(stream_index,0,31) or not _integer(sample_rate,1,192000)
            or not _integer(channels,1,32) or not _integer(time_base_num,1,10**9)
            or not _integer(time_base_den,1,10**9) or not _integer(origin_ms,0,MAX_AUDIO_MS)
            or not _integer(duration_ms,1,MAX_AUDIO_MS)
            or origin_ms+duration_ms>MAX_AUDIO_MS
            or (expected_timeline_sha256 is not None and not _hex(expected_timeline_sha256,64))):
        raise ValueError("Invalid audio timeline selection")
    selection={"schema_version":1,"kind":"supplied-audio-frame-timeline-v1",
        "stream_index":stream_index,"sample_rate":sample_rate,"channels":channels,
        "time_base_num":time_base_num,"time_base_den":time_base_den,
        "origin_ms":origin_ms,"duration_ms":duration_ms}
    result={**selection,"status":"unsupported","reason":None,"checked_frames":0,
        "covered_samples":0,"expected_samples":None,"timeline_sha256":None,
        "expected_timeline_matched":False,"metadata_continuity_checked":False,
        "native_continuity_verified":False,"av_sync_verified":False,
        "runtime_verified":False,"trusted_producer_verified":False,
        "admission_allowed":False,"cache_authorized":False,
        "rendering_enabled":False,"publishing_enabled":False}
    def stop(status,reason):
        return {**result,"status":status,"reason":reason}
    if sample_rate not in RATES or channels!=1:
        return stop("unsupported","sample_format_unsupported")
    if (duration_ms*sample_rate)%1000 or (origin_ms*sample_rate)%1000:
        return stop("unsupported","fractional_sample_boundary")
    # Require a grid capable of representing every individual source sample.
    # No rounding or tolerance can silently hide a small gap or overlap.
    divisor=time_base_num*sample_rate
    if time_base_den%divisor:
        return stop("unsupported","coarse_or_incompatible_time_base")
    ticks_per_sample=time_base_den//divisor
    origin_samples=origin_ms*sample_rate//1000
    expected=duration_ms*sample_rate//1000
    result["expected_samples"]=expected
    digest=hashlib.sha256(_encode(selection)+b"\n")
    for frame in frames:
        if result["checked_frames"]>=MAX_FRAMES:
            return stop("incomplete","frame_budget_exceeded")
        if type(frame) is not dict or set(frame)!=FIELDS:
            return stop("invalid","malformed_frame")
        if (type(frame["stream_index"]) is not int or frame["stream_index"]!=stream_index
                or type(frame["sample_rate"]) is not int or frame["sample_rate"]!=sample_rate
                or type(frame["channels"]) is not int or frame["channels"]!=channels):
            return stop("invalid","frame_format_changed")
        pts=frame["pts"]
        count=frame["nb_samples"]
        if pts is None:
            return stop("invalid","missing_timestamp")
        if not _integer(pts,0,MAX_TICK) or not _integer(count,1,sample_rate*2):
            return stop("invalid","invalid_timestamp_or_sample_count")
        wanted=(origin_samples+result["covered_samples"])*ticks_per_sample
        if pts!=wanted:
            if result["checked_frames"]==0:
                return stop("mismatch","origin_mismatch")
            return stop("mismatch","timestamp_gap" if pts>wanted else "timestamp_overlap")
        if result["covered_samples"]+count>expected:
            return stop("mismatch","excess_samples")
        digest.update(_encode([pts,count])+b"\n")
        result["checked_frames"]+=1
        result["covered_samples"]+=count
    if result["covered_samples"]!=expected:
        return stop("mismatch","incomplete_sample_coverage")
    result["timeline_sha256"]=digest.hexdigest()
    result["metadata_continuity_checked"]=True
    if expected_timeline_sha256 is not None:
        if result["timeline_sha256"]!=expected_timeline_sha256:
            return stop("mismatch","timeline_fingerprint_changed")
        result["expected_timeline_matched"]=True
    return {**result,"status":"matched","reason":None}
