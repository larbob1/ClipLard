"""Bounded read-only database health report; never opens the migrating storage API.

Inventory compares object types and names, not complete SQL definitions.
"""
from contextlib import closing
from pathlib import Path
import sqlite3
import stat
import time

from .backup import DB_NAME
from .migrations import SCHEMA_VERSION

MAX_BYTES=16*1024**3
MAX_CHECK_SECONDS=3
MAX_OBJECTS=512
MAX_ISSUES=100
EXPECTED_SCHEMA_VERSION=48
# Static, reviewed schema inventory for version 48. No schema creation here.
TABLES=["source_videos","settings","campaigns","campaign_sources","discovery_runs","campaign_candidates","jobs","external_metadata","campaign_external_candidates","local_permissions","transcripts","clip_candidates","rendered_clips","media_slots","crop_plans","media_tasks","workflow_policies","highlight_runs","render_policies","render_runs","transcription_policies","transcription_runs","highlight_deferrals","inspection_runs","long_transcription_runs","long_transcription_windows","local_models","campaign_model_preferences","transcription_cache","transcription_cache_stats","crop_generation_tasks","crop_generation_policies","timeline_revisions","caption_revisions","export_caption_revisions","branding_templates","scheduler_state","scheduler_campaign_schedules","activity_events","mock_accounts","publication_drafts","mock_publication_slots","mock_publication_attempts","metadata_revisions","translation_revisions","synthetic_daily_metrics","synthetic_learning_revisions","media_runtime_attempts","long_window_attempt_evidence","advisory_clip_lineage","advisory_edit_drafts","advisory_caption_revisions","advisory_caption_generation","long_window_execution_observations","local_write_recovery"]
INDEXES=["discovery_runs_source_time","jobs_one_active_source","jobs_ready","transcripts_candidate","clip_candidates_transcript","rendered_clips_reserved_path","rendered_clips_candidate","crop_plans_candidate","media_tasks_active_request","media_tasks_schedule","inspection_runs_source","long_run_one_active","transcription_cache_retention","crop_generation_active_request","crop_generation_schedule","publication_drafts_campaign","mock_slots_campaign_time","media_runtime_started","long_run_campaign_identity","advisory_lineage_history","advisory_lineage_campaign_identity","advisory_edit_draft_history","advisory_draft_campaign_identity","advisory_caption_revision_history"]


def _base(*,expected_version=SCHEMA_VERSION):
    return {"schema_version":1,"expected_database_schema":expected_version,
            "database_schema":None,"status":"incomplete","read_only":True,
            "repair_performed":False,"migration_performed":False,
            "external_file_integrity_checked":False,"publishing_enabled":False,
            "checks":{"schema_inventory":"not_run","quick_check":"not_run",
                      "foreign_keys":"not_run","execution_observations":"not_run"},
            "observation_audit":None,
            "missing_expected_tables":[],"missing_expected_indexes":[],
            "unexpected_object_count":None,"foreign_key_issues_at_least":None,
            "logical_database_bytes":None,"freelist_bytes":None,"reason":None}


def report(data_dir):
    return _report(data_dir)


def _report(data_dir,*,six_kind=False):
    # Explicit staged fixture mode, not a public health command option.
    expected_version=49 if six_kind else SCHEMA_VERSION
    inventory_version=49 if six_kind else EXPECTED_SCHEMA_VERSION
    result=_base(expected_version=expected_version)
    path=Path(data_dir).expanduser()/DB_NAME
    try:
        info=path.lstat()
    except FileNotFoundError:
        return {**result,"status":"missing","reason":"database_missing"}
    except OSError:
        return {**result,"reason":"database_unavailable"}
    if not stat.S_ISREG(info.st_mode) or not 0<info.st_size<=MAX_BYTES:
        return {**result,"reason":"unsupported_database_file"}
    deadline=time.monotonic()+MAX_CHECK_SECONDS
    expired=False
    def progress():
        nonlocal expired
        expired=time.monotonic()>=deadline
        return int(expired)
    try:
        path=path.resolve(strict=True)
        with closing(sqlite3.connect(path.as_uri()+"?mode=ro",uri=True,timeout=1)) as conn:
            conn.set_progress_handler(progress,1000)
            conn.execute("PRAGMA trusted_schema=OFF")
            conn.execute("PRAGMA query_only=ON")
            conn.execute("BEGIN")
            version=conn.execute("PRAGMA user_version").fetchone()[0]
            result["database_schema"]=version
            if version!=expected_version or version!=inventory_version:
                return {**result,"status":"incompatible","reason":"schema_version_mismatch"}
            pages=conn.execute("PRAGMA page_count").fetchone()[0]
            size=conn.execute("PRAGMA page_size").fetchone()[0]
            free=conn.execute("PRAGMA freelist_count").fetchone()[0]
            if not 0<pages*size<=MAX_BYTES or not 0<=free<=pages:
                return {**result,"reason":"unsupported_database_size"}
            result["logical_database_bytes"]=pages*size
            result["freelist_bytes"]=free*size
            # GLOB treats underscore literally, unlike SQL LIKE. SQLite reserves
            # the case-insensitive sqlite_ prefix; retain similarly named user objects.
            objects=conn.execute("""SELECT type,name FROM sqlite_schema
                WHERE lower(name) NOT GLOB 'sqlite_*' LIMIT ?""",(MAX_OBJECTS+1,)).fetchall()
            if len(objects)>MAX_OBJECTS:
                return {**result,"reason":"schema_inventory_limit"}
            expected={("table",name) for name in TABLES}|{("index",name) for name in INDEXES}
            actual=set(objects)
            result["missing_expected_tables"]=[n for n in TABLES if ("table",n) not in actual]
            result["missing_expected_indexes"]=[n for n in INDEXES if ("index",n) not in actual]
            result["unexpected_object_count"]=len(actual-expected)
            result["checks"]["schema_inventory"]="pass" if expected==actual else "fail"
            # Singleton content is a required schema invariant. Keep tokens
            # private and retain the existing diagnostic response shape.
            if ("table","advisory_caption_generation") in actual:
                from .advisory_caption_generation import read_locked
                try:
                    read_locked(conn)
                except (sqlite3.Error,ValueError):
                    result["checks"]["schema_inventory"]="fail"
            if ("table","long_window_execution_observations") in actual:
                from .long_execution_schema import validate_structure
                try:
                    validate_structure(conn)
                except ValueError:
                    result["checks"]["schema_inventory"]="fail"
            if ("table","local_write_recovery") in actual:
                from .local_write_recovery import read_locked
                try:
                    read_locked(conn,six_kind=six_kind)
                except (sqlite3.Error,ValueError):
                    result["checks"]["schema_inventory"]="fail"
            # Never return SQLite's raw messages, row identifiers or foreign table names.
            rows=conn.execute("PRAGMA quick_check(100)").fetchmany(MAX_ISSUES+1)
            result["checks"]["quick_check"]="pass" if rows==[("ok",)] else "fail"
            fk=conn.execute("PRAGMA foreign_key_check").fetchmany(MAX_ISSUES)
            result["foreign_key_issues_at_least"]=len(fk)
            result["checks"]["foreign_keys"]="fail" if fk else "pass"
            # Audit only after structural/SQLite checks succeed. A budget
            # result is incomplete, not a finding of corruption or a pass.
            if all(result["checks"][k]=="pass" for k in ("schema_inventory","quick_check","foreign_keys")):
                from .long_execution_audit import audit_locked
                try:
                    audit=audit_locked(conn,deadline=deadline)
                    result["observation_audit"]=audit
                    if audit["status"]=="complete":
                        result["checks"]["execution_observations"]="pass"
                    else:
                        result["reason"]="check_budget_exceeded"
                except ValueError:
                    result["checks"]["execution_observations"]="fail"
            if "fail" in result["checks"].values():
                result["status"]="issues_detected"
            elif all(v=="pass" for v in result["checks"].values()):
                result["status"]="checks_passed"
            return result
    except (sqlite3.Error,OSError,ValueError):
        result["reason"]="check_budget_exceeded" if expired else "database_check_unavailable"
        if "fail" in result["checks"].values():
            result["status"]="issues_detected"
        return result
