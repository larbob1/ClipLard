"""Narrow independent A/V stream-header timing review, not sync attestation.

Exact rational comparisons only. Equal declared endpoints are necessary for
the current zero-origin sequential PCM strategy but do not prove content
synchronization, edit-list semantics, video frame continuity or native decode.
No worker integration or processing authorization.
"""
from fractions import Fraction
import hashlib
import json
import re

from .audio_timeline_probe import _document,_Rejected,_stream_selection
from .long_execution_receipt import MAX_AUDIO_MS,_integer,_hex
from .media_tools import _tool,_input,_run
from .transcription_runtime_review import _fingerprint

MAX_HEADER_BYTES=65536
ENTRIES=("format=start_time,duration:format_tags="
         ":stream=index,id,codec_name,codec_type,time_base,start_pts,duration_ts,sample_rate,channels"
         ":stream_disposition=attached_pic:stream_side_data:stream_tags=")
STREAM_FIELDS={"index","id","codec_name","codec_type","time_base","start_pts","duration_ts","sample_rate","channels","disposition"}


def _seconds(value):
    if type(value) is not str or not re.fullmatch(r"-?[0-9]{1,9}(?:\.[0-9]{1,9})?",value):
        raise _Rejected("unsupported","container_timing_unconfirmed")
    return Fraction(value)


def _interval(stream):
    base=stream.get("time_base")
    if type(base) is not str or not re.fullmatch(r"[1-9][0-9]{0,9}/[1-9][0-9]{0,9}",base):
        raise _Rejected("unsupported","stream_time_base_unsupported")
    n,d=map(int,base.split("/"))
    start,duration=stream.get("start_pts"),stream.get("duration_ts")
    if (max(n,d)>10**9 or not _integer(start,-(2**53-1),2**53-1)
            or not _integer(duration,1,2**53-1)):
        raise _Rejected("unsupported","stream_timing_unconfirmed")
    origin=Fraction(start*n,d)
    length=Fraction(duration*n,d)
    if abs(origin)>Fraction(MAX_AUDIO_MS,1000) or length>Fraction(MAX_AUDIO_MS,1000):
        raise _Rejected("unsupported","stream_timing_out_of_bounds")
    return origin,origin+length


def _ratio(value):
    return [value.numerator,value.denominator]


def review_av_headers(payload,*,duration_ms,expected_header_sha256=None):
    if (not _integer(duration_ms,1,MAX_AUDIO_MS) or
            (expected_header_sha256 is not None and not _hex(expected_header_sha256,64))):
        raise ValueError("Invalid A/V timeline selection")
    result={"schema_version":1,"kind":"av-header-timeline-review-v1",
        "status":"invalid","reason":"malformed_probe","audio_index":None,"video_index":None,"audio_track_id":None,"video_track_id":None,
        "audio_start_seconds":None,"video_start_seconds":None,"audio_end_seconds":None,
        "video_end_seconds":None,"audio_start_delta_seconds":None,"audio_end_delta_seconds":None,
        "header_sha256":None,"expected_header_matched":False,"audio_frame_selection":None,"video_time_base":None,
        "declared_intervals_match":False,"native_continuity_verified":False,"av_sync_verified":False,
        "runtime_verified":False,"trusted_producer_verified":False,"admission_allowed":False,
        "cache_authorized":False,"rendering_enabled":False,"publishing_enabled":False}
    def stop(status,reason):
        return {**result,"status":status,"reason":reason}
    if type(payload) is not bytes or len(payload)>MAX_HEADER_BYTES:
        return stop("incomplete","header_capture_budget")
    try:
        data=_document(payload,{"streams","format"})
        streams,container=data["streams"],data["format"]
        if (type(streams) is not list or not 1<=len(streams)<=32
                or type(container) is not dict or set(container)!={"start_time","duration"}):
            return result
        indices=set()
        track_ids=set()
        for stream in streams:
            if type(stream) is not dict or not _integer(stream.get("index"),0,31):
                return result
            if stream["index"] in indices:
                return stop("invalid","duplicate_stream_index")
            indices.add(stream["index"])
            raw_id=stream.get("id")
            if type(raw_id) is not str or not re.fullmatch(r"0x[0-9a-fA-F]{1,8}",raw_id):
                return stop("unsupported","native_track_id_unconfirmed")
            track_id=int(raw_id,16)
            if not 1<=track_id<=10**9:
                return stop("unsupported","native_track_id_unconfirmed")
            if track_id in track_ids:
                return stop("invalid","duplicate_native_track_id")
            track_ids.add(track_id)
            if "side_data_list" in stream:
                return stop("unsupported","stream_side_data_unsupported")
            if set(stream)-STREAM_FIELDS:
                return stop("unsupported","unreviewed_stream_fields")
            disposition=stream.get("disposition")
            if (type(disposition) is not dict or set(disposition)!={"attached_pic"}
                    or not _integer(disposition["attached_pic"],0,1)):
                return stop("unsupported","stream_disposition_unconfirmed")
            if disposition["attached_pic"]:
                return stop("unsupported","attached_picture_unsupported")
        audio=[s for s in streams if s.get("codec_type")=="audio"]
        video=[s for s in streams if s.get("codec_type")=="video"]
        if len(audio)!=1 or len(video)!=1 or len(streams)!=2:
            return stop("unsupported","ambiguous_or_extra_streams")
        a,v=audio[0],video[0]
        if v.get("codec_name")!="mpeg4":
            return stop("unsupported","video_codec_unsupported")
        if set(v)&{"sample_rate","channels"}:
            return stop("invalid","video_stream_format_invalid")
        a0,a1=_interval(a)
        v0,v1=_interval(v)
        result.update(audio_index=a["index"],video_index=v["index"],
            audio_track_id=int(a["id"],16),video_track_id=int(v["id"],16),
            audio_start_seconds=_ratio(a0),video_start_seconds=_ratio(v0),
            audio_end_seconds=_ratio(a1),video_end_seconds=_ratio(v1),
            audio_start_delta_seconds=_ratio(a0-v0),audio_end_delta_seconds=_ratio(a1-v1))
        if a0!=v0:
            return stop("mismatch","audio_starts_late" if a0>v0 else "audio_starts_early")
        if a1!=v1:
            return stop("mismatch","audio_ends_late" if a1>v1 else "audio_ends_early")
        if a0!=0:
            return stop("unsupported","nonzero_common_origin")
        wanted=Fraction(duration_ms,1000)
        if v1!=wanted:
            return stop("mismatch","selected_duration_mismatch")
        if _seconds(container["start_time"])!=0 or _seconds(container["duration"])!=wanted:
            return stop("mismatch","container_interval_mismatch")
        selected={key:value for key,value in a.items() if key not in ("disposition","id")}
        selection=_stream_selection([selected],a["index"],0,duration_ms)
        identity={"kind":result["kind"],"duration_ms":duration_ms,
            "streams":sorted(streams,key=lambda row:row["index"]),
            "format":{"start":_ratio(Fraction(0)),"duration":_ratio(wanted)}}
        digest=hashlib.sha256(json.dumps(identity,sort_keys=True,separators=(",",":"),
            ensure_ascii=True,allow_nan=False).encode("ascii")).hexdigest()
        result.update(header_sha256=digest,declared_intervals_match=True)
        if expected_header_sha256 is not None and digest!=expected_header_sha256:
            return stop("mismatch","header_fingerprint_changed")
        base=Fraction(v["time_base"])
        result.update(audio_frame_selection=selection,video_time_base=_ratio(base),
                      expected_header_matched=expected_header_sha256 is not None)
        return stop("matched",None)
    except _Rejected as exc:
        return stop(exc.status,exc.reason)
    except (ValueError,TypeError,UnicodeError,RecursionError,OverflowError,ZeroDivisionError):
        return result


def probe_av_headers(ffprobe,snapshot,*,duration_ms,expected_header_sha256=None,
                     confirmed=False,cancelled=None):
    """Fixed bounded all-stream header capture; verified input is a prerequisite."""
    if (confirmed is not True or not _integer(duration_ms,1,MAX_AUDIO_MS)
            or (expected_header_sha256 is not None and not _hex(expected_header_sha256,64))):
        raise ValueError("Explicit A/V header review required")
    tool=_tool(ffprobe)
    before=_fingerprint(tool)
    payload=_run([tool,"-v","error",*_input(snapshot),"-show_format","-show_streams",
        "-show_entries",ENTRIES,"-of","json"],30,MAX_HEADER_BYTES,cancelled=cancelled)
    if _fingerprint(tool)!=before:
        raise ValueError("A/V probe executable changed")
    if cancelled is not None and cancelled():
        raise ValueError("A/V probe cancelled")
    return {**review_av_headers(payload,duration_ms=duration_ms,expected_header_sha256=expected_header_sha256),
            "probe_executable":before}
