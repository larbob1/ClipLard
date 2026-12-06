"""Narrow bounded MOV edit-list inspection, not a general ISO BMFF validator.

Only inspect selected top/movie/track/media/edit box headers and small timing
payloads. Never read mdat or sample tables. Caller owns verified source bytes,
permission and runtime checks. No native playback or production authority.
"""
from fractions import Fraction
import hashlib
import json
import os
from pathlib import Path
import stat
import struct
import sys

from .long_execution_receipt import MAX_AUDIO_MS,MAX_SOURCE_BYTES,_integer,_hex
from .transcription_runtime_review import _same_opened_file

MAX_BOXES=4096
MAX_TRACKS=2
MAX_TIMESCALE=10**9
TOP={b"ftyp",b"wide",b"free",b"skip",b"mdat",b"moov"}
MOVIE={b"mvhd",b"trak",b"udta",b"meta",b"free"}
TRACK={b"tkhd",b"edts",b"mdia",b"udta",b"meta",b"free"}
MEDIA={b"mdhd",b"hdlr",b"minf",b"free"}


class _Reject(ValueError):
    def __init__(self,status,reason):
        super().__init__(reason)
        self.status=status
        self.reason=reason


class _Reader:
    def __init__(self,stream):
        self.stream=stream
        self.count=0

    def read(self,start,size):
        self.stream.seek(start)
        data=self.stream.read(size)
        if len(data)!=size:
            raise _Reject("invalid","truncated_box")
        return data

    def boxes(self,start,end,allowed):
        rows=[]
        while start<end:
            if self.count>=MAX_BOXES:
                raise _Reject("incomplete","box_budget_exceeded")
            self.count+=1
            if end-start<8:
                raise _Reject("invalid","truncated_box_header")
            size,kind=struct.unpack(">I4s",self.read(start,8))
            header=8
            if size==1:
                if end-start<16:
                    raise _Reject("invalid","truncated_box_header")
                size=struct.unpack(">Q",self.read(start+8,8))[0]
                header=16
            if size==0:
                raise _Reject("unsupported","open_ended_box")
            if size<header or size>end-start:
                raise _Reject("invalid","box_extent_invalid")
            if kind not in allowed:
                raise _Reject("unsupported","unreviewed_box")
            rows.append((kind,start+header,start+size))
            start+=size
        return rows

    def one(self,rows,kind,required=True):
        found=[(start,end) for name,start,end in rows if name==kind]
        if len(found)>1 or (required and not found):
            raise _Reject("invalid","missing_or_duplicate_box")
        return found[0] if found else None

    def timing(self,box,track=False):
        start,end=box
        if end-start<4:
            raise _Reject("invalid","truncated_timing_header")
        version=self.read(start,1)[0]
        if version not in (0,1):
            raise _Reject("unsupported","timing_version_unsupported")
        # FullBox header + creation/modification timestamps.
        offset=20 if version else 12
        length=(16 if version else 12) if track else (12 if version else 8)
        if end-start<offset+length:
            raise _Reject("invalid","truncated_timing_header")
        data=self.read(start+offset,length)
        if track:
            key,_,duration=struct.unpack(">IIQ" if version else ">III",data)
        else:
            key,duration=struct.unpack(">IQ" if version else ">II",data)
        if not 1<=key<=MAX_TIMESCALE or not 1<=duration<=2**53-1:
            raise _Reject("unsupported","timing_value_unsupported")
        return key,duration

    def handler(self,box):
        start,end=box
        if end-start<12:
            raise _Reject("invalid","truncated_handler")
        data=self.read(start,12)
        if data[:4]!=b"\0"*4 or data[8:12] not in (b"vide",b"soun"):
            raise _Reject("unsupported","handler_unsupported")
        return data[8:12].decode("ascii")

    def edits(self,box,movie_scale,duration_ms):
        if box is None:
            return "absent"
        rows=self.boxes(*box,{b"elst"})
        start,end=self.one(rows,b"elst")
        if end-start<8:
            raise _Reject("invalid","truncated_edit_list")
        version,flags,count=struct.unpack(">B3sI",self.read(start,8))
        if version not in (0,1) or flags!=b"\0"*3:
            raise _Reject("unsupported","edit_list_version_or_flags")
        stride=20 if version else 12
        if end-start!=8+count*stride:
            raise _Reject("invalid","edit_list_extent_invalid")
        if count!=1:
            raise _Reject("unsupported","multiple_or_empty_edits")
        segment,media_time,rate_int,rate_frac=struct.unpack(">Qqhh" if version else ">Iihh",
            self.read(start+8,stride))
        if media_time!=0:
            raise _Reject("unsupported","nonidentity_media_time")
        if (rate_int,rate_frac)!=(1,0):
            raise _Reject("unsupported","nonidentity_media_rate")
        if Fraction(segment,movie_scale)!=Fraction(duration_ms,1000):
            raise _Reject("mismatch","edit_duration_differs")
        return "identity"


def _signature(info):
    return (info.st_dev,info.st_ino,info.st_size,info.st_mtime_ns,info.st_ctime_ns)


def inspect_mov_edits(snapshot,*,duration_ms,confirmed=False,expected_edit_sha256=None):
    """Review only direct standard edit lists and declared track durations.

    Opaque media/sample-table and other metadata payloads are not interpreted.
    A matched result means this limited structure has absent/identity edits;
    it does not certify all container timing semantics or decoded contents.
    """
    if (confirmed is not True or not _integer(duration_ms,1,MAX_AUDIO_MS)
            or (expected_edit_sha256 is not None and not _hex(expected_edit_sha256,64))):
        raise ValueError("Explicit MOV edit review required")
    path=Path(snapshot)
    if path.suffix.lower() not in (".mov",".mp4",".m4v"):
        raise ValueError("Expected MOV-family snapshot")
    if not path.is_absolute() or path.is_symlink() or path.resolve(strict=True)!=path:
        raise ValueError("Expected canonical private snapshot")
    before=path.stat()
    if not stat.S_ISREG(before.st_mode) or not 1<=before.st_size<=MAX_SOURCE_BYTES:
        raise ValueError("Invalid snapshot size or type")
    result={"schema_version":1,"kind":"mov-direct-edit-review-v1","status":"invalid",
        "reason":None,"duration_ms":duration_ms,"checked_boxes":0,"tracks":[],
        "edit_sha256":None,"expected_edit_matched":False,"direct_edits_checked":False,
        "container_timing_verified":False,"native_continuity_verified":False,
        "av_sync_verified":False,"runtime_verified":False,"trusted_producer_verified":False,
        "admission_allowed":False,"cache_authorized":False,"rendering_enabled":False,"publishing_enabled":False}
    with path.open("rb") as stream:
        initial=os.fstat(stream.fileno())
        # Windows path/descriptor stat metadata can differ across APIs.
        # Compare common size/mtime there; keep full within-API signatures.
        if (not stat.S_ISREG(initial.st_mode)
                or not _same_opened_file(before,initial,windows=sys.platform=="win32")):
            raise ValueError("MOV snapshot changed")
        reader=_Reader(stream)
        try:
            top=reader.boxes(0,before.st_size,TOP)
            if not any(k==b"mdat" for k,_,_ in top):
                raise _Reject("invalid","media_data_missing")
            movie=reader.boxes(*reader.one(top,b"moov"),MOVIE)
            movie_scale,movie_duration=reader.timing(reader.one(movie,b"mvhd"))
            wanted=Fraction(duration_ms,1000)
            if Fraction(movie_duration,movie_scale)!=wanted:
                raise _Reject("mismatch","movie_duration_differs")
            tracks=[(start,end) for kind,start,end in movie if kind==b"trak"]
            if len(tracks)!=MAX_TRACKS:
                raise _Reject("unsupported","ambiguous_track_count")
            seen_ids=set()
            seen_handlers=set()
            for track in tracks:
                rows=reader.boxes(*track,TRACK)
                tid,track_duration=reader.timing(reader.one(rows,b"tkhd"),track=True)
                if tid in seen_ids:
                    raise _Reject("invalid","duplicate_track_id")
                seen_ids.add(tid)
                if Fraction(track_duration,movie_scale)!=wanted:
                    raise _Reject("mismatch","track_duration_differs")
                media=reader.boxes(*reader.one(rows,b"mdia"),MEDIA)
                handler=reader.handler(reader.one(media,b"hdlr"))
                if handler in seen_handlers:
                    raise _Reject("unsupported","ambiguous_track_handler")
                seen_handlers.add(handler)
                reader.one(media,b"minf")
                media_scale,media_duration=reader.timing(reader.one(media,b"mdhd"))
                edit=reader.edits(reader.one(rows,b"edts",required=False),movie_scale,duration_ms)
                if Fraction(media_duration,media_scale)!=wanted:
                    raise _Reject("mismatch","media_duration_differs")
                result["tracks"].append({"track_id":tid,"handler":handler,"edit":edit,
                    "media_timescale":media_scale,"media_duration":media_duration})
            identity={"kind":result["kind"],"duration_ms":duration_ms,
                "movie_timescale":movie_scale,"movie_duration":movie_duration,
                "tracks":sorted(result["tracks"],key=lambda row:row["track_id"])}
            digest=hashlib.sha256(json.dumps(identity,sort_keys=True,separators=(",",":"),
                ensure_ascii=True,allow_nan=False).encode("ascii")).hexdigest()
            result.update(status="matched",edit_sha256=digest,direct_edits_checked=True)
            if expected_edit_sha256 is not None:
                if digest!=expected_edit_sha256:
                    raise _Reject("mismatch","edit_fingerprint_changed")
                result["expected_edit_matched"]=True
        except _Reject as exc:
            result.update(status=exc.status,reason=exc.reason)
        result["checked_boxes"]=reader.count
        if _signature(os.fstat(stream.fileno()))!=_signature(initial):
            raise ValueError("MOV snapshot changed")
    if path.is_symlink() or path.resolve(strict=True)!=path or _signature(path.stat())!=_signature(before):
        raise ValueError("MOV snapshot changed")
    return result
