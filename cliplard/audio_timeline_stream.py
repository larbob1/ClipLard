"""Bounded incremental FFprobe frame metadata diagnostic, not a worker.

A separate small stream-header capture precedes and follows the frame scan.
Only a full successful child EOF and matching headers can yield a matched
report. No native enumeration or A/V sync attestation, no production use.
"""
from contextlib import closing
import re

from .audio_timeline import review_frames
from .audio_timeline_probe import (_selection,_result,_document,_stream_selection,
    _normalize,_Rejected)
from .media_tools import _tool,_input,_run
from .pcm_stream import _chunks
from .transcription_runtime_review import _fingerprint

MAX_STREAM_BYTES=64*1024*1024
MAX_HEADER_BYTES=65536
MAX_LINE_BYTES=1024
STREAM_ENTRIES=("stream=index,codec_name,codec_type,sample_rate,channels,time_base,start_pts,duration_ts"
                ":stream_side_data:stream_disposition=:stream_tags=")
FRAME_ENTRIES="frame=media_type,stream_index,pts,nb_samples,channels,sample_fmt:frame_side_data"
NUMERIC={"stream_index","pts","nb_samples","channels"}


def _lines(chunks):
    """Split LF/CRLF across arbitrary chunks with a bounded partial line."""
    tail=b""
    total=0
    for chunk in chunks:
        if type(chunk) is not bytes or not 1<=len(chunk)<=65536:
            raise _Rejected("invalid","invalid_probe_chunk")
        total+=len(chunk)
        if total>MAX_STREAM_BYTES:
            raise _Rejected("incomplete","probe_stream_budget")
        parts=(tail+chunk).split(b"\n")
        tail=parts.pop()
        if len(tail)>MAX_LINE_BYTES:
            raise _Rejected("incomplete","probe_line_budget")
        for line in parts:
            if len(line)>MAX_LINE_BYTES:
                raise _Rejected("incomplete","probe_line_budget")
            yield line.removesuffix(b"\r")
    if tail:
        raise _Rejected("incomplete","unterminated_probe_line")


def _frame(line,rate):
    try:
        parts=line.decode("ascii").split("|")
    except UnicodeError as exc:
        raise _Rejected("invalid","malformed_probe_line") from exc
    if parts[0]!="frame":
        raise _Rejected("unsupported","unreviewed_probe_section")
    row={}
    for part in parts[1:]:
        key,sep,value=part.partition("=")
        if key in ("side_data","side_data_type") or part=="side_data":
            raise _Rejected("unsupported","frame_side_data_unsupported")
        if not sep or not key or key in row:
            raise _Rejected("invalid","malformed_probe_line")
        # Expected scalar values contain no compact-writer escapes. Reject
        # everything outside the narrow ASCII grammar rather than unescape.
        if key in NUMERIC:
            if value=="N/A" and key=="pts":
                value=None
            elif re.fullmatch(r"-?[0-9]{1,16}",value):
                value=int(value)
            else:
                raise _Rejected("invalid","malformed_probe_line")
        elif not re.fullmatch(r"[a-zA-Z0-9_]+",value):
            raise _Rejected("unsupported","unreviewed_frame_fields")
        row[key]=value
    return _normalize(row,rate)


def review_stream(chunks,selection,*,expected_timeline_sha256=None):
    result=_result()
    try:
        review=review_frames((_frame(line,selection["sample_rate"]) for line in _lines(chunks)),
            **selection,expected_timeline_sha256=expected_timeline_sha256)
        return {**result,"status":review["status"],"reason":review["reason"],"timeline":review}
    except _Rejected as exc:
        return {**result,"status":exc.status,"reason":exc.reason}


def probe_stream(ffprobe,snapshot,*,stream_index,origin_ms,duration_ms,
                 expected_timeline_sha256=None,confirmed=False,cancelled=None):
    if confirmed is not True:
        raise ValueError("Explicit streamed frame review required")
    _selection(stream_index,origin_ms,duration_ms,expected_timeline_sha256)
    tool=_tool(ffprobe)
    before=_fingerprint(tool)
    prefix=[tool,"-v","error",*_input(snapshot),"-select_streams","a:0"]
    def header():
        return _document(_run(prefix+["-show_streams","-show_entries",STREAM_ENTRIES,
            "-of","json"],30,MAX_HEADER_BYTES,cancelled=cancelled),{"streams"})["streams"]
    result=_result()
    try:
        first=header()
        selection=_stream_selection(first,stream_index,origin_ms,duration_ms)
        with closing(_chunks(prefix+["-show_frames","-show_entries",FRAME_ENTRIES,
                "-of","compact=p=1:nk=0"],600,MAX_STREAM_BYTES,cancelled=cancelled)) as chunks:
            result=review_stream(chunks,selection,expected_timeline_sha256=expected_timeline_sha256)
        if result["status"]=="matched" and header()!=first:
            result={**_result(),"status":"mismatch","reason":"stream_header_changed"}
    except _Rejected as exc:
        result={**_result(),"status":exc.status,"reason":exc.reason}
    except (UnicodeError,TypeError,RecursionError,OverflowError) as exc:
        raise ValueError("Invalid streamed frame probe") from exc
    if _fingerprint(tool)!=before:
        raise ValueError("Frame probe executable changed")
    if cancelled is not None and cancelled():
        raise ValueError("Frame probe cancelled")
    return {**result,"probe_executable":before}
