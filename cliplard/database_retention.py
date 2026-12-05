"""Aggregate-only retention review, never a deletion or worker recovery plan."""
from contextlib import closing
from pathlib import Path
import sqlite3
import stat
import time

from .backup import DB_NAME
from .database_health import EXPECTED_SCHEMA_VERSION, MAX_BYTES
from .migrations import SCHEMA_VERSION

MAX_SECONDS=3
MAX_MATCHES=10000
MAX_EPOCH=4102444800

# Fixed SELECT predicates; age is not a disposal criterion. Groups may overlap.
CHECKS=(
    ("old_external_metadata","last_seen","SELECT 1 FROM external_metadata WHERE last_seen<?"),
    ("old_unlinked_external_metadata","last_seen", """SELECT 1 FROM external_metadata m WHERE m.last_seen<?
        AND NOT EXISTS (SELECT 1 FROM campaign_external_candidates c
                        WHERE c.provider=m.provider AND c.source_id=m.source_id)"""),
    ("unlinked_source_records",None,"""SELECT 1 FROM source_videos s
        WHERE NOT EXISTS (SELECT 1 FROM campaign_candidates c WHERE c.path=s.path)"""),
    ("old_cache_entries","last_used","SELECT 1 FROM transcription_cache WHERE last_used<?"),
    ("old_terminal_discovery_jobs","created_at","""SELECT 1 FROM jobs
        WHERE state IN ('completed','failed','cancelled') AND created_at<?"""),
    ("old_terminal_media_tasks","created_at","""SELECT 1 FROM media_tasks
        WHERE state IN ('completed','failed','cancelled') AND created_at<?"""),
    ("old_activity_events","timestamp","SELECT 1 FROM activity_events WHERE timestamp<?"),
    ("old_slots_without_task_links","started_at","""SELECT 1 FROM media_slots s WHERE s.started_at<?
        AND NOT EXISTS (SELECT 1 FROM media_tasks t WHERE t.slot_id=s.id)
        AND NOT EXISTS (SELECT 1 FROM long_transcription_windows w WHERE w.slot_id=s.id)
        AND NOT EXISTS (SELECT 1 FROM crop_generation_tasks g WHERE g.slot_id=s.id)"""),
)


def report(data_dir,*,before):
    if type(before) is not int or not 0<=before<=MAX_EPOCH:
        raise ValueError("Invalid retention cutoff")
    result={"schema_version":1,"database_schema":None,"status":"incomplete",
            "scope":"all_campaigns_and_global_records","before_utc":before,
            "read_only":True,"deletion_performed":False,"recovery_performed":False,
            "media_files_checked":False,"safe_to_delete_verified":False,
            "counts_additive":False,"publishing_enabled":False,"groups":[],"reason":None,
            "limitations":["age_not_disposal_eligibility","task_creation_not_completion_time",
                           "unlinked_sources_may_be_intentional","unlinked_slots_may_be_active_synchronous_workers",
                           "permission_and_provenance_records_preserved","no_reclaimable_bytes_estimate",
                           "partial_counts_not_zero"]}
    deadline=time.monotonic()+MAX_SECONDS
    expired=False
    def progress():
        nonlocal expired
        expired=time.monotonic()>=deadline
        return int(expired)
    try:
        path=Path(data_dir).expanduser()/DB_NAME
        info=path.lstat()
        if not stat.S_ISREG(info.st_mode) or not 0<info.st_size<=MAX_BYTES:
            return {**result,"reason":"unsupported_database_file"}
        with closing(sqlite3.connect(path.resolve(strict=True).as_uri()+"?mode=ro",uri=True,timeout=1)) as conn:
            conn.set_progress_handler(progress,1000)
            conn.execute("PRAGMA trusted_schema=OFF")
            conn.execute("PRAGMA query_only=ON")
            conn.execute("BEGIN")
            version=conn.execute("PRAGMA user_version").fetchone()[0]
            result["database_schema"]=version
            if version!=SCHEMA_VERSION or version!=EXPECTED_SCHEMA_VERSION:
                return {**result,"status":"incompatible","reason":"schema_version_mismatch"}
            for key,age,sql in CHECKS:
                if progress():
                    return {**result,"reason":"check_budget_exceeded"}
                bindings=() if age is None else (before,)
                n=conn.execute("SELECT COUNT(*) FROM ("+sql+" LIMIT ?)",(*bindings,MAX_MATCHES+1)).fetchone()[0]
                if type(n) is not int or not 0<=n<=MAX_MATCHES+1:
                    raise ValueError("Invalid review count")
                result["groups"].append({"group":key,"age_field":age,
                                         "matches_at_least":min(n,MAX_MATCHES),
                                         "count_exact":n<=MAX_MATCHES,
                                         "review_only":True})
            result["status"]="complete"
    except FileNotFoundError:
        result.update(status="missing",reason="database_missing")
    except (sqlite3.Error,OSError,ValueError):
        result["reason"]="check_budget_exceeded" if expired else "retention_preview_unavailable"
    return result
