"""Bounded FFprobe metadata adapter for a narrow PCM diagnostic.

Only an already verified local snapshot and trusted configured tool may be
used. No worker hook, source acquisition, native attestation or A/V sync proof.
"""
import json
import re

from .audio_timeline import review_frames,RATES
from .long_execution_receipt import _integer,_hex,MAX_AUDIO_MS
from .media_tools import _tool,_input,_run
from .transcription_runtime_review import _fingerprint

MAX_PROBE_BYTES=4*1024*1024
ENTRIES=("stream=index,codec_name,codec_type,sample_rate,channels,time_base,start_pts,duration_ts"
         ":stream_side_data:stream_disposition=:stream_tags="
         ":frame=media_type,stream_index,pts,nb_samples,channels,sample_fmt:frame_side_data")


def _unique(pairs):
    result={}
    for key,value in pairs:
        if key in result:
            raise ValueError("Duplicate probe field")
        result[key]=value
    return result


def _selection(index,origin,duration,expected):
    if (not _integer(index,0,31) or not _integer(origin,0,MAX_AUDIO_MS)
            or not _integer(duration,1,MAX_AUDIO_MS) or origin+duration>MAX_AUDIO_MS
            or (expected is not None and not _hex(expected,64))):
        raise ValueError("Invalid audio probe selection")


class _Rejected(ValueError):
    def __init__(self,status,reason):
        super().__init__(reason)
        self.status=status
        self.reason=reason


def _reject(status,reason):
    raise _Rejected(status,reason)


def _result():
    return {"schema_version":1,"kind":"ffprobe-audio-frame-review-v1","status":"invalid",
        "reason":"malformed_probe","timeline":None,"native_continuity_verified":False,
        "av_sync_verified":False,"runtime_verified":False,"trusted_producer_verified":False,
        "admission_allowed":False,"cache_authorized":False,"rendering_enabled":False,
        "publishing_enabled":False}


def _document(payload,required):
    data=json.loads(payload,object_pairs_hook=_unique)
    if type(data) is not dict or not required<=set(data):
        _reject("invalid","malformed_probe")
    extras=set(data)-required
    if not extras<={"programs","stream_groups"} or any(data[k]!=[] for k in extras):
        _reject("unsupported","unreviewed_probe_sections")
    return data


def _stream_selection(streams,stream_index,origin_ms,duration_ms):
    if type(streams) is not list or len(streams)!=1 or type(streams[0]) is not dict:
        _reject("invalid","malformed_probe")
    stream=streams[0]
    if type(stream.get("index")) is not int or stream["index"]!=stream_index:
        _reject("mismatch","selected_stream_changed")
    if stream.get("codec_type")!="audio" or stream.get("codec_name")!="pcm_s16le":
        _reject("unsupported","codec_unsupported")
    if "side_data_list" in stream:
        _reject("unsupported","stream_side_data_unsupported")
    if set(stream)-{"index","codec_name","codec_type","sample_rate","channels","time_base","start_pts","duration_ts"}:
        _reject("unsupported","unreviewed_stream_fields")
    rate=stream.get("sample_rate")
    if type(rate) is not str or rate not in tuple(str(v) for v in RATES) or type(stream.get("channels")) is not int or stream["channels"]!=1:
        _reject("unsupported","sample_format_unsupported")
    rate=int(rate)
    base=stream.get("time_base")
    if type(base) is not str or not re.fullmatch(r"[1-9][0-9]{0,9}/[1-9][0-9]{0,9}",base):
        _reject("unsupported","time_base_unsupported")
    num,den=map(int,base.split("/"))
    if max(num,den)>10**9 or den%(num*rate):
        _reject("unsupported","coarse_or_incompatible_time_base")
    if (origin_ms*rate)%1000 or (duration_ms*rate)%1000:
        _reject("unsupported","fractional_sample_boundary")
    origin=origin_ms*den
    duration=duration_ms*den
    if (type(stream.get("start_pts")) is not int or stream["start_pts"]*1000*num!=origin):
        _reject("mismatch","stream_origin_mismatch")
    if (type(stream.get("duration_ts")) is not int or stream["duration_ts"]*1000*num!=duration):
        _reject("unsupported","stream_duration_unconfirmed")
    return {"stream_index":stream_index,"sample_rate":rate,"channels":1,
        "time_base_num":num,"time_base_den":den,"origin_ms":origin_ms,"duration_ms":duration_ms}


def _normalize(row,rate):
    if type(row) is not dict:
        _reject("invalid","malformed_probe")
    if "side_data_list" in row:
        _reject("unsupported","frame_side_data_unsupported")
    if set(row)-{"media_type","stream_index","pts","nb_samples","channels","sample_fmt"}:
        _reject("unsupported","unreviewed_frame_fields")
    if row.get("media_type")!="audio" or row.get("sample_fmt")!="s16":
        _reject("unsupported","frame_format_unsupported")
    return {"stream_index":row.get("stream_index"),"pts":row.get("pts"),
        "nb_samples":row.get("nb_samples"),"channels":row.get("channels"),"sample_rate":rate}


def parse_frames(payload,*,stream_index,origin_ms,duration_ms,expected_timeline_sha256=None):
    _selection(stream_index,origin_ms,duration_ms,expected_timeline_sha256)
    result=_result()
    if type(payload) is not bytes or len(payload)>MAX_PROBE_BYTES:
        return {**result,"status":"incomplete","reason":"probe_capture_budget"}
    try:
        data=_document(payload,{"streams","frames"})
        selection=_stream_selection(data["streams"],stream_index,origin_ms,duration_ms)
        frames=data["frames"]
        if type(frames) is not list:
            return result
        # Retain rejection of side data anywhere in the bounded JSON capture.
        for row in frames:
            _normalize(row,selection["sample_rate"])
        review=review_frames((_normalize(row,selection["sample_rate"]) for row in frames),
            **selection,expected_timeline_sha256=expected_timeline_sha256)
        return {**result,"status":review["status"],"reason":review["reason"],"timeline":review}
    except _Rejected as exc:
        return {**result,"status":exc.status,"reason":exc.reason}
    except (ValueError,TypeError,UnicodeError,RecursionError,OverflowError):
        return result


def probe_frames(ffprobe,snapshot,*,stream_index,origin_ms,duration_ms,
                 expected_timeline_sha256=None,confirmed=False,cancelled=None):
    """Capture the first audio stream through EOF with fixed output bounds.

    Failure of the subprocess (including cap/timeout/cancellation) raises;
    a successful exit is not independent proof of complete native enumeration.
    """
    if confirmed is not True:
        raise ValueError("Explicit audio frame review required")
    _selection(stream_index,origin_ms,duration_ms,expected_timeline_sha256)
    tool=_tool(ffprobe)
    before=_fingerprint(tool)
    payload=_run([tool,"-v","error",*_input(snapshot),"-select_streams","a:0",
        "-show_streams","-show_frames","-show_entries",ENTRIES,"-of","json"],
        180,MAX_PROBE_BYTES,cancelled=cancelled)
    if _fingerprint(tool)!=before:
        raise ValueError("Frame probe executable changed")
    return {**parse_frames(payload,stream_index=stream_index,origin_ms=origin_ms,
        duration_ms=duration_ms,expected_timeline_sha256=expected_timeline_sha256),
        "probe_executable":before}
