"""Bounded native diagnostic for fixed timing profiles, never user media.

This intentionally captures raw FFmpeg output with a small diagnostic margin
rather than changing the strict production extractor. No matching result is
proof of native runtime identity, general seek accuracy or production authority.
"""
import hashlib
import json
from decimal import Decimal,InvalidOperation
from pathlib import Path
import tempfile
import wave

from .media_tools import _input,_tool,_run
from .segmented_audio import _seconds,AudioWindow
from .sequential_pcm import decode_reference
from .pcm_stream import decode_spooled_reference
from .long_execution_receipt import pcm_identity
from .transcription_runtime_review import _fingerprint
from .seek_timing_reference import (source_pcm,measure_pcm,DURATION_MS,CASES,
                                    MARGIN_MS,MAX_INTERIOR_ERROR)

PROFILES={"offset-16k":(16000,250),"resample-48k":(48000,0),
          "resample-44k1":(44100,0),"offset-resample-48k":(48000,250)}
MAX_CONTAINER_BYTES=2*1024**2


def _origin(value,expected):
    if type(value) is not str or not 1<=len(value)<=32:
        return False
    try:
        n=Decimal(value)
        return n.is_finite() and n==Decimal(expected)/1000
    except InvalidOperation:
        return False


def validate_probe(payload,rate,offset):
    """Require the fixture actually has the selected stream and origin."""
    try:
        value=json.loads(payload)
        streams=value["streams"]
        stream=streams[0]
        if (type(streams) is not list or len(streams)!=1 or stream["codec_type"]!="audio"
                or stream["codec_name"]!="pcm_s16le" or stream["sample_rate"]!=str(rate)
                or type(stream["channels"]) is not int or stream["channels"]!=1
                or not _origin(stream["start_time"],offset)
                or not _origin(value["format"]["start_time"],offset)):
            raise ValueError("Unexpected fixture timeline")
    except (KeyError,IndexError,TypeError,ValueError,UnicodeError) as exc:
        raise ValueError("Unexpected fixture timeline") from exc


def _review_spooled_reference(ffmpeg,media,sequential):
    """Compare independent streamed decode with the bounded fixture reference."""
    expected=pcm_identity(sequential,DURATION_MS)
    with decode_spooled_reference(ffmpeg,media,DURATION_MS,
            byte_budget=len(sequential),confirmed=True,timeout=30) as ref:
        identity=ref.identity()
        rows=[]
        for index,(start,end) in enumerate(CASES):
            part=ref.window(AudioWindow(index,start,end,start,end))
            measured=measure_pcm(part,start,end)
            measured["matches_sequential_slice"]=part==sequential[start*32:end*32]
            rows.append(measured)
        matches=identity==expected
        return {"reference":identity,"reference_fingerprint_matches":matches,
                "cases":rows,"all_cases_match":matches and all(
                    row["sample_count_matches"] and row["interior_markers_match"] and
                    row["matches_sequential_slice"] for row in rows)}


def run_timing_fixture(ffmpeg,ffprobe,*,profile,confirmed=False):
    if confirmed is not True or type(profile) is not str or profile not in PROFILES:
        raise ValueError("Explicit supported fixture selection required")
    rate,offset=PROFILES[profile]
    result={"schema_version":1,"kind":"synthetic-marker-timing-v1","profile":profile,
        "input_sample_rate":rate,"expected_origin_ms":offset,"duration_ms":DURATION_MS,
        "interior_margin_ms":MARGIN_MS,"max_allowed_interior_error":MAX_INTERIOR_ERROR,
        "status":"unavailable","reason":"tool_unavailable","tool_fingerprints":None,
        "source_pcm_sha256":None,"container_sha256":None,"fixture_timeline_checked":False,
        "sequential":None,"cases":[],"sequential_slice_review":None,"streamed_slice_review":None,
        "production_extractor_used":False,
        "native_seek_verified":False,"runtime_verified":False,"trusted_producer_verified":False,
        "admission_allowed":False,"cache_authorized":False,"rendering_enabled":False,"publishing_enabled":False}
    if ffmpeg is None or ffprobe is None:
        return result
    stage="tool_review_failed"
    try:
        decoder,probe=_tool(ffmpeg),_tool(ffprobe)
        before={"ffmpeg":_fingerprint(decoder),"ffprobe":_fingerprint(probe)}
        result["tool_fingerprints"]=before
        pcm=source_pcm(rate)
        result["source_pcm_sha256"]=hashlib.sha256(pcm).hexdigest()
        with tempfile.TemporaryDirectory(prefix="cliplard-timing-fixture-") as tmp:
            root=Path(tmp).resolve()
            wav=root/"source.wav"
            media=root/"fixture.mkv"
            with wave.open(str(wav),"wb") as output:
                output.setparams((1,2,rate,0,"NONE",""))
                output.writeframes(pcm)
            prefix=[decoder,"-hide_banner","-v","error","-nostdin"]
            stage="fixture_mux_failed"
            _run(prefix+["-protocol_whitelist","file","-format_whitelist","wav","-f","wav",
                "-i",str(wav),"-map","0:a:0","-c:a","pcm_s16le","-output_ts_offset",_seconds(offset),
                "-f","matroska","-fs",str(MAX_CONTAINER_BYTES),"-n",str(media)],30,0)
            if not 0<media.stat().st_size<=MAX_CONTAINER_BYTES:
                raise ValueError("Fixture container exceeds bounds")
            result["container_sha256"]=_fingerprint(media)["sha256"]
            stage="fixture_timeline_mismatch"
            validate_probe(_run([probe,"-v","error",*_input(media),
                "-show_entries","format=start_time:stream=codec_type,codec_name,sample_rate,channels,start_time",
                "-of","json"],30,16384),rate,offset)
            result["fixture_timeline_checked"]=True
            audio_options=["-ac","1","-ar","16000","-c:a","pcm_s16le","-f","s16le","pipe:1"]
            mapping=["-map","0:a:0","-vn","-sn","-dn"]
            stage="sequential_decode_failed"
            sequential=_run(prefix+_input(media)+mapping+audio_options,30,(DURATION_MS+1000)*32)
            result["sequential"]=measure_pcm(sequential,0,DURATION_MS)
            stage="window_decode_failed"
            for start,end in CASES:
                # Same seek/mapping options as the production extractor, but
                # a bounded extra capture margin records oversize discrepancies.
                observed=_run(prefix+["-ss",_seconds(start)]+_input(media)+mapping+
                    ["-t",_seconds(end-start)]+audio_options,30,(end-start+1000)*32)
                measured=measure_pcm(observed,start,end)
                measured["matches_sequential_slice"]=(
                    result["sequential"]["sample_count_matches"] and
                    observed==sequential[start*32:end*32])
                result["cases"].append(measured)
            # Independently repeat the sequential decode using the strict
            # candidate helper. Compare the full buffer and every fixed slice.
            # This does not change the existing windowed-extraction outcome.
            if result["sequential"]["sample_count_matches"]:
                stage="sequential_candidate_failed"
                candidate=decode_reference(ffmpeg,media,DURATION_MS)
                slices=[]
                for index,(start,end) in enumerate(CASES):
                    part=candidate.window(AudioWindow(index,start,end,start,end))
                    measured=measure_pcm(part,start,end)
                    measured["matches_sequential_slice"]=part==sequential[start*32:end*32]
                    slices.append(measured)
                result["sequential_slice_review"]={
                    "reference":candidate.identity(),"repeat_decode_matches":candidate.pcm==sequential,
                    "cases":slices,"all_cases_match":candidate.pcm==sequential and all(
                        c["sample_count_matches"] and c["interior_markers_match"] and
                        c["matches_sequential_slice"] for c in slices)}
                stage="streamed_candidate_failed"
                result["streamed_slice_review"]=_review_spooled_reference(ffmpeg,media,sequential)
            stage="tool_or_fixture_changed"
            if (before!={"ffmpeg":_fingerprint(decoder),"ffprobe":_fingerprint(probe)}
                    or _fingerprint(media)["sha256"]!=result["container_sha256"]):
                raise ValueError("Fixture or tool changed")
        exact=(result["sequential"]["sample_count_matches"] and result["sequential"]["interior_markers_match"]
            and all(c["sample_count_matches"] and c["interior_markers_match"] and
                    c["matches_sequential_slice"] for c in result["cases"]))
        return {**result,"status":"matched" if exact else "limitations_detected",
                "reason":None if exact else "sample_count_marker_or_sequential_mismatch"}
    except (OSError,ValueError,EOFError,wave.Error):
        return {**result,"status":"failed","reason":stage}
