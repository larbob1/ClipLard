"""Bounded, explicit desktop metadata-only discovery scans."""
import os
from pathlib import Path
import time
from uuid import uuid4

from .campaigns import get_campaign
from .campaign_discovery import history
from .desktop_discovery import _scoped,_revision
from .discovery import VIDEO_SUFFIXES
from .media_slots import running_count
from .resources import admission
from .settings import read_settings
from .storage import register_candidate

ENTRY_LIMIT=5000
SECONDS_LIMIT=5


class ScanLimit(OSError):
    pass


def _walk(root,checkpoint):
    """Stream directory entries without materializing unbounded directory lists."""
    pending=[root]
    while pending:
        checkpoint()
        folder=pending.pop()
        if folder.resolve(strict=True)!=folder or folder.is_symlink() or folder.is_junction():
            raise OSError("Folder changed")
        with os.scandir(folder) as entries:
            for entry in entries:
                checkpoint(entry=True)
                path=Path(entry.path)
                if entry.is_symlink() or path.is_junction():
                    continue
                if entry.is_dir(follow_symlinks=False):
                    pending.append(path)
                elif path.suffix.lower() in VIDEO_SUFFIXES and entry.is_file(follow_symlinks=False):
                    if path.resolve(strict=True)!=path:
                        raise OSError("Candidate changed")
                    yield path


def scan_history(conn,campaign_id,source_id):
    _scoped(conn,campaign_id,source_id)
    return {"source_id":source_id,"runs":history(conn,source_id),"publishing_enabled":False}


def bounded_scan(conn,campaign_id,source_id,revision,sample,*,confirmed=False,
                 clock=time.time,monotonic=time.monotonic,entry_limit=ENTRY_LIMIT,
                 seconds_limit=SECONDS_LIMIT):
    if (conn.in_transaction or confirmed is not True or type(entry_limit) is not int or
            not 1<=entry_limit<=ENTRY_LIMIT or type(seconds_limit) is not int or
            not 1<=seconds_limit<=SECONDS_LIMIT):
        raise ValueError("Invalid scan request")
    # Writer lock covers admission and metadata transaction; no persistent slot
    # is needed, and concurrent worker claims cannot pass during the scan.
    with conn:
        conn.execute("BEGIN IMMEDIATE")
        source=_scoped(conn,campaign_id,source_id)
        if revision!=_revision(source) or not source.enabled or get_campaign(conn,campaign_id).paused:
            raise ValueError("Source changed, disabled or campaign paused")
        if conn.execute("SELECT 1 FROM jobs WHERE source_id=? AND state IN ('queued','running')",
                        (source_id,)).fetchone():
            raise ValueError("Active discovery job")
        now=int(clock())
        decision=admission(read_settings(conn),sample,running=running_count(conn,now))
        if not decision["allowed"]:
            return {"source_id":source_id,"run":None,"deferred":True,
                    "reasons":decision["reasons"],"publishing_enabled":False}
        deadline=monotonic()+seconds_limit
        visited=matched=0
        def checkpoint(*,entry=False):
            nonlocal visited
            if entry:
                visited+=1
            if visited>entry_limit or monotonic()>=deadline:
                raise ScanLimit("Scan budget exceeded")
        outcome="completed"
        reasons=[]
        conn.execute("SAVEPOINT bounded_scan")
        try:
            root=Path(source.folder)
            if not root.is_absolute() or root==root.parent:
                raise OSError("Invalid configured folder")
            for path in _walk(root,checkpoint):
                if not source.matches(path.name):
                    continue
                checkpoint()
                if path.resolve(strict=True)!=path or not path.is_file() or path.is_symlink():
                    raise OSError("Candidate changed")
                register_candidate(conn,path)
                conn.execute("INSERT OR IGNORE INTO campaign_candidates VALUES (?,?)",
                             (campaign_id,str(path)))
                matched+=1
            checkpoint()
        except OSError as exc:
            conn.execute("ROLLBACK TO bounded_scan")
            matched=0
            outcome="failed"
            reasons=["scan_budget_exceeded" if isinstance(exc,ScanLimit) else "scan_io_failed"]
        finally:
            conn.execute("RELEASE bounded_scan")
        run={"id":uuid4().hex,"started_at":now,"outcome":outcome,"matched":matched}
        conn.execute("INSERT INTO discovery_runs VALUES (?,?,?,?,?)",
                     (run["id"],source_id,now,outcome,matched))
        return {"source_id":source_id,"run":run,"deferred":False,"reasons":reasons,
                "publishing_enabled":False}
