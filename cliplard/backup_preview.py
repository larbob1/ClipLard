"""Read-only database snapshot preflight; no snapshot or restore is executed."""
from contextlib import closing
from pathlib import Path
import sqlite3
import hashlib
import json
import stat
import shutil

from .backup import DB_NAME, _validate_snapshot
from .migrations import SCHEMA_VERSION

SIDECARS=("-wal","-shm","-journal")
MAX_BYTES=16*1024**3
MAX_SAFE=2**53-1
COUNTS={"campaigns":"campaigns","source_records":"source_videos",
        "transcript_records":"transcripts","clip_records":"rendered_clips",
        "model_records":"local_models","permission_records":"local_permissions"}


def _path(value):
    if not isinstance(value,Path):
        raise ValueError("Expected local path")
    path=value.expanduser()
    if not path.is_absolute():
        path=path.absolute()
    if path.name in ("",".",".."):
        raise ValueError("Invalid snapshot path")
    return path


def _exists(path):
    # Unlike exists(), this detects dangling symlinks and does not hide
    # permission or other filesystem errors.
    try:
        path.lstat()
    except FileNotFoundError:
        return False
    return True


def _destination(path,mode):
    dest=_path(path)
    parent=dest.parent.resolve(strict=True)
    if not parent.is_dir():
        raise ValueError("Destination parent must be a directory")
    dest=parent/dest.name
    if _exists(dest):
        raise FileExistsError("Destination already exists")
    if mode=="backup" and any(_exists(Path(str(dest)+s)) for s in SIDECARS):
        raise FileExistsError("Destination has SQLite sidecars")
    return parent


def _count(value):
    if type(value) is not int or not 0<=value<=MAX_SAFE:
        raise ValueError("Snapshot count out of range")
    return value


def _manifest(source,*,standalone):
    path=_path(source)
    # Reject links to avoid inadvertently inspecting an unexpected file.
    info=path.lstat()
    if not stat.S_ISREG(info.st_mode) or not 0<info.st_size<=MAX_BYTES:
        raise ValueError("Expected bounded regular database file")
    path=path.resolve(strict=True)
    if standalone and any(_exists(Path(str(path)+s)) for s in SIDECARS):
        raise ValueError("Restore preview requires a standalone trusted snapshot")
    with closing(sqlite3.connect(path.as_uri()+"?mode=ro",uri=True,timeout=2)) as conn:
        conn.execute("PRAGMA query_only=ON")
        conn.execute("BEGIN")
        _validate_snapshot(conn)
        return manifest_from_connection(conn)


def manifest_from_connection(conn):
    """Aggregate coverage from the caller-owned consistent snapshot."""
    page_count=_count(conn.execute("PRAGMA page_count").fetchone()[0])
    page_size=_count(conn.execute("PRAGMA page_size").fetchone()[0])
    logical_bytes=page_count*page_size
    if not 0<logical_bytes<=MAX_BYTES:
        raise ValueError("Snapshot exceeds preview limit")
    counts={name:_count(conn.execute("SELECT COUNT(*) FROM "+table).fetchone()[0])
            for name,table in COUNTS.items()}
    active={"media_slots":_count(conn.execute("SELECT COUNT(*) FROM media_slots").fetchone()[0]),
            "running_jobs":_count(conn.execute("SELECT COUNT(*) FROM jobs WHERE state='running'").fetchone()[0]),
            "running_tasks":_count(conn.execute("SELECT COUNT(*) FROM media_tasks WHERE state='running'").fetchone()[0])}
    unpaused=_count(conn.execute("SELECT COUNT(*) FROM campaigns WHERE paused=0").fetchone()[0])
    scheduler=conn.execute("SELECT state FROM scheduler_state WHERE id=1").fetchone()[0]
    if scheduler not in ("stopped","ready","running","stopping","interrupted"):
        raise ValueError("Invalid scheduler state")
    from .long_execution_audit import audit_locked
    observation_audit=audit_locked(conn)
    return {"database_schema":SCHEMA_VERSION,"logical_database_bytes":logical_bytes,
            "observation_audit":observation_audit,
            "record_counts":counts,"active_records":active,"scheduler_state":scheduler,
            "unpaused_campaigns":unpaused,
            "database_only":True,"media_files_included":False,
            "model_files_included":False,"credentials_included":False,
            "external_file_integrity_checked":False}


def _identity(path,*,optional=False,parent=False):
    try:
        s=path.stat()
    except FileNotFoundError:
        if optional:
            return None
        raise
    # Directory mtime changes when unrelated children are created; bind identity only.
    return [s.st_dev,s.st_ino] if parent else [s.st_dev,s.st_ino,s.st_size,s.st_mtime_ns,s.st_ctime_ns]


def preview(source,destination,*,mode):
    if mode not in ("backup","restore"):
        raise ValueError("Invalid preview mode")
    parent=_destination(destination,mode)
    manifest=_manifest(source,standalone=mode=="restore")
    canonical_source=_path(source).resolve(strict=True)
    canonical_destination=parent/_path(destination).name
    binding={"mode":mode,"source":str(canonical_source),"destination":str(canonical_destination),
             "source_identity":_identity(canonical_source),"parent_identity":_identity(parent,parent=True),
             "source_wal":_identity(Path(str(canonical_source)+"-wal"),optional=True),
             "source_journal":_identity(Path(str(canonical_source)+"-journal"),optional=True),
             "manifest":manifest}
    token=hashlib.sha256(json.dumps(binding,sort_keys=True,separators=(",",":")).encode()).hexdigest()
    free=_count(shutil.disk_usage(parent).free)
    # This is a lower-bound planning check, not a reservation or guarantee.
    sufficient=free>=manifest["logical_database_bytes"]
    stopped=not any(manifest["active_records"].values()) and manifest["scheduler_state"]=="stopped"
    eligible=sufficient and stopped and (mode=="backup" or manifest["unpaused_campaigns"]==0)
    return {"schema_version":1,"mode":mode,"preview_only":True,
            "preview_sha256":token,"execution_eligible":eligible,
            "binding_is_not_content_authentication":True,
            "destination_exists":False,"destination_parent_exists":True,
            "available_bytes":free,"estimated_minimum_bytes":manifest["logical_database_bytes"],
            "space_check_passed":sufficient,"destination_reserved":False,
            "source_trust_verified":False,"execution_requires_recheck":True,
            "manifest":manifest,"requires_stopped_worker_review":not stopped,
            "requires_paused_campaign_snapshot":mode=="restore" and manifest["unpaused_campaigns"]>0,
            "publishing_enabled":False}


def backup_preview(data_dir,destination):
    return preview(data_dir.expanduser()/DB_NAME,destination,mode="backup")


def restore_preview(backup_file,new_data_dir):
    return preview(backup_file,new_data_dir,mode="restore")
