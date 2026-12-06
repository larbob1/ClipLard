"""Bounded native CFR video metadata diagnostic, not production execution.

The caller owns a verified private snapshot and explicit permission. Declared
cadence and enumerated frame timestamps are not proof of native decoding,
video pixel fidelity, edit-list semantics, or audiovisual content sync.
"""
from contextlib import closing
from fractions import Fraction
import re

from .audio_timeline_probe import _document,_Rejected
from .audio_timeline_stream import _lines,MAX_STREAM_BYTES,MAX_HEADER_BYTES
from .video_timeline import review_video_frames,FIELDS
from .long_execution_receipt import _integer,_hex,MAX_AUDIO_MS
from .media_tools import _tool,_input,_run
from .pcm_stream import _chunks
from .transcription_runtime_review import _fingerprint

STREAM_ENTRIES=("stream=index,codec_type,codec_name,time_base,start_pts,duration_ts,"
                "r_frame_rate,avg_frame_rate,has_b_frames,field_order"
                ":stream_disposition=attached_pic:stream_side_data:stream_tags=")
FRAME_ENTRIES=("frame=media_type,stream_index,pts,duration,pict_type,interlaced_frame,"
               "repeat_pict:frame_side_data")
STREAM_FIELDS={"index","codec_type","codec_name","time_base","start_pts","duration_ts",
               "r_frame_rate","avg_frame_rate","has_b_frames","field_order","disposition"}


def _ratio(value,maximum):
    if type(value) is not str or not re.fullmatch(r"[1-9][0-9]{0,9}/[1-9][0-9]{0,9}",value):
        raise _Rejected("unsupported","invalid_video_ratio")
    n,d=map(int,value.split("/"))
    if max(n,d)>maximum:
        raise _Rejected("unsupported","invalid_video_ratio")
    return Fraction(n,d)


def _selection(streams,index,duration_ms):
    if type(streams) is not list or len(streams)!=1 or type(streams[0]) is not dict:
        raise _Rejected("invalid","malformed_video_header")
    s=streams[0]
    if not _integer(s.get("index"),0,31) or s["index"]!=index:
        raise _Rejected("mismatch","selected_stream_changed")
    if "side_data_list" in s:
        raise _Rejected("unsupported","stream_side_data_unsupported")
    if set(s)-STREAM_FIELDS or not STREAM_FIELDS-{"field_order"}<=set(s):
        raise _Rejected("unsupported","unreviewed_or_missing_video_fields")
    if s["codec_type"]!="video" or s["codec_name"]!="mpeg4":
        raise _Rejected("unsupported","video_codec_unsupported")
    disposition=s["disposition"]
    if (type(disposition) is not dict or set(disposition)!={"attached_pic"}
            or not _integer(disposition["attached_pic"],0,0)):
        raise _Rejected("unsupported","video_disposition_unsupported")
    # Some native MPEG-4 headers omit field_order even for progressive
    # video. Accept absence only with explicit progressive flags on EVERY
    # enumerated frame; a declared nonprogressive/unknown value still fails.
    if not _integer(s["has_b_frames"],0,0) or ("field_order" in s and s["field_order"]!="progressive"):
        raise _Rejected("unsupported","video_presentation_unsupported")
    base=_ratio(s["time_base"],10**9)
    nominal=_ratio(s["r_frame_rate"],10**6)
    average=_ratio(s["avg_frame_rate"],10**6)
    if nominal!=average:
        raise _Rejected("unsupported","declared_frame_rates_differ")
    if not _integer(s["start_pts"],0,0):
        raise _Rejected("mismatch","video_origin_mismatch")
    if (not _integer(s["duration_ts"],1,2**53-1)
            or s["duration_ts"]*base!=Fraction(duration_ms,1000)):
        raise _Rejected("mismatch","video_duration_mismatch")
    return {"stream_index":index,"time_base_num":base.numerator,
        "time_base_den":base.denominator,"rate_num":nominal.numerator,
        "rate_den":nominal.denominator,"duration_ms":duration_ms}


def _frame(line):
    try:
        parts=line.decode("ascii").split("|")
    except UnicodeError as exc:
        raise _Rejected("invalid","malformed_video_frame") from exc
    if parts[0]!="frame":
        raise _Rejected("unsupported","unreviewed_probe_section")
    row={}
    for part in parts[1:]:
        key,sep,value=part.partition("=")
        if key in ("side_data","side_data_type"):
            raise _Rejected("unsupported","frame_side_data_unsupported")
        if not sep or key in row:
            raise _Rejected("invalid","malformed_video_frame")
        if key not in FIELDS|{"media_type"}:
            raise _Rejected("unsupported","unreviewed_frame_fields")
        if key in ("pict_type","media_type"):
            if not re.fullmatch(r"[A-Za-z0-9_]+",value):
                raise _Rejected("invalid","malformed_video_frame")
        elif value=="N/A" and key in ("pts","duration"):
            value=None
        elif re.fullmatch(r"-?[0-9]{1,16}",value):
            value=int(value)
        else:
            raise _Rejected("invalid","malformed_video_frame")
        row[key]=value
    if row.pop("media_type",None)!="video":
        raise _Rejected("unsupported","frame_media_type_unsupported")
    # Absent PTS/duration is explicitly missing, not inferred from a neighbor.
    row.setdefault("pts",None)
    row.setdefault("duration",None)
    return row


def _result():
    return {"schema_version":1,"kind":"ffprobe-video-frame-review-v1",
        "status":"invalid","reason":"malformed_probe","timeline":None,
        "native_continuity_verified":False,"av_sync_verified":False,
        "runtime_verified":False,"trusted_producer_verified":False,
        "admission_allowed":False,"cache_authorized":False,
        "rendering_enabled":False,"publishing_enabled":False}


def review_stream(chunks,selection,*,expected_timeline_sha256=None):
    result=_result()
    try:
        timeline=review_video_frames((_frame(line) for line in _lines(chunks)),**selection,
            expected_timeline_sha256=expected_timeline_sha256)
        return {**result,"status":timeline["status"],"reason":timeline["reason"],"timeline":timeline}
    except _Rejected as exc:
        return {**result,"status":exc.status,"reason":exc.reason}


def probe_video_stream(ffprobe,snapshot,*,stream_index,duration_ms,
                       expected_timeline_sha256=None,confirmed=False,cancelled=None):
    if (confirmed is not True or not _integer(stream_index,0,31)
            or not _integer(duration_ms,1,MAX_AUDIO_MS)
            or (expected_timeline_sha256 is not None and not _hex(expected_timeline_sha256,64))
            or (cancelled is not None and not callable(cancelled))):
        raise ValueError("Explicit video frame review required")
    tool=_tool(ffprobe)
    before=_fingerprint(tool)
    prefix=[tool,"-v","error",*_input(snapshot),"-select_streams","v:0"]
    def header():
        return _document(_run(prefix+["-show_streams","-show_entries",STREAM_ENTRIES,
            "-of","json"],30,MAX_HEADER_BYTES,cancelled=cancelled),{"streams"})["streams"]
    result=_result()
    try:
        first=header()
        selected=_selection(first,stream_index,duration_ms)
        with closing(_chunks(prefix+["-show_frames","-show_entries",FRAME_ENTRIES,
                "-of","compact=p=1:nk=0"],600,MAX_STREAM_BYTES,cancelled=cancelled)) as chunks:
            result=review_stream(chunks,selected,expected_timeline_sha256=expected_timeline_sha256)
        if result["status"]=="matched" and header()!=first:
            result={**_result(),"status":"mismatch","reason":"video_header_changed"}
    except _Rejected as exc:
        result={**result,"status":exc.status,"reason":exc.reason}
    if _fingerprint(tool)!=before:
        raise ValueError("Video frame probe executable changed")
    if cancelled is not None and cancelled():
        raise ValueError("Video frame probe cancelled")
    return {**result,"probe_executable":before}
