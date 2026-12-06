"""Offline comparison of bounded PCM fixtures, not a native seek attestation.

A reference must come from an independently established sample timeline.
Matching supplied bytes alone cannot establish their origin or authenticity.
No decoder, filesystem access, model load, or production authorization.
"""
import hashlib
import json

from .long_execution_receipt import _hex,_integer,PCM_BYTES_PER_MS

MAX_REFERENCE_MS=30000
MAX_CASES=32
MAX_WINDOW_MS=10000


def _digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True,separators=(",",":"),
        ensure_ascii=True,allow_nan=False).encode("ascii")).hexdigest()


def compare_reference(reference,cases,*,expected_reference_sha256=None):
    """Compare exact mono 16 kHz signed little-endian PCM slices.

    Cases are strictly ordered (start_ms,end_ms,bytes) tuples. The expected
    slice uses absolute sample offsets in an independently supplied reference,
    never the requested decoder output or a shifted best-match search.
    """
    if (type(reference) is not bytes or not 32<=len(reference)<=MAX_REFERENCE_MS*32
            or len(reference)%PCM_BYTES_PER_MS or type(cases) is not tuple
            or not 1<=len(cases)<=MAX_CASES
            or (expected_reference_sha256 is not None and not _hex(expected_reference_sha256,64))):
        raise ValueError("Invalid seek reference selection")
    duration=len(reference)//PCM_BYTES_PER_MS
    ref_digest=hashlib.sha256(reference).hexdigest()
    if expected_reference_sha256 is not None and ref_digest!=expected_reference_sha256:
        raise ValueError("Seek reference changed")
    rows=[]
    previous=None
    aggregate=0
    for case in cases:
        if type(case) is not tuple or len(case)!=3:
            raise ValueError("Invalid seek reference case")
        start,end,observed=case
        if (not _integer(start,0,duration-1) or not _integer(end,start+1,duration)
                or end-start>MAX_WINDOW_MS or type(observed) is not bytes
                or len(observed)!=(end-start)*PCM_BYTES_PER_MS
                or (previous is not None and (start,end)<=previous)):
            raise ValueError("Invalid seek reference case coordinates")
        aggregate+=len(observed)
        if aggregate>MAX_REFERENCE_MS*PCM_BYTES_PER_MS:
            raise ValueError("Seek reference comparison budget exceeded")
        expected=reference[start*PCM_BYTES_PER_MS:end*PCM_BYTES_PER_MS]
        rows.append({"start_ms":start,"end_ms":end,"expected_pcm_sha256":hashlib.sha256(expected).hexdigest(),
            "observed_pcm_sha256":hashlib.sha256(observed).hexdigest(),"exact_match":observed==expected})
        previous=(start,end)
    identity={"schema_version":1,"kind":"supplied-pcm-reference-comparison-v1",
        "reference_sha256":ref_digest,"reference_duration_ms":duration,"cases":rows}
    return {**identity,"comparison_sha256":_digest(identity),"case_count":len(rows),
        "all_cases_match":all(row["exact_match"] for row in rows),
        "expected_reference_matched":expected_reference_sha256 is not None,
        "reference_origin_verified":False,"native_seek_verified":False,"runtime_verified":False,
        "trusted_producer_verified":False,"admission_allowed":False,"cache_authorized":False,
        "rendering_enabled":False,"publishing_enabled":False}
