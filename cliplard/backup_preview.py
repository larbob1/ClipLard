"""Read-only database snapshot preflight; no snapshot or restore is executed."""
from contextlib import closing
from pathlib import Path
import sqlite3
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
        scheduler=conn.execute("SELECT state FROM scheduler_state WHERE id=1").fetchone()[0]
        if scheduler not in ("stopped","ready","running","stopping","interrupted"):
            raise ValueError("Invalid scheduler state")
        return {"database_schema":SCHEMA_VERSION,"logical_database_bytes":logical_bytes,
                "record_counts":counts,"active_records":active,"scheduler_state":scheduler,
                "database_only":True,"media_files_included":False,
                "model_files_included":False,"credentials_included":False,
                "external_file_integrity_checked":False}


def preview(source,destination,*,mode):
    if mode not in ("backup","restore"):
        raise ValueError("Invalid preview mode")
    parent=_destination(destination,mode)
    manifest=_manifest(source,standalone=mode=="restore")
    free=_count(shutil.disk_usage(parent).free)
    # This is a lower-bound planning check, not a reservation or guarantee.
    sufficient=free>=manifest["logical_database_bytes"]
    return {"schema_version":1,"mode":mode,"preview_only":True,
            "destination_exists":False,"destination_parent_exists":True,
            "available_bytes":free,"estimated_minimum_bytes":manifest["logical_database_bytes"],
            "space_check_passed":sufficient,"destination_reserved":False,
            "source_trust_verified":False,"execution_requires_recheck":True,
            "manifest":manifest,"requires_stopped_worker_review":bool(
                any(manifest["active_records"].values()) or manifest["scheduler_state"] in
                ("running","stopping","interrupted")),
            "publishing_enabled":False}


def backup_preview(data_dir,destination):
    return preview(data_dir.expanduser()/DB_NAME,destination,mode="backup")


def restore_preview(backup_file,new_data_dir):
    return preview(backup_file,new_data_dir,mode="restore")
