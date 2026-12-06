"""Disposable, deterministic lossless audio seek diagnostics; no user media.

Only a caller-selected trusted executable may run. This narrow lossless,
zero-origin, mono 16 kHz fixture does not establish general seek accuracy,
loaded runtime identity, codec delay, resampling behavior or admission.
"""
import hashlib
from pathlib import Path
import tempfile
import wave

from .media_tools import _input,_tool,_run
from .segmented_audio import AudioWindow,extract_window
from .seek_reference import compare_reference
from .transcription_runtime_review import _fingerprint

DURATION_MS=3210
FIXTURE_KIND="synthetic-pcm-matroska-v1"
CASES=((0,1),(0,1000),(750,1750),(1234,2345),(3000,3210),(3209,3210))
MAX_CONTAINER_BYTES=2*1024**2
# Fixed, reviewed lossless profiles; no arbitrary user-selected codec/options.
PROFILES={
    "matroska-pcm":("matroska","pcm_s16le",".mkv"),
    "matroska-flac":("matroska","flac",".mkv"),
    "mov-pcm":("mov","pcm_s16le",".mov"),
    "avi-pcm":("avi","pcm_s16le",".avi"),
}


def reference_pcm():
    """Independently generated, nonperiodic signed 16-bit sample bytes."""
    return hashlib.shake_256(b"cliplard-seek-fixture-v1").digest(DURATION_MS*32)


def _wav_bytes(path,expected):
    with wave.open(str(path),"rb") as stream:
        if (stream.getnchannels(),stream.getsampwidth(),stream.getframerate(),
                stream.getnframes(),stream.getcomptype())!=(1,2,16000,expected//2,"NONE"):
            raise ValueError("Unexpected fixture WAV format")
        pcm=stream.readframes(expected//2)
        if len(pcm)!=expected or stream.readframes(1):
            raise ValueError("Unexpected fixture WAV coverage")
    return pcm


def run_fixture(ffmpeg,*,profile="matroska-pcm",confirmed=False):
    if confirmed is not True:
        raise ValueError("Explicit trusted fixture execution required")
    if type(profile) is not str or profile not in PROFILES:
        raise ValueError("Unsupported lossless seek fixture profile")
    muxer,codec,suffix=PROFILES[profile]
    result={"schema_version":1,"kind":FIXTURE_KIND,"status":"unavailable",
        "reason":"tool_unavailable","profile":profile,"decoder_fingerprint":None,"reference_sha256":None,
        "container_sha256":None,"sequential_pcm_sha256":None,"sequential_matches_reference":None,
        "comparison":None,"native_seek_verified":False,"runtime_verified":False,
        "trusted_producer_verified":False,"admission_allowed":False,"cache_authorized":False,
        "rendering_enabled":False,"publishing_enabled":False}
    if ffmpeg is None:
        return result
    stage="tool_review_failed"
    try:
        tool=_tool(ffmpeg)
        before=_fingerprint(tool)
        result["decoder_fingerprint"]=before
        reference=reference_pcm()
        result["reference_sha256"]=hashlib.sha256(reference).hexdigest()
        with tempfile.TemporaryDirectory(prefix="cliplard-seek-fixture-") as tmp:
            root=Path(tmp).resolve()
            raw=root/"reference.wav"
            media=root/("fixture"+suffix)
            with wave.open(str(raw),"wb") as output:
                output.setnchannels(1)
                output.setsampwidth(2)
                output.setframerate(16000)
                output.writeframes(reference)
            stage="fixture_mux_failed"
            _run([tool,"-hide_banner","-v","error","-nostdin",
                "-protocol_whitelist","file","-format_whitelist","wav","-f","wav","-i",str(raw),
                "-map","0:a:0","-c:a",codec,"-f",muxer,"-fs",str(MAX_CONTAINER_BYTES),
                "-n",str(media)],30,0)
            if not 0<media.stat().st_size<=MAX_CONTAINER_BYTES:
                raise ValueError("Fixture container exceeds bounds")
            result["container_sha256"]=_fingerprint(media)["sha256"]
            stage="sequential_decode_failed"
            sequential=_run([tool,"-hide_banner","-v","error","-nostdin",*_input(media),
                "-map","0:a:0","-vn","-sn","-dn","-ac","1","-ar","16000",
                "-c:a","pcm_s16le","-f","s16le","pipe:1"],30,len(reference))
            result["sequential_pcm_sha256"]=hashlib.sha256(sequential).hexdigest()
            result["sequential_matches_reference"]=sequential==reference
            if sequential!=reference:
                stage="tool_or_fixture_changed"
                if _fingerprint(tool)!=before or _fingerprint(media)["sha256"]!=result["container_sha256"]:
                    raise ValueError("Fixture or executable changed")
                return {**result,"status":"mismatch","reason":"sequential_reference_mismatch"}
            stage="window_extraction_failed"
            cases=[]
            for index,(start,end) in enumerate(CASES):
                window=AudioWindow(index,start,end,start,end)
                with extract_window(ffmpeg,media,window) as audio:
                    pcm=_wav_bytes(audio,(end-start)*32)
                cases.append((start,end,pcm))
            result["comparison"]=compare_reference(reference,tuple(cases),
                expected_reference_sha256=result["reference_sha256"])
            stage="tool_or_fixture_changed"
            if _fingerprint(tool)!=before or _fingerprint(media)["sha256"]!=result["container_sha256"]:
                raise ValueError("Fixture or executable changed")
        matched=result["comparison"]["all_cases_match"]
        return {**result,"status":"matched" if matched else "mismatch",
                "reason":None if matched else "window_reference_mismatch"}
    except (OSError,ValueError,EOFError,wave.Error):
        # Never expose private executable paths or raw subprocess errors.
        return {**result,"status":"failed","reason":stage}
