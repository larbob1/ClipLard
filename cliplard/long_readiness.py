"""Advisory, read-only long transcription preflight; no worker or engine load."""
from contextlib import closing
from dataclasses import asdict
from pathlib import Path
import re
import sqlite3
import stat
import time

from .backup import DB_NAME
from .campaigns import get_campaign
from .database_health import MAX_BYTES
from .desktop_permissions import _resolve,_snapshot
from .discovery import VIDEO_SUFFIXES
from .local_models import PACKAGES,preference,_row,_manifest,_config,fingerprint_assets
from .media_slots import running_count
from .migrations import SCHEMA_VERSION
from .processing_input import DEFAULT_MAX_BYTES,DISK_RESERVE_BYTES
from .resources import Resources,ModelMemoryEstimate,admission
from .segmented_audio import plan_windows
from .settings import read_settings
from .setup_diagnostics import _package,_tool

MAX_EPOCH=4102444800


def preview(conn,campaign_id,source_id,*,total_ms,core_ms=300000,context_ms=2000,
            ram_bytes,vram_bytes,sample=None,verify_assets=False,clock=time.time):
    """No media-byte access. Optional explicit model hash; no claim of runtime readiness."""
    if conn.in_transaction or type(verify_assets) is not bool:
        raise ValueError("Invalid preflight request")
    if type(ram_bytes) is not int or type(vram_bytes) is not int or not 1<=ram_bytes<=1024**4 or not 0<=vram_bytes<=1024**4:
        raise ValueError("Invalid planning memory estimate")
    if sample is None:
        sample=Resources()
    if not isinstance(sample,Resources):
        raise ValueError("Invalid planning resource sample")
    now=int(clock())
    if not 0<=now<=MAX_EPOCH:
        raise ValueError("Invalid observation time")
    windows=plan_windows(total_ms,core_ms=core_ms,context_ms=context_ms)
    longest=max(w.duration_ms for w in windows)
    result={"schema_version":1,"status":"review_only","campaign_id":campaign_id,"source_id":source_id,
            "observed_at":now,"window_count":len(windows),"total_ms":total_ms,
            "core_ms":core_ms,"context_ms":context_ms,
            "planned_audio_ms":sum(w.duration_ms for w in windows),
            "largest_pcm_bytes":longest*32,"windows":[asdict(w) for w in windows],
            "source_record_status":None,"source_snapshot_bytes":None,"temporary_bytes_lower_bound":None,
            "model_status":"not_configured","asset_status":"not_checked","config_sha256":None,
            "model_id":None,"memory_estimate":None,"admission":None,"blockers":[],
            "read_only":True,"media_bytes_checked":False,"duration_verified":False,
            "runtime_verified":False,"cache_runtime_identity_verified":False,
            "resources_measured":False,"launch_authorized":False,"worker_started":False,
            "publishing_enabled":False}
    blockers=result["blockers"]
    with conn:
        conn.execute("BEGIN")
        campaign=get_campaign(conn,campaign_id)
        path=_resolve(conn,campaign_id,source_id)
        candidate,permission=_snapshot(conn,campaign_id,path)
        if campaign.paused:
            blockers.append("campaign_paused")
        if candidate[2]=="revoked" or (permission and permission[3]):
            state="revoked"
        elif permission is None or permission[1]>now:
            state="unverified"
        elif permission[2] is not None and permission[2]<=now:
            state="expired"
        else:
            state="recorded"
        result["source_record_status"]=state
        if state!="recorded":
            blockers.append("permission_"+state)
        size=candidate[0]
        if type(size) is not int or not 1<=size<=DEFAULT_MAX_BYTES or Path(path).suffix.lower() not in VIDEO_SUFFIXES:
            blockers.append("unsupported_source_record")
        else:
            result["source_snapshot_bytes"]=size
            # Snapshot plus one decoded PCM window, typical WAV header and reserve.
            result["temporary_bytes_lower_bound"]=size+longest*32+44+DISK_RESERVE_BYTES
        selected=preference(conn,campaign_id)["preference"]
        if selected is None:
            blockers.append("model_not_configured")
        else:
            row=_row(conn,selected["model_id"])
            _manifest(row)
            try:
                config,digest=_config(row,selected["options"])
                if digest!=selected["config_sha256"]:
                    raise ValueError("Configuration mismatch")
            except (OSError,ValueError,RuntimeError):
                result["model_status"]="invalid"
                blockers.append("model_configuration_invalid")
            else:
                result.update(model_status="recorded_configuration_matches",model_id=row[0],config_sha256=digest)
                estimate=ModelMemoryEstimate(digest,config.device,ram_bytes,vram_bytes)
                result["memory_estimate"]=asdict(estimate)
                result["admission"]=admission(read_settings(conn),sample,running=running_count(conn,now),
                                              requires_gpu=config.device=="cuda",memory_estimate=estimate)
                if not result["admission"]["allowed"]:
                    blockers.extend(result["admission"]["reasons"])
                if verify_assets:
                    try:
                        _,actual=fingerprint_assets(row[2])
                        result["asset_status"]="matches" if actual==row[3] else "changed"
                    except (OSError,ValueError,RuntimeError):
                        result["asset_status"]="unavailable"
                if result["asset_status"]!="matches":
                    blockers.append("model_assets_"+result["asset_status"])
    result["package_metadata"]={name:_package(name)["state"] for name in PACKAGES}
    result["ffmpeg_path_detection"]=_tool("ffmpeg")
    if any(v!="detected" for v in result["package_metadata"].values()):
        blockers.append("dependency_metadata_incomplete")
    if result["ffmpeg_path_detection"]!="detected":
        blockers.append("ffmpeg_not_detected")
    # Even a favorable planning snapshot cannot authorize a subsequent worker.
    blockers.extend(["source_bytes_and_duration_unverified","runtime_identity_unverified",
                     "resource_sample_advisory","production_long_worker_integration_pending"])
    return result


def report(data_dir,campaign_id,source_id,**options):
    """Open only an existing compatible database; never initialize or migrate."""
    if not isinstance(campaign_id,str) or not re.fullmatch(r"[0-9a-f]{32}",campaign_id) or (
            not isinstance(source_id,str) or not re.fullmatch(r"[0-9a-f]{64}",source_id)):
        raise ValueError("Invalid source identifier")
    path=Path(data_dir).expanduser()/DB_NAME
    info=path.lstat()
    if not stat.S_ISREG(info.st_mode) or not 0<info.st_size<=MAX_BYTES:
        raise ValueError("Unsupported database file")
    with closing(sqlite3.connect(path.resolve(strict=True).as_uri()+"?mode=ro",uri=True,timeout=1)) as conn:
        conn.execute("PRAGMA trusted_schema=OFF")
        conn.execute("PRAGMA query_only=ON")
        if conn.execute("PRAGMA user_version").fetchone()[0]!=SCHEMA_VERSION:
            raise ValueError("Incompatible database schema")
        return preview(conn,campaign_id,source_id,**options)
