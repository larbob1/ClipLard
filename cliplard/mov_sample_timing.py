"""Pure bounded stts payload review for the narrow constant-duration profile.

A supplied FullBox payload is not independently located or source-bound yet.
Does not inspect composition offsets, sample sizes, chunks or media bytes.
"""
import hashlib
import struct

from .long_execution_receipt import _integer,_hex

MAX_ENTRIES=65536
MAX_SAMPLES=345600000
MAX_TICKS=2**53-1


def review_stts(payload,*,expected_samples,expected_ticks,expected_delta,expected_sha256=None):
    if (not _integer(expected_samples,1,MAX_SAMPLES)
            or not _integer(expected_ticks,1,MAX_TICKS)
            or not _integer(expected_delta,1,2**32-1)
            or expected_samples*expected_delta!=expected_ticks
            or (expected_sha256 is not None and not _hex(expected_sha256,64))):
        raise ValueError("Invalid sample timing selection")
    result={"schema_version":1,"kind":"supplied-stts-timing-v1","status":"invalid",
        "reason":None,"checked_entries":0,"sample_count":0,"duration_ticks":0,
        "stts_sha256":None,"expected_matched":False,"sample_timing_checked":False,
        "container_timing_verified":False,"native_continuity_verified":False,
        "av_sync_verified":False,"admission_allowed":False}
    def stop(status,reason):
        return {**result,"status":status,"reason":reason}
    if type(payload) is not bytes or len(payload)<8:
        return stop("invalid","malformed_stts")
    if len(payload)>8+8*MAX_ENTRIES:
        return stop("incomplete","entry_budget_exceeded")
    version_flags,count=struct.unpack_from(">II",payload)
    if version_flags!=0:
        return stop("unsupported","stts_version_or_flags")
    if count>MAX_ENTRIES:
        return stop("incomplete","entry_budget_exceeded")
    if count==0 or len(payload)!=8+count*8:
        return stop("invalid","stts_extent_invalid")
    for samples,delta in struct.iter_unpack(">II",memoryview(payload)[8:]):
        if samples==0 or delta==0:
            return stop("invalid","zero_sample_count_or_duration")
        if delta!=expected_delta:
            return stop("mismatch","sample_duration_differs")
        if (result["sample_count"]+samples>expected_samples
                or result["duration_ticks"]+samples*delta>expected_ticks):
            return stop("mismatch","excess_sample_coverage")
        result["checked_entries"]+=1
        result["sample_count"]+=samples
        result["duration_ticks"]+=samples*delta
    if result["sample_count"]!=expected_samples or result["duration_ticks"]!=expected_ticks:
        return stop("mismatch","incomplete_sample_coverage")
    digest=hashlib.sha256(b"cliplard-stts-v1\0"+struct.pack(">QQI",expected_samples,
        expected_ticks,expected_delta)+payload).hexdigest()
    result.update(stts_sha256=digest,sample_timing_checked=True)
    if expected_sha256 is not None:
        if digest!=expected_sha256:
            return stop("mismatch","stts_fingerprint_changed")
        result["expected_matched"]=True
    return stop("matched",None)
