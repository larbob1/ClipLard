"""Consistent local SQLite snapshots; restore only into a new data directory."""
from contextlib import closing
import os
from pathlib import Path
import sqlite3

from .migrations import SCHEMA_VERSION
from .settings import read_settings
from .campaigns import list_campaigns

DB_NAME = "cliplard.sqlite3"


def _validate_snapshot(conn: sqlite3.Connection, *, six_kind=False) -> None:
    # Explicit staged mode for schema 49 fixture validation only.
    expected_version = 49 if six_kind else SCHEMA_VERSION
    conn.execute("PRAGMA trusted_schema = OFF")
    if conn.execute("PRAGMA user_version").fetchone()[0] != expected_version:
        raise ValueError("Backup requires the current ClipLard schema")
    if conn.execute("PRAGMA quick_check").fetchall() != [("ok",)]:
        raise ValueError("Database integrity check failed")
    conn.execute("SELECT path, size_bytes, mtime_ns, rights_status FROM source_videos LIMIT 0")
    read_settings(conn)
    list_campaigns(conn)
    conn.execute("SELECT id, campaign_id, folder, include_json, exclude_json, enabled FROM campaign_sources LIMIT 0")
    conn.execute("SELECT id, source_id, started_at, outcome, matched FROM discovery_runs LIMIT 0")
    conn.execute("SELECT campaign_id, path FROM campaign_candidates LIMIT 0")
    conn.execute("SELECT id, source_id, state, priority, created_at, available_at, attempts, max_attempts, lease_token, lease_until FROM jobs LIMIT 0")
    conn.execute("SELECT provider, source_id, creator_id, title, description, duration_seconds, first_seen, last_seen FROM external_metadata LIMIT 0")
    conn.execute("SELECT campaign_id, provider, source_id FROM campaign_external_candidates LIMIT 0")
    conn.execute("SELECT campaign_id,path,sha256,evidence,recorded_at,expires_at,revoked FROM local_permissions LIMIT 0")
    conn.execute("SELECT id,campaign_id,path,source_sha256,provider,model,simulated,audio_ms,created_at,payload_json FROM transcripts LIMIT 0")
    conn.execute("SELECT id,transcript_id,transcript_sha256,source_sha256,start_ms,end_ms,score,method,settings_json,state,created_at,reviewed_at FROM clip_candidates LIMIT 0")
    conn.execute("SELECT id,candidate_id,path,source_sha256,transcript_sha256,reviewed_at,output_sha256,size_bytes,duration_seconds,width,height,profile,created_at,state,caption_sha256,export_token,export_until,reconciled_at,crop_plan_sha256 FROM rendered_clips LIMIT 0")
    conn.execute("SELECT id,kind,started_at FROM media_slots LIMIT 0")
    conn.execute("SELECT id,candidate_id,sha256,payload_json,created_at FROM crop_plans LIMIT 0")
    conn.execute("SELECT id,campaign_id,kind,request_json,request_sha256,state,priority,attempts,created_at,slot_id,result_id FROM media_tasks LIMIT 0")
    conn.execute("SELECT campaign_id,enabled,min_ms,target_ms,max_ms,candidate_limit FROM workflow_policies LIMIT 0")
    conn.execute("SELECT transcript_id,task_id,transcript_sha256,settings_json,candidate_ids_json,created_at FROM highlight_runs LIMIT 0")
    conn.execute("SELECT campaign_id,enabled,folder,profile,allow_cpu_fallback,cursor FROM render_policies LIMIT 0")
    conn.execute("SELECT candidate_id,task_id,created_at FROM render_runs LIMIT 0")
    conn.execute("SELECT campaign_id,enabled,seconds,device,cursor FROM transcription_policies LIMIT 0")
    conn.execute("SELECT campaign_id,path,permission_sha256,task_id,created_at FROM transcription_runs LIMIT 0")
    conn.execute("SELECT task_id,visits FROM highlight_deferrals LIMIT 0")
    conn.execute("SELECT id,campaign_id,path,source_sha256,permission_sha256,started_at,finished_at,state,error_code,duration_seconds,width,height,frame_rate,has_audio FROM inspection_runs LIMIT 0")
    conn.execute("SELECT id,campaign_id,path,permission_sha256,provider,model,config_sha256,simulated,device,total_ms,core_ms,context_ms,created_at FROM long_transcription_runs LIMIT 0")
    conn.execute("SELECT run_id,window_index,state,attempts,slot_id,error_code,payload_json,payload_sha256 FROM long_transcription_windows LIMIT 0")
    conn.execute("SELECT id,label,directory,assets_sha256,manifest_json,registered_at FROM local_models LIMIT 0")
    conn.execute("SELECT campaign_id,model_id,config_json,config_sha256,updated_at FROM campaign_model_preferences LIMIT 0")
    conn.execute("SELECT cache_key,campaign_id,run_id,window_index,payload_sha256,created_at,last_used FROM transcription_cache LIMIT 0")
    conn.execute("SELECT campaign_id,hits,misses FROM transcription_cache_stats LIMIT 0")
    conn.execute("SELECT id,campaign_id,candidate_id,request_json,request_sha256,state,attempts,slot_id,plan_id,created_at FROM crop_generation_tasks LIMIT 0")
    conn.execute("SELECT campaign_id,enabled,model_sha256,interval_ms,cursor FROM crop_generation_policies LIMIT 0")
    conn.execute("SELECT candidate_id,revision,payload_json,payload_sha256,created_at FROM timeline_revisions LIMIT 0")
    conn.execute("SELECT candidate_id,revision,payload_json,payload_sha256,created_at,approved_at FROM caption_revisions LIMIT 0")
    conn.execute("SELECT clip_id,candidate_id,revision,revision_sha256 FROM export_caption_revisions LIMIT 0")
    conn.execute("SELECT campaign_id,template_id,revision,payload_json,payload_sha256,created_at FROM branding_templates LIMIT 0")
    conn.execute("SELECT id,state,cursor,token,campaign_id,revision FROM scheduler_state LIMIT 0")
    if conn.execute("SELECT COUNT(*) FROM scheduler_state WHERE id=1").fetchone()[0]!=1:
        raise ValueError("Missing scheduler state")
    conn.execute("SELECT campaign_id,revision,payload_json,payload_sha256,last_dispatch FROM scheduler_campaign_schedules LIMIT 0")
    conn.execute("SELECT slot,sequence,timestamp,event,severity,category FROM activity_events LIMIT 0")
    conn.execute("SELECT id,platform,state,revision,updated_at,expires_at FROM mock_accounts LIMIT 0")
    conn.execute("SELECT id,campaign_id,clip_id,account_id,payload_json,payload_sha256,provenance_sha256,created_at FROM publication_drafts LIMIT 0")
    conn.execute("SELECT draft_id,campaign_id,account_id,scheduled_at,timezone,spacing_seconds,created_at FROM mock_publication_slots LIMIT 0")
    conn.execute("SELECT draft_id,attempt,idempotency_key,state,started_at,updated_at,retry_at FROM mock_publication_attempts LIMIT 0")
    conn.execute("SELECT candidate_id,platform,revision,payload_json,payload_sha256,created_at,approved_at FROM metadata_revisions LIMIT 0")
    conn.execute("SELECT clip_id,target_language,revision,payload_json,payload_sha256,created_at,approved_at FROM translation_revisions LIMIT 0")
    conn.execute("SELECT draft_id,day_utc,payload_json,payload_sha256,imported_at FROM synthetic_daily_metrics LIMIT 0")
    conn.execute("SELECT campaign_id,revision,semantic,action,evidence_json,evidence_sha256,created_at FROM synthetic_learning_revisions LIMIT 0")
    conn.execute("SELECT task_id,attempt,started_at,state,elapsed_ms FROM media_runtime_attempts LIMIT 0")
    conn.execute("SELECT run_id,window_index,attempt,config_sha256,review_sha256,started_at,state,payload_sha256,error_code FROM long_window_attempt_evidence LIMIT 0")
    conn.execute("""SELECT lineage_sha256,campaign_id,run_id,journal_sha256,review_sha256,proposal_sha256,
        attempt_evidence_sha256,config_sha256,permission_sha256,clip_transcript_sha256,simulated,complete_evidence,
        source_audio_ms,source_start_ms,source_end_ms,clip_audio_ms,segment_count,word_count,recorded_at
        FROM advisory_clip_lineage LIMIT 0""")
    conn.execute("SELECT draft_sha256,campaign_id,lineage_sha256,recipe_json,recorded_at FROM advisory_edit_drafts LIMIT 0")
    conn.execute("SELECT record_sha256,campaign_id,lineage_sha256,draft_sha256,revision_sha256,record_json,recorded_at FROM advisory_caption_revisions LIMIT 0")
    from .advisory_caption_generation import read_state
    read_state(conn)
    from .long_execution_schema import validate_structure
    validate_structure(conn)
    from .local_write_recovery import read_state as read_recovery_state
    read_recovery_state(conn,six_kind=six_kind)
    if conn.execute("PRAGMA foreign_key_check").fetchone() is not None:
        raise ValueError("Database references failed validation")


def _copy_snapshot(source: Path, destination: Path, *, validate_copy=None, rotate_generation=False, six_kind=False) -> dict:
    # Never create a missing source database and never replace a destination.
    source = source.expanduser().resolve(strict=True)
    destination = destination.expanduser().absolute()
    if not source.is_file():
        raise ValueError("Source must be a database file")
    for suffix in ("-wal", "-shm", "-journal"):
        sidecar = Path(str(destination) + suffix)
        if sidecar.exists() or sidecar.is_symlink():
            raise FileExistsError("Destination has SQLite sidecars")
    fd = os.open(destination, os.O_CREAT | os.O_EXCL | os.O_WRONLY, 0o600)
    os.close(fd)
    try:
        with closing(sqlite3.connect(source.as_uri() + "?mode=ro", uri=True)) as src:
            with closing(sqlite3.connect(destination)) as dst:
                src.backup(dst)
                dst.execute("PRAGMA journal_mode=DELETE")
                with dst:
                    dst.execute("BEGIN IMMEDIATE" if rotate_generation else "BEGIN")
                    _validate_snapshot(dst,six_kind=six_kind)
                    from .long_execution_audit import audit_locked
                    audit=audit_locked(dst)
                    if validate_copy is not None:
                        validate_copy(dst)
                    if rotate_generation:
                        from .advisory_caption_generation import read_locked,advance_locked
                        current,_,_=read_locked(dst)
                        advance_locked(dst,current)
                        from .local_write_recovery import rotate_restored_locked
                        rotate_restored_locked(dst,six_kind=six_kind)
                        _validate_snapshot(dst,six_kind=six_kind)
        return audit
    except BaseException:
        # Only clean up the new destination that this call reserved.
        destination.unlink(missing_ok=True)
        raise


def backup_database(data_dir: Path, destination: Path, *, validate_copy=None) -> dict:
    return _copy_snapshot(data_dir.expanduser() / DB_NAME, destination, validate_copy=validate_copy)


def restore_database(backup_file: Path, new_data_dir: Path, *, validate_copy=None) -> dict:
    # Existing application directories are never touched, even if empty.
    new_data_dir = new_data_dir.expanduser()
    new_data_dir.mkdir(mode=0o700)
    try:
        return _copy_snapshot(backup_file, new_data_dir / DB_NAME, validate_copy=validate_copy, rotate_generation=True)
    except BaseException:
        # Do not recursively delete any contents.
        try:
            new_data_dir.rmdir()
        except OSError:
            pass
        raise
