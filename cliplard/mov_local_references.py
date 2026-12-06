"""Narrow supplied MOV sample-description and direct data-reference review.

Only one mp4v or sowt sample entry referencing a single self-contained url
entry is supported. Codec-specific child payloads are opaque; this is not
a general container, codec or native external-resource security audit.
"""
import hashlib
import struct

from .long_execution_receipt import _integer,_hex

MAX_DESCRIPTION_BYTES=1024*1024
VIDEO_CHILDREN={b"esds",b"pasp",b"btrt",b"colr",b"fiel",b"clap"}
AUDIO_CHILDREN={b"chan"}


def review_local_references(stsd,dref,*,handler,sample_rate=None,expected_sha256=None):
    if (handler not in ("vide","soun")
            or (handler=="vide" and sample_rate is not None)
            or (handler=="soun" and not _integer(sample_rate,1,65535))
            or (expected_sha256 is not None and not _hex(expected_sha256,64))):
        raise ValueError("Invalid local reference selection")
    result={"schema_version":1,"kind":"supplied-local-mov-references-v1",
        "status":"invalid","reason":None,"description":None,"data_reference_index":None,
        "reference_sha256":None,"expected_matched":False,"direct_local_reference_checked":False,
        "data_references_verified":False,"native_continuity_verified":False,
        "runtime_verified":False,"admission_allowed":False,"cache_authorized":False,
        "rendering_enabled":False,"publishing_enabled":False}
    def stop(status,reason):
        return {**result,"status":status,"reason":reason}
    if type(stsd) is not bytes or type(dref) is not bytes or min(len(stsd),len(dref))<8:
        return stop("invalid","malformed_reference_table")
    if max(len(stsd),len(dref))>MAX_DESCRIPTION_BYTES:
        return stop("incomplete","reference_table_budget")
    flags,count=struct.unpack_from(">II",dref)
    if flags or count!=1:
        return stop("unsupported","data_reference_table_unsupported")
    # FullBox: url with self-contained flag 1, no URL/path payload.
    if dref[8:]!=struct.pack(">I4sI",12,b"url ",1):
        return stop("unsupported","external_or_unreviewed_data_reference")
    flags,count=struct.unpack_from(">II",stsd)
    if flags or count!=1:
        return stop("unsupported","sample_description_table_unsupported")
    if len(stsd)<24:
        return stop("invalid","sample_description_extent")
    size,codec=struct.unpack_from(">I4s",stsd,8)
    if size!=len(stsd)-8:
        return stop("invalid","sample_description_extent")
    expected=b"mp4v" if handler=="vide" else b"sowt"
    if codec!=expected:
        return stop("unsupported","sample_entry_codec_unsupported")
    body=memoryview(stsd)[16:]
    prefix=78 if handler=="vide" else 28
    if len(body)<prefix:
        return stop("invalid","sample_entry_header_truncated")
    if body[:6]!=bytes(6) or struct.unpack_from(">H",body,6)[0]!=1:
        return stop("unsupported","sample_entry_reference_unsupported")
    if handler=="soun":
        version=struct.unpack_from(">H",body,8)[0]
        channels,bits,compression,packet,rate=struct.unpack_from(">HHHHI",body,16)
        if (version!=0 or channels!=1 or bits!=16 or compression!=0 or packet!=0
                or rate!=sample_rate*65536):
            return stop("unsupported","pcm_sample_entry_unsupported")
    children=VIDEO_CHILDREN if handler=="vide" else AUDIO_CHILDREN
    cursor=prefix
    seen=set()
    while cursor<len(body):
        if len(body)-cursor<8:
            return stop("invalid","sample_child_extent")
        length,kind=struct.unpack_from(">I4s",body,cursor)
        if length<8 or length>len(body)-cursor:
            return stop("invalid","sample_child_extent")
        if kind not in children or kind in seen:
            return stop("unsupported","sample_child_unsupported")
        seen.add(kind)
        cursor+=length
    if handler=="vide" and b"esds" not in seen:
        return stop("unsupported","mpeg4_description_missing")
    digest=hashlib.sha256(b"cliplard-local-references-v1"+handler.encode("ascii")
        +struct.pack(">I",sample_rate or 0)+struct.pack(">I",len(stsd))+stsd+dref).hexdigest()
    result.update(description=codec.decode("ascii"),data_reference_index=1,
                  reference_sha256=digest,direct_local_reference_checked=True)
    if expected_sha256 is not None:
        if digest!=expected_sha256:
            return stop("mismatch","reference_fingerprint_changed")
        result["expected_matched"]=True
    return stop("matched",None)
