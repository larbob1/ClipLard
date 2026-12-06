"""Independent synthetic marker timeline; not a resampler or seek attestation."""
import hashlib
import struct

RATES=(16000,44100,48000)
AMPLITUDES=(1200,-8300,4200,11000,-3500,7500,-12000,2100,-5900,9800)
DURATION_MS=2000
MARKER_MS=200
MARGIN_MS=8
MAX_INTERIOR_ERROR=8
CASES=((0,400),(137,737),(600,1200),(1199,1801),(1700,2000))


def source_pcm(rate):
    if type(rate) is not int or rate not in RATES:
        raise ValueError("Unsupported marker sample rate")
    return b"".join(struct.pack("<h",v)*(rate//5) for v in AMPLITUDES)


def measure_pcm(pcm,start_ms,end_ms):
    """Measure exact length and analytic plateau interiors without aligning.

    Excludes eight milliseconds around both marker transitions and window
    edges. This intentionally does not prove transition timing or waveform
    fidelity at the excluded samples. Never pads, truncates or shifts data.
    """
    if (type(start_ms) is not int or type(end_ms) is not int
            or not 0<=start_ms<end_ms<=DURATION_MS or type(pcm) is not bytes
            or len(pcm)%2 or len(pcm)>(DURATION_MS+1000)*32):
        raise ValueError("Invalid marker measurement")
    expected=(end_ms-start_ms)*16
    actual=len(pcm)//2
    result={"start_ms":start_ms,"end_ms":end_ms,"expected_samples":expected,
            "actual_samples":actual,"sample_delta":actual-expected,
            "pcm_sha256":hashlib.sha256(pcm).hexdigest(),
            "checked_interior_samples":0,"interior_errors":None,"max_interior_error":None,
            "interior_markers_match":False,"sample_count_matches":actual==expected}
    if actual!=expected:
        return result
    margin=MARGIN_MS*16
    period=MARKER_MS*16
    checked=bad=maximum=0
    for i,(value,) in enumerate(struct.iter_unpack("<h",pcm)):
        position=start_ms*16+i
        within=position%period
        if i<margin or i>=actual-margin or within<margin or within>=period-margin:
            continue
        delta=abs(value-AMPLITUDES[position//period])
        checked+=1
        bad+=delta>MAX_INTERIOR_ERROR
        maximum=max(maximum,delta)
    return {**result,"checked_interior_samples":checked,
        "interior_errors":bad if checked else None,
        "max_interior_error":maximum if checked else None,
        "interior_markers_match":checked>0 and bad==0}
