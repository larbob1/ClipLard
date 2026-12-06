"""Bounded exact constant-cadence review of supplied video frame metadata.

Only progressive I/P presentation records with explicit frame durations are
supported. No decoder, file access, frame pixels, edit-list interpretation,
or worker hook. A matching report is not native continuity or A/V sync proof.
"""
from fractions import Fraction
import hashlib

from .audio_timeline import _encode,MAX_TICK
from .long_execution_receipt import MAX_AUDIO_MS,_integer,_hex

MAX_FRAMES=500000
FIELDS={"stream_index","pts","duration","pict_type","interlaced_frame","repeat_pict"}


def review_video_frames(frames,*,stream_index,time_base_num,time_base_den,
                        rate_num,rate_den,duration_ms,expected_timeline_sha256=None):
    """Review ordered supplied PTS and duration against an independent CFR grid.

    Both the frame period and the full expected duration must be exactly
    representable in stream ticks; zero origin is mandatory. No inference
    from adjacent PTS, rounding, sorting, or gap filling is performed.
    """
    if (not _integer(stream_index,0,31) or not _integer(time_base_num,1,10**9)
            or not _integer(time_base_den,1,10**9) or not _integer(rate_num,1,10**6)
            or not _integer(rate_den,1,10**6) or not _integer(duration_ms,1,MAX_AUDIO_MS)
            or (expected_timeline_sha256 is not None and not _hex(expected_timeline_sha256,64))):
        raise ValueError("Invalid video timeline selection")
    selection={"schema_version":1,"kind":"supplied-cfr-video-frame-timeline-v1",
        "stream_index":stream_index,"time_base_num":time_base_num,"time_base_den":time_base_den,
        "rate_num":rate_num,"rate_den":rate_den,"origin_ms":0,"duration_ms":duration_ms}
    result={**selection,"status":"unsupported","reason":None,"checked_frames":0,
        "expected_frames":None,"covered_ticks":0,"expected_ticks":None,"frame_period_ticks":None,
        "timeline_sha256":None,"expected_timeline_matched":False,"metadata_continuity_checked":False,
        "native_continuity_verified":False,"av_sync_verified":False,"runtime_verified":False,
        "trusted_producer_verified":False,"admission_allowed":False,"cache_authorized":False,
        "rendering_enabled":False,"publishing_enabled":False}

    def stop(status,reason):
        return {**result,"status":status,"reason":reason}

    rate=Fraction(rate_num,rate_den)
    if not 1<=rate<=120:
        return stop("unsupported","frame_rate_unsupported")
    period=Fraction(time_base_den*rate_den,time_base_num*rate_num)
    endpoint=Fraction(duration_ms*time_base_den,1000*time_base_num)
    if period.denominator!=1 or endpoint.denominator!=1 or endpoint%period:
        return stop("unsupported","inexact_frame_grid_or_endpoint")
    period,endpoint=int(period),int(endpoint)
    if not 1<=period<=endpoint<=MAX_TICK:
        return stop("unsupported","frame_grid_out_of_bounds")
    count=endpoint//period
    result.update(expected_frames=count,expected_ticks=endpoint,frame_period_ticks=period)
    if count>MAX_FRAMES:
        return stop("incomplete","frame_budget_exceeded")
    digest=hashlib.sha256(_encode(selection)+b"\n")
    previous=None
    for frame in frames:
        if result["checked_frames"]>=MAX_FRAMES:
            return stop("incomplete","frame_budget_exceeded")
        if type(frame) is not dict or set(frame)!=FIELDS:
            return stop("invalid","malformed_frame")
        if type(frame["stream_index"]) is not int or frame["stream_index"]!=stream_index:
            return stop("invalid","selected_stream_changed")
        pts,length=frame["pts"],frame["duration"]
        if pts is None or length is None:
            return stop("invalid","missing_timestamp_or_duration")
        if not _integer(pts,0,MAX_TICK) or not _integer(length,1,MAX_TICK):
            return stop("invalid","invalid_timestamp_or_duration")
        if (type(frame["pict_type"]) is not str or frame["pict_type"] not in ("I","P")
                or type(frame["interlaced_frame"]) is not int or frame["interlaced_frame"]!=0
                or type(frame["repeat_pict"]) is not int or frame["repeat_pict"]!=0):
            return stop("unsupported","frame_presentation_unsupported")
        wanted=result["covered_ticks"]
        if pts!=wanted:
            if previous is None:
                return stop("mismatch","origin_mismatch")
            if pts==previous:
                return stop("mismatch","duplicate_timestamp")
            if pts<previous:
                return stop("mismatch","out_of_order_timestamp")
            return stop("mismatch","timestamp_gap" if pts>wanted else "timestamp_overlap")
        if length!=period:
            return stop("mismatch","frame_duration_differs")
        if wanted+length>endpoint:
            return stop("mismatch","excess_frame_coverage")
        digest.update(_encode([pts,length,frame["pict_type"]])+b"\n")
        result["checked_frames"]+=1
        result["covered_ticks"]+=length
        previous=pts
    if result["covered_ticks"]!=endpoint or result["checked_frames"]!=count:
        return stop("mismatch","incomplete_frame_coverage")
    result.update(timeline_sha256=digest.hexdigest(),metadata_continuity_checked=True)
    if expected_timeline_sha256 is not None:
        if result["timeline_sha256"]!=expected_timeline_sha256:
            return stop("mismatch","timeline_fingerprint_changed")
        result["expected_timeline_matched"]=True
    return stop("matched",None)
