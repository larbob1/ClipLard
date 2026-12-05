"""Bounded stereo PCM diagnostics and non-destructive trim suggestions."""
from array import array
import math
from pathlib import Path
import sys
import time
import hashlib

from .media_tools import _tool,_input,_run,probe_snapshot
from .processing_input import verified_input
from .timeline_editor import _base
from .media_slots import media_slot

RATE=16000
WINDOW_MS=100
CHANNELS=2
MAX_MS=120000
SILENCE_DBFS=-45
SILENCE_AMPLITUDE=32768*10**(SILENCE_DBFS/20)


def _dbfs(value):
    return round(20*math.log10(value/32768),3) if value else None


def analyze_pcm(pcm,*,duration_ms):
    """Stereo s16le sample diagnostics, not LUFS or true-peak measurement.

    Require complete expected coverage (within 20 ms decoder tolerance).
    Trim suggestions use full 100 ms windows, preserve 200 ms of quiet,
    and never remove internal gaps or leave less than one second.
    """
    if type(duration_ms) is not int or not 1000<=duration_ms<=MAX_MS:
        raise ValueError("Invalid analysis duration")
    if not isinstance(pcm,bytes) or len(pcm)%4 or not pcm or len(pcm)>MAX_MS*RATE*4//1000:
        raise ValueError("Invalid stereo PCM")
    samples=array("h")
    samples.frombytes(pcm)
    if sys.byteorder!="little":
        samples.byteswap()
    frames=len(samples)//2
    actual_ms=frames*1000/RATE
    if abs(actual_ms-duration_ms)>20:
        raise ValueError("Incomplete audio coverage")
    # Silence only when both channels are quiet; do not downmix anti-phase audio.
    window=RATE*WINDOW_MS//1000*2
    quiet=[]
    peak=clipped=total_sq=0
    for start in range(0,len(samples),window):
        block=samples[start:start+window]
        block_peak=max(abs(v) for v in block)
        peak=max(peak,block_peak)
        clipped+=sum(v in (-32768,32767) for v in block)
        total_sq+=sum(v*v for v in block)
        quiet.append(len(block)==window and block_peak<=SILENCE_AMPLITUDE)
    spans=[]
    begin=None
    for i,is_quiet in enumerate(quiet+[False]):
        if is_quiet and begin is None:
            begin=i
        elif not is_quiet and begin is not None:
            if i-begin>=3:
                spans.append({"start_ms":begin*WINDOW_MS,"end_ms":i*WINDOW_MS})
            begin=None
    trim=None
    if quiet and not all(quiet) and spans:
        left=spans[0]["end_ms"]-200 if spans[0]["start_ms"]==0 else 0
        right=duration_ms
        last=spans[-1]
        # A trailing incomplete window is not evidence of quiet.
        if last["end_ms"]==duration_ms and actual_ms>=duration_ms:
            right=last["start_ms"]+200
        if right-left>=1000 and (left>0 or right<duration_ms):
            trim={"start_ms":left,"end_ms":right,"requires_review":True}
    return {"duration_ms":duration_ms,"measured_ms":round(actual_ms,3),
            "sample_peak_dbfs":_dbfs(peak),"rms_dbfs":_dbfs(math.sqrt(total_sq/len(samples))),
            "full_scale_samples":clipped,"sample_count":len(samples),
            "silence_spans":spans,"trim_suggestion":trim,
            "silence_threshold_dbfs":SILENCE_DBFS,"automatic_trim":False}


def analyze_candidate(conn,campaign_id,candidate_id,sample,ffmpeg,ffprobe,*,clock=time.time):
    if conn.in_transaction:
        raise ValueError("Audio analysis requires idle connection")
    row,base=_base(conn,campaign_id,candidate_id,clock)
    duration=row["end_ms"]-row["start_ms"]
    if not 1000<=duration<=MAX_MS:
        raise ValueError("Invalid analysis duration")
    source=Path(conn.execute("SELECT path FROM transcripts WHERE id=? AND campaign_id=?",
        (row["transcript_id"],campaign_id)).fetchone()[0])
    with media_slot(conn,"inspect",sample,clock=clock):
        with verified_input(conn,campaign_id,source,clock=clock) as snapshot:
            with snapshot.open("rb") as stream:
                if hashlib.file_digest(stream,"sha256").hexdigest()!=row["source_sha256"]:
                    raise ValueError("Audio source changed")
            info=probe_snapshot(ffprobe,snapshot)
            if not info.has_audio or row["end_ms"]>info.duration_seconds*1000:
                raise ValueError("Audio coverage unavailable")
            pcm=_run([_tool(ffmpeg),"-hide_banner","-v","error","-nostdin",
                "-ss",f'{row["start_ms"]/1000:.3f}',*_input(snapshot),
                "-t",f"{duration/1000:.3f}","-map","0:a:0","-vn","-sn","-dn",
                "-ac","2","-ar",str(RATE),"-c:a","pcm_s16le","-f","s16le","pipe:1"],
                90,duration*RATE*4//1000+1280)
            result=analyze_pcm(pcm,duration_ms=duration)
            if _base(conn,campaign_id,candidate_id,clock)!=(row,base):
                raise ValueError("Audio analysis provenance changed")
    return {"candidate_id":candidate_id,"base_sha256":base,"source_start_ms":row["start_ms"],
            **result,"publishing_enabled":False}
