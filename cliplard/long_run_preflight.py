"""Explicit preflight for a configured run; advisory probe, no inference."""
import math
from pathlib import Path
import re
import time

from .long_transcription import _run,_plan,_eligible,_identity,run_status
from .local_models import preference,verified_preference,PACKAGES
from .media_slots import media_slot
from .media_tools import _tool,probe_snapshot
from .processing_input import verified_input
from .setup_diagnostics import _package


def review(conn,campaign_id,run_id,ffprobe,sample,*,confirmed=False,clock=time.time):
    """Check current assets and probe duration on an eligible temporary snapshot.

    The probe is container metadata, not exact decoded audio coverage. No
    reusable runtime fingerprint, worker authorization or persistent review.
    """
    if (conn.in_transaction or confirmed is not True
            or not isinstance(campaign_id,str) or not re.fullmatch(r"[0-9a-f]{32}",campaign_id)
            or not isinstance(run_id,str) or not re.fullmatch(r"[0-9a-f]{32}",run_id)):
        raise ValueError("Explicit run preflight confirmation required")
    _tool(ffprobe)
    run=_run(conn,campaign_id,run_id)
    if run["provider"]!="faster-whisper" or run["simulated"]!=0:
        raise ValueError("Configured production run required")
    windows=_plan(run)
    run_status(conn,campaign_id,run_id)
    selected=preference(conn,campaign_id)["preference"]
    if selected is None or selected["config_sha256"]!=run["config_sha256"]:
        raise ValueError("Run model configuration changed")
    with media_slot(conn,"inspect",sample,clock=clock):
        config,digest=verified_preference(conn,campaign_id)
        identity=_identity("faster-whisper",config.model_label,False,config.device,digest)
        if identity!=tuple(run[k] for k in ("provider","model","config_sha256","simulated","device")):
            raise ValueError("Run model configuration changed")
        _eligible(conn,run,clock)
        with verified_input(conn,campaign_id,Path(run["path"]),clock=clock) as snapshot:
            info=probe_snapshot(ffprobe,snapshot)
            _eligible(conn,run,clock)
        # Model or registration changes during the probe invalidate the review.
        after,after_digest=verified_preference(conn,campaign_id)
        if (after!=config or after_digest!=digest or preference(conn,campaign_id)["preference"]!=selected
                or _run(conn,campaign_id,run_id)!=run):
            raise ValueError("Run or model configuration changed")
        _eligible(conn,run,clock)
        duration=info.duration_seconds
        if not math.isfinite(duration) or not 0<duration<= (2**53-1)/1000 or type(info.has_audio) is not bool:
            raise ValueError("Invalid probe duration")
        observed=round(duration*1000)
        matches=observed==run["total_ms"]
        packages={name:_package(name) for name in PACKAGES}
    blockers=[]
    if not matches:
        blockers.append("container_duration_mismatch")
    if not info.has_audio:
        blockers.append("audio_missing")
    if any(item["state"]!="detected" or item["version"] is None for item in packages.values()):
        blockers.append("dependency_metadata_incomplete")
    blockers.extend(["decoded_audio_coverage_unverified","runtime_identity_unverified",
                     "production_worker_integration_pending"])
    return {"schema_version":1,"campaign_id":campaign_id,"run_id":run_id,
            "config_sha256":digest,"device":config.device,"window_count":len(windows),
            "planned_duration_ms":run["total_ms"],"container_duration_ms":observed,
            "container_duration_matches":matches,"has_audio":info.has_audio,
            "source_permission_checked":True,"registered_model_bytes_checked":True,
            "package_metadata":packages,"blockers":blockers,
            "duration_verified":False,"decoded_audio_coverage_verified":False,
            "runtime_verified":False,"cache_authorized":False,"worker_started":False,
            "launch_authorized":False,"publishing_enabled":False}
