"""Narrow bounded MOV edit-list inspection, not a general ISO BMFF validator.

Only inspect selected top/movie/track/media/edit box headers and small timing
payloads, optionally including bounded sample and chunk tables. Never read mdat payloads.
Caller owns verified source bytes,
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
from .mov_sample_timing import review_stts,MAX_ENTRIES,MAX_SAMPLES,MAX_TICKS
from .mov_local_references import review_local_references,MAX_DESCRIPTION_BYTES
from .mov_chunk_layout import review_track_pair,MAX_CHUNKS,MAX_RUNS,MAX_VARIABLE_SAMPLES
from .video_timeline import MAX_FRAMES as MAX_VIDEO_FRAMES

MAX_BOXES=4096
MAX_TRACKS=2
MAX_TIMESCALE=10**9
TOP={b"ftyp",b"wide",b"free",b"skip",b"mdat",b"moov"}
MOVIE={b"mvhd",b"trak",b"udta",b"meta",b"free"}
TRACK={b"tkhd",b"edts",b"mdia",b"udta",b"meta",b"free"}
MEDIA={b"mdhd",b"hdlr",b"minf",b"free"}
MINF={b"vmhd",b"smhd",b"hdlr",b"dinf",b"stbl",b"free"}
STBL={b"stsd",b"stts",b"stss",b"stsc",b"stsz",b"stco",b"co64",b"ctts",b"free"}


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


    def sample_timing(self,box,handler,expected,media_duration,*,media_scale,
                      check_local_references=False,layout_tables=None):
        rows=self.boxes(*box,MINF)
        self.one(rows,b"vmhd" if handler=="vide" else b"smhd")
        if any(kind==(b"smhd" if handler=="vide" else b"vmhd") for kind,_,_ in rows):
            raise _Reject("unsupported","ambiguous_media_header")
        dinf=self.one(rows,b"dinf")
        table=self.boxes(*self.one(rows,b"stbl"),STBL)
        if self.one(table,b"ctts",required=False) is not None:
            raise _Reject("unsupported","composition_offsets_unsupported")
        for kind in (b"stsd",b"stsc",b"stsz"):
            self.one(table,kind)
        if sum(self.one(table,kind,required=False) is not None for kind in (b"stco",b"co64"))!=1:
            raise _Reject("invalid","chunk_offset_table_ambiguous")
        self.one(table,b"stss",required=False)
        start,end=self.one(table,b"stts")
        if end-start>8+8*MAX_ENTRIES:
            raise _Reject("incomplete","stts_entry_budget_exceeded")
        timing_payload=self.read(start,end-start)
        if expected is None:
            # Derive a candidate cadence from the first explicit stts run and
            # independently declared mdhd duration; never infer native counts.
            if len(timing_payload)<16:
                raise _Reject("invalid","stts_extent_invalid")
            version_flags,entry_count,_,delta=struct.unpack_from(">IIII",timing_payload)
            if version_flags:
                raise _Reject("unsupported","stts_version_or_flags")
            if not entry_count or not delta or media_duration%delta:
                raise _Reject("unsupported","preflight_sample_grid_unsupported")
            count=media_duration//delta
            if handler=="soun":
                if media_scale not in (16000,44100,48000) or delta!=1:
                    raise _Reject("unsupported","preflight_audio_grid_unsupported")
            elif not 1<=Fraction(media_scale,delta)<=120:
                raise _Reject("unsupported","preflight_video_rate_unsupported")
            if not 1<=count<=MAX_SAMPLES or (handler=="vide" and count>MAX_VIDEO_FRAMES):
                raise _Reject("incomplete","preflight_sample_count_budget")
            expected={"expected_samples":count,"expected_ticks":media_duration,"expected_delta":delta}
        if expected["expected_ticks"]!=media_duration:
            raise _Reject("mismatch","sample_media_duration_differs")
        review=review_stts(timing_payload,**expected)
        if review["status"]!="matched":
            raise _Reject(review["status"],"stts_"+str(review["reason"]))
        # stsz sample count is an independent declared count, not a byte-range
        # validation. Check its exact extent without reading individual sizes.
        start,end=self.one(table,b"stsz")
        if end-start<12:
            raise _Reject("invalid","stsz_extent_invalid")
        flags,fixed,count=struct.unpack(">III",self.read(start,12))
        if flags:
            raise _Reject("unsupported","stsz_version_or_flags")
        if end-start!=12+(0 if fixed else 4*count):
            raise _Reject("invalid","stsz_extent_invalid")
        if count!=review["sample_count"]:
            raise _Reject("mismatch","stsz_sample_count_differs")
        result={"sample_count":review["sample_count"],"duration_ticks":review["duration_ticks"],
                "sample_delta":expected["expected_delta"],"stts_sha256":review["stts_sha256"],
                "stsz_fixed_size":fixed,"composition_offsets_absent":True}
        if check_local_references:
            dref=self.one(self.boxes(*dinf,{b"dref"}),b"dref")
            stsd=self.one(table,b"stsd")
            if max(dref[1]-dref[0],stsd[1]-stsd[0])>MAX_DESCRIPTION_BYTES:
                raise _Reject("incomplete","reference_table_budget")
            if handler=="soun" and (not 1<=media_scale<=65535 or expected["expected_delta"]!=1
                                     or fixed!=2):
                raise _Reject("unsupported","pcm_local_reference_grid_unsupported")
            local=review_local_references(self.read(stsd[0],stsd[1]-stsd[0]),
                self.read(dref[0],dref[1]-dref[0]),handler=handler,
                sample_rate=media_scale if handler=="soun" else None)
            if local["status"]!="matched":
                raise _Reject(local["status"],"local_reference_"+str(local["reason"]))
            result.update(direct_local_reference_checked=True,reference_sha256=local["reference_sha256"])
        if layout_tables is not None:
            size_box=self.one(table,b"stsz")
            mapping_box=self.one(table,b"stsc")
            offset_box=self.one(table,b"stco",required=False)
            width=4
            if offset_box is None:
                offset_box=self.one(table,b"co64")
                width=8
            def capture(box,limit):
                start,end=box
                if end-start>limit:
                    raise _Reject("incomplete","layout_table_budget")
                return self.read(start,end-start)
            layout_tables[handler]={"stsz":capture(size_box,12+4*MAX_VARIABLE_SAMPLES),
                "stsc":capture(mapping_box,8+12*MAX_RUNS),
                "offsets":capture(offset_box,8+width*MAX_CHUNKS),
                "offset_width":width,"expected_samples":expected["expected_samples"]}
        return result


def _signature(info):
    return (info.st_dev,info.st_ino,info.st_size,info.st_mtime_ns,info.st_ctime_ns)


def inspect_mov_edits(snapshot,*,duration_ms,confirmed=False,expected_edit_sha256=None,
                      sample_expectations=None,expected_sample_sha256=None,
                      check_local_references=False,check_chunk_layout=False,
                      expected_layout_sha256=None,derive_sample_expectations=False):
    """Review selected direct MOV timing, reference and layout metadata.

    Optional sample expectations require constant stts timing and matching
    stsz counts by handler. Optional chunk review requires local references
    and checks actual table ranges against mdat payload boundaries. Sample
    bytes, codec child semantics and other opaque metadata remain unreviewed.
    A match means only the selected checks passed;
    it does not certify all container timing semantics or decoded contents.
    """
    if (confirmed is not True or not _integer(duration_ms,1,MAX_AUDIO_MS)
            or (expected_edit_sha256 is not None and not _hex(expected_edit_sha256,64))):
        raise ValueError("Explicit MOV edit review required")
    if (type(derive_sample_expectations) is not bool
            or (derive_sample_expectations and (sample_expectations is not None
                or check_local_references is not True or check_chunk_layout is not True))):
        raise ValueError("Derived preflight requires complete direct reference/layout review")
    review_samples=sample_expectations is not None or derive_sample_expectations
    if type(check_local_references) is not bool or (check_local_references and not review_samples):
        raise ValueError("Local reference review requires sample expectations")
    if type(check_chunk_layout) is not bool or (check_chunk_layout and not check_local_references):
        raise ValueError("Chunk layout review requires local reference review")
    if expected_layout_sha256 is not None and (not check_chunk_layout or not _hex(expected_layout_sha256,64)):
        raise ValueError("Invalid direct layout fingerprint")
    if sample_expectations is not None:
        if type(sample_expectations) is not dict or set(sample_expectations)!={"vide","soun"}:
            raise ValueError("Invalid sample timing expectations")
        sample_expectations={k:v.copy() if type(v) is dict else v for k,v in sample_expectations.items()}
        for v in sample_expectations.values():
            if (type(v) is not dict or set(v)!={"expected_samples","expected_ticks","expected_delta"}
                    or not _integer(v["expected_samples"],1,MAX_SAMPLES)
                    or not _integer(v["expected_ticks"],1,MAX_TICKS)
                    or not _integer(v["expected_delta"],1,2**32-1)
                    or v["expected_samples"]*v["expected_delta"]!=v["expected_ticks"]):
                raise ValueError("Invalid sample timing expectations")
    if expected_sample_sha256 is not None and (not review_samples or not _hex(expected_sample_sha256,64)):
        raise ValueError("Invalid sample timing fingerprint")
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
        "sample_timing_checked":False,"sample_timing_sha256":None,
        "container_preflight_checked":False,"derived_sample_expectations":None,
        "direct_local_references_checked":False,"data_references_verified":False,
        "chunk_layout_checked":False,"cross_track_layout_checked":False,
        "chunk_layout_sha256":None,"expected_layout_matched":False,
        "layout_tracks":[],"media_bytes_verified":False,
        "expected_sample_matched":False,"sample_tracks":[],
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
            mdat_ranges=tuple((start,end) for kind,start,end in top if kind==b"mdat")
            if check_chunk_layout and any(start>=end for start,end in mdat_ranges):
                raise _Reject("unsupported","empty_media_data")
            layout_tables={} if check_chunk_layout else None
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
                minf=reader.one(media,b"minf")
                media_scale,media_duration=reader.timing(reader.one(media,b"mdhd"))
                edit=reader.edits(reader.one(rows,b"edts",required=False),movie_scale,duration_ms)
                if Fraction(media_duration,media_scale)!=wanted:
                    raise _Reject("mismatch","media_duration_differs")
                result["tracks"].append({"track_id":tid,"handler":handler,"edit":edit,
                    "media_timescale":media_scale,"media_duration":media_duration})
                if review_samples:
                    expected=None if derive_sample_expectations else sample_expectations[handler]
                    sample=reader.sample_timing(minf,handler,expected,media_duration,
                        media_scale=media_scale,check_local_references=check_local_references,
                        layout_tables=layout_tables)
                    result["sample_tracks"].append({"track_id":tid,"handler":handler,**sample})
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
            if review_samples:
                sample_identity={"kind":"mov-direct-sample-timing-v1","edit_sha256":digest,
                    "tracks":sorted(result["sample_tracks"],key=lambda row:row["track_id"])}
                sample_digest=hashlib.sha256(json.dumps(sample_identity,sort_keys=True,separators=(",",":"),
                    ensure_ascii=True,allow_nan=False).encode("ascii")).hexdigest()
                result.update(sample_timing_checked=True,sample_timing_sha256=sample_digest,
                              direct_local_references_checked=check_local_references)
                if expected_sample_sha256 is not None:
                    if sample_digest!=expected_sample_sha256:
                        raise _Reject("mismatch","sample_timing_fingerprint_changed")
                    result["expected_sample_matched"]=True
            if check_chunk_layout:
                pair=review_track_pair(layout_tables["vide"],layout_tables["soun"],
                    source_size=before.st_size,mdat_ranges=mdat_ranges)
                if pair["status"]!="matched":
                    raise _Reject(pair["status"],"chunk_layout_"+str(pair["reason"]))
                # Bind the direct timing/local-reference evidence as well as the
                # paired layout. Never return raw table data or interval arrays.
                layout_tracks=[]
                for track in result["sample_tracks"]:
                    row=pair["video" if track["handler"]=="vide" else "audio"]
                    layout_tracks.append({"track_id":track["track_id"],"handler":track["handler"],
                        "sample_count":row["sample_count"],"checked_chunks":row["checked_chunks"],
                        "covered_bytes":row["covered_bytes"],"layout_sha256":row["layout_sha256"]})
                layout_identity={"kind":"mov-direct-chunk-layout-v1",
                    "sample_timing_sha256":sample_digest,"pair_sha256":pair["pair_sha256"],
                    "tracks":sorted(layout_tracks,key=lambda row:row["track_id"])}
                layout_digest=hashlib.sha256(json.dumps(layout_identity,sort_keys=True,separators=(",",":"),
                    ensure_ascii=True,allow_nan=False).encode("ascii")).hexdigest()
                result.update(chunk_layout_checked=True,cross_track_layout_checked=True,
                    chunk_layout_sha256=layout_digest,layout_tracks=layout_tracks)
                if expected_layout_sha256 is not None:
                    if layout_digest!=expected_layout_sha256:
                        raise _Reject("mismatch","chunk_layout_fingerprint_changed")
                    result["expected_layout_matched"]=True
                if derive_sample_expectations:
                    result.update(container_preflight_checked=True,
                        derived_sample_expectations={row["handler"]:{
                            "expected_samples":row["sample_count"],
                            "expected_ticks":row["duration_ticks"],
                            "expected_delta":row["sample_delta"]}
                            for row in result["sample_tracks"]})
        except _Reject as exc:
            result.update(status=exc.status,reason=exc.reason)
        result["checked_boxes"]=reader.count
        if _signature(os.fstat(stream.fileno()))!=_signature(initial):
            raise ValueError("MOV snapshot changed")
    if path.is_symlink() or path.resolve(strict=True)!=path or _signature(path.stat())!=_signature(before):
        raise ValueError("MOV snapshot changed")
    return result


def preflight_mov(snapshot,*,duration_ms,confirmed=False):
    """Review container-declared timing, local references and chunk layout.

    No subprocess or native tool is invoked. The candidate expectations are
    derived from the source tables, not independently verified native data.
    Only the narrow supported MOV profile is eligible for a metadata match.
    """
    return inspect_mov_edits(snapshot,duration_ms=duration_ms,confirmed=confirmed,
        derive_sample_expectations=True,check_local_references=True,check_chunk_layout=True)
