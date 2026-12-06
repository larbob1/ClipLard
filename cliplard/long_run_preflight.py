"""Explicit preflight for a configured run; advisory probe, no inference."""
import math
from pathlib import Path
import re
import time
import wave

from .long_transcription import _run,_plan,_eligible,_identity,run_status
from .local_models import preference,verified_preference,PACKAGES
from .media_slots import media_slot
from .media_tools import _tool,probe_snapshot
from .processing_input import verified_input
from .setup_diagnostics import _package
from .segmented_audio import extract_window
from .transcription_runtime_review import review as review_runtime


def review(conn,campaign_id,run_id,ffprobe,sample,*,confirmed=False,ffmpeg=None,window_index=None,expected_review_sha256=None,clock=time.time):
    """Check current assets and probe duration on an eligible temporary snapshot.

    The optional one-window decode verifies PCM sample count, not source-wide
    coverage or seek accuracy. No runtime fingerprint or worker authorization.
    """
    if (conn.in_transaction or confirmed is not True
            or not isinstance(campaign_id,str) or not re.fullmatch(r"[0-9a-f]{32}",campaign_id)
            or not isinstance(run_id,str) or not re.fullmatch(r"[0-9a-f]{32}",run_id)):
        raise ValueError("Explicit run preflight confirmation required")
    _tool(ffprobe)
    if (ffmpeg is None)!=(window_index is None) or (window_index is not None and type(window_index) is not int):
        raise ValueError("Provide both trusted FFmpeg and a window index")
    if expected_review_sha256 is not None and (ffmpeg is None or not isinstance(expected_review_sha256,str)
            or not re.fullmatch(r"[0-9a-f]{64}",expected_review_sha256)):
        raise ValueError("Expected runtime review requires selected decoder and digest")
    if ffmpeg is not None:
        _tool(ffmpeg)
    run=_run(conn,campaign_id,run_id)
    if run["provider"]!="faster-whisper" or run["simulated"]!=0:
        raise ValueError("Configured production run required")
    windows=_plan(run)
    if window_index is not None and not 0<=window_index<len(windows):
        raise ValueError("Unknown transcription window")
    checked_window=None
    run_status(conn,campaign_id,run_id)
    selected=preference(conn,campaign_id)["preference"]
    if selected is None or selected["config_sha256"]!=run["config_sha256"]:
        raise ValueError("Run model configuration changed")
    with media_slot(conn,"inspect",sample,clock=clock):
        if expected_review_sha256 is not None:
            review_runtime(ffmpeg,ffprobe,confirmed=True,expected_sha256=expected_review_sha256)
        config,digest=verified_preference(conn,campaign_id)
        identity=_identity("faster-whisper",config.model_label,False,config.device,digest)
        if identity!=tuple(run[k] for k in ("provider","model","config_sha256","simulated","device")):
            raise ValueError("Run model configuration changed")
        _eligible(conn,run,clock)
        with verified_input(conn,campaign_id,Path(run["path"]),clock=clock) as snapshot:
            info=probe_snapshot(ffprobe,snapshot)
            _eligible(conn,run,clock)
            duration=info.duration_seconds
            if not math.isfinite(duration) or not 0<duration<= (2**53-1)/1000 or type(info.has_audio) is not bool:
                raise ValueError("Invalid probe duration")
            observed=round(duration*1000)
            matches=observed==run["total_ms"]
            if window_index is not None:
                window=windows[window_index]
                expected=window.duration_ms*16
                checked_window={"index":window.index,"start_ms":window.start_ms,"end_ms":window.end_ms,
                                "expected_samples":expected,"decoded_samples":None,"status":"not_attempted"}
                if matches and info.has_audio:
                    try:
                        with extract_window(ffmpeg,snapshot,window) as audio:
                            with wave.open(str(audio),"rb") as stream:
                                if (stream.getnchannels(),stream.getsampwidth(),stream.getframerate(),
                                        stream.getnframes())!=(1,2,16000,expected):
                                    raise ValueError("Invalid PCM window coverage")
                                if len(stream.readframes(expected))!=expected*2:
                                    raise ValueError("Truncated PCM window")
                        checked_window.update(status="exact_sample_count",decoded_samples=expected)
                    except (ValueError,OSError,EOFError,wave.Error):
                        checked_window["status"]="decode_failed"
                    _eligible(conn,run,clock)
        # Model or registration changes during the probe invalidate the review.
        after,after_digest=verified_preference(conn,campaign_id)
        if (after!=config or after_digest!=digest or preference(conn,campaign_id)["preference"]!=selected
                or _run(conn,campaign_id,run_id)!=run):
            raise ValueError("Run or model configuration changed")
        _eligible(conn,run,clock)
        packages={name:_package(name) for name in PACKAGES}
        if expected_review_sha256 is not None:
            review_runtime(ffmpeg,ffprobe,confirmed=True,expected_sha256=expected_review_sha256)
            _eligible(conn,run,clock)
    blockers=[]
    if not matches:
        blockers.append("container_duration_mismatch")
    if not info.has_audio:
        blockers.append("audio_missing")
    if any(item["state"]!="detected" or item["version"] is None for item in packages.values()):
        blockers.append("dependency_metadata_incomplete")
    if checked_window is not None and checked_window["status"]=="decode_failed":
        blockers.append("window_decode_failed")
    blockers.extend(["decoded_audio_coverage_unverified","runtime_identity_unverified",
                     "production_worker_integration_pending"])
    return {"schema_version":1,"campaign_id":campaign_id,"run_id":run_id,
            "config_sha256":digest,"device":config.device,"window_count":len(windows),
            "planned_duration_ms":run["total_ms"],"container_duration_ms":observed,
            "container_duration_matches":matches,"has_audio":info.has_audio,
            "checked_window":checked_window,
            "window_sample_count_verified":checked_window is not None and checked_window["status"]=="exact_sample_count",
            "seek_accuracy_verified":False,
            "source_permission_checked":True,"registered_model_bytes_checked":True,
            "package_metadata":packages,"blockers":blockers,
            "runtime_review_sha256":expected_review_sha256,
            "runtime_review_rechecked":expected_review_sha256 is not None,
            "duration_verified":False,"decoded_audio_coverage_verified":False,
            "runtime_verified":False,"cache_authorized":False,"worker_started":False,
            "launch_authorized":False,"publishing_enabled":False}
