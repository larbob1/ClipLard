"""Bounded supplied sample/chunk layout review for local MOV media.

Payloads and mdat intervals must be located independently by a trusted
caller. Only a single sample description is supported; data references,
cross-track aliasing, actual media bytes and native decoding are NOT verified.
"""
from bisect import bisect_right
import hashlib
import struct

from .long_execution_receipt import _integer,_hex,MAX_SOURCE_BYTES
from .mov_sample_timing import MAX_SAMPLES

MAX_CHUNKS=500000
MAX_RUNS=65536
MAX_VARIABLE_SAMPLES=500000
MAX_MDAT=4096


def review_chunks(stsz,stsc,offsets,*,offset_width,source_size,mdat_ranges,
                  expected_samples,expected_fixed_size=None,expected_sha256=None):
    return _review_chunks(stsz,stsc,offsets,offset_width=offset_width,
        source_size=source_size,mdat_ranges=mdat_ranges,expected_samples=expected_samples,
        expected_fixed_size=expected_fixed_size,expected_sha256=expected_sha256)


def _review_chunks(stsz,stsc,offsets,*,offset_width,source_size,mdat_ranges,
                  expected_samples,expected_fixed_size=None,expected_sha256=None,ranges=None):
    """Review a single track, in chunk-table order, with half-open byte ranges.

    Require strictly increasing, nonoverlapping chunks. Gaps are permitted;
    other tracks may occupy them. No per-sample iteration for fixed sizes.
    """
    if (not _integer(source_size,1,MAX_SOURCE_BYTES)
            or not _integer(expected_samples,1,MAX_SAMPLES)
            or type(offset_width) is not int or offset_width not in (4,8)
            or (expected_fixed_size is not None and not _integer(expected_fixed_size,1,2**32-1))
            or (expected_sha256 is not None and not _hex(expected_sha256,64))
            or type(mdat_ranges) is not tuple or not 1<=len(mdat_ranges)<=MAX_MDAT):
        raise ValueError("Invalid sample layout selection")
    previous=0
    for pair in mdat_ranges:
        if (type(pair) is not tuple or len(pair)!=2
                or not _integer(pair[0],1,source_size)
                or not _integer(pair[1],pair[0]+1,source_size)
                or pair[0]<previous):
            raise ValueError("Invalid media data intervals")
        previous=pair[1]
    result={"schema_version":1,"kind":"supplied-mov-chunk-layout-v1",
        "status":"invalid","reason":None,"checked_chunks":0,"sample_count":0,
        "covered_bytes":0,"layout_sha256":None,"expected_matched":False,
        "sample_layout_checked":False,"cross_track_layout_checked":False,
        "data_references_verified":False,"media_bytes_verified":False,
        "native_continuity_verified":False,"av_sync_verified":False,
        "runtime_verified":False,"admission_allowed":False,
        "cache_authorized":False,"rendering_enabled":False,"publishing_enabled":False}

    def stop(status,reason):
        return {**result,"status":status,"reason":reason}

    if (type(stsz) is not bytes or type(stsc) is not bytes or type(offsets) is not bytes
            or len(stsz)<12 or len(stsc)<8 or len(offsets)<8):
        return stop("invalid","malformed_layout_table")
    if (len(stsz)>12+4*MAX_VARIABLE_SAMPLES or len(stsc)>8+12*MAX_RUNS
            or len(offsets)>8+offset_width*MAX_CHUNKS):
        return stop("incomplete","layout_table_budget")
    flags,fixed,count=struct.unpack_from(">III",stsz)
    scflags,runs=struct.unpack_from(">II",stsc)
    offlags,chunks=struct.unpack_from(">II",offsets)
    if flags or scflags or offlags:
        return stop("unsupported","layout_version_or_flags")
    if runs>MAX_RUNS or chunks>MAX_CHUNKS or (not fixed and count>MAX_VARIABLE_SAMPLES):
        return stop("incomplete","layout_entry_budget")
    if (not runs or not chunks or not count or len(stsz)!=12+(0 if fixed else 4*count)
            or len(stsc)!=8+12*runs or len(offsets)!=8+offset_width*chunks):
        return stop("invalid","layout_table_extent")
    if count!=expected_samples:
        return stop("mismatch","sample_count_differs")
    if expected_fixed_size is not None and fixed!=expected_fixed_size:
        return stop("unsupported","fixed_sample_size_required")
    mapping=list(struct.iter_unpack(">III",memoryview(stsc)[8:]))
    last=0
    for first,n,desc in mapping:
        if not last<first<=chunks or not n or (last==0 and first!=1):
            return stop("invalid","sample_to_chunk_order")
        if desc!=1:
            return stop("unsupported","sample_description_unsupported")
        last=first
    # Precheck counts in run space before walking any sample sizes.
    total=0
    for i,(first,n,_) in enumerate(mapping):
        end=mapping[i+1][0] if i+1<len(mapping) else chunks+1
        total+=(end-first)*n
        if total>count:
            return stop("mismatch","excess_mapped_samples")
    if total!=count:
        return stop("mismatch","incomplete_mapped_samples")
    starts=tuple(a for a,_ in mdat_ranges)
    end_previous=0
    run=0
    size_cursor=12
    for index,(offset,) in enumerate(struct.iter_unpack(">I" if offset_width==4 else ">Q",
                memoryview(offsets)[8:]),1):
        if run+1<len(mapping) and index==mapping[run+1][0]:
            run+=1
        n=mapping[run][1]
        if fixed:
            length=n*fixed
        else:
            length=0
            for _ in range(n):
                size=struct.unpack_from(">I",stsz,size_cursor)[0]
                size_cursor+=4
                if not size:
                    return stop("invalid","zero_sample_size")
                length+=size
        end=offset+length
        if offset<end_previous:
            return stop("mismatch","chunk_overlap_or_order")
        region=bisect_right(starts,offset)-1
        if region<0 or end>mdat_ranges[region][1] or end>source_size:
            return stop("mismatch","chunk_outside_media_data")
        result["checked_chunks"]+=1
        result["sample_count"]+=n
        result["covered_bytes"]+=length
        end_previous=end
        if ranges is not None:
            ranges.extend(struct.pack(">QQ",offset,end))
    digest=hashlib.sha256(b"cliplard-chunk-layout-v1\0")
    digest.update(struct.pack(">QQII",source_size,expected_samples,offset_width,expected_fixed_size or 0))
    digest.update(struct.pack(">I",len(mdat_ranges)))
    for a,b in mdat_ranges:
        digest.update(struct.pack(">QQ",a,b))
    for table in (stsz,stsc,offsets):
        digest.update(struct.pack(">Q",len(table)))
        digest.update(table)
    result.update(layout_sha256=digest.hexdigest(),sample_layout_checked=True)
    if expected_sha256 is not None:
        if result["layout_sha256"]!=expected_sha256:
            return stop("mismatch","layout_fingerprint_changed")
        result["expected_matched"]=True
    return stop("matched",None)


def review_track_pair(video,audio,*,source_size,mdat_ranges,expected_sha256=None):
    """Review two supplied layouts and merge their validated byte intervals.

    Packed intervals require at most 16 bytes per checked chunk; no media
    reads. This does not establish that the supplied tables came from a file
    or that the sample descriptions and data references are local.
    """
    fields={"stsz","stsc","offsets","offset_width","expected_samples"}
    if (type(video) is not dict or type(audio) is not dict
            or set(video)!=fields or set(audio)!=fields
            or (expected_sha256 is not None and not _hex(expected_sha256,64))):
        raise ValueError("Invalid paired layout selection")
    result={"schema_version":1,"kind":"supplied-mov-track-pair-v1",
        "status":"incomplete","reason":None,"video":None,"audio":None,
        "pair_sha256":None,"expected_matched":False,"cross_track_layout_checked":False,
        "data_references_verified":False,"media_bytes_verified":False,
        "native_continuity_verified":False,"av_sync_verified":False,
        "runtime_verified":False,"admission_allowed":False,"cache_authorized":False,
        "rendering_enabled":False,"publishing_enabled":False}
    packed=[]
    for name,table,fixed in (("video",video,None),("audio",audio,2)):
        ranges=bytearray()
        report=_review_chunks(**table,source_size=source_size,mdat_ranges=mdat_ranges,
                              expected_fixed_size=fixed,ranges=ranges)
        result[name]=report
        if report["status"]!="matched":
            return {**result,"status":report["status"],"reason":name+"_"+str(report["reason"])}
        packed.append(ranges)
    # Each individual track has already been checked in ascending order.
    left,right=(iter(struct.iter_unpack(">QQ",data)) for data in packed)
    a,b=next(left,None),next(right,None)
    while a is not None and b is not None:
        if a[1]<=b[0]:
            a=next(left,None)
        elif b[1]<=a[0]:
            b=next(right,None)
        else:
            return {**result,"status":"mismatch","reason":"cross_track_chunk_overlap"}
    digest=hashlib.sha256(b"cliplard-track-pair-v1"+bytes.fromhex(result["video"]["layout_sha256"])
                          +bytes.fromhex(result["audio"]["layout_sha256"])).hexdigest()
    result.update(pair_sha256=digest,cross_track_layout_checked=True)
    if expected_sha256 is not None:
        if digest!=expected_sha256:
            return {**result,"status":"mismatch","reason":"pair_fingerprint_changed"}
        result["expected_matched"]=True
    return {**result,"status":"matched"}
