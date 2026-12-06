"""Staged read-only ownership fence for a future sequential PCM worker.

This does not reserve, release, launch, recover, transcribe or authorize a
worker. The caller must already own the exact running configured attempt.
Polling checks database state, not full source bytes or live CPU/RAM/VRAM.
"""
from pathlib import Path
import sqlite3
import time

from .campaigns import get_campaign
from .eligibility import _candidate
from .long_execution_receipt import _hex
from .long_transcription import _run,_plan,_eligible,_hash,_encode
from .media_slots import running_count,ResourceDeferred
from .processing_input import _permission,DISK_RESERVE_BYTES
from .resources import admission,ModelMemoryEstimate,GIB
from .settings import read_settings
from .sequential_pcm_spool import _expected


def _owned(conn,run,index,attempt,slot,review):
    row=conn.execute("""SELECT w.state,w.attempts,w.slot_id,s.kind,s.started_at,
        e.state,e.config_sha256,e.review_sha256,e.started_at,e.payload_sha256,e.error_code,
        w.payload_json,w.payload_sha256,w.error_code
        FROM long_transcription_windows w
        LEFT JOIN media_slots s ON s.id=w.slot_id
        LEFT JOIN long_window_attempt_evidence e ON e.run_id=w.run_id
            AND e.window_index=w.window_index AND e.attempt=w.attempts
        WHERE w.run_id=? AND w.window_index=?""",(run["id"],index)).fetchone()
    if (row is None or row[:4]!=("running",attempt,slot,"transcribe")
            or row[5:8]!=("running",run["config_sha256"],review)
            or row[4]!=row[8] or type(row[4]) is not int
            or any(value is not None for value in row[9:])):
        raise ValueError("Sequential PCM attempt ownership changed")
    return row


class _Fence:
    def __init__(self,conn,run,index,attempt,slot,review,owned,permission,candidate,settings,cap,clock):
        self._conn=conn
        self._run=run
        self._selection=(index,attempt,slot,review)
        self._owned=owned
        self._permission=permission
        self._candidate=candidate
        self._settings=settings
        self._cap=cap
        self._clock=clock
        self._stopped=False

    def _check_locked(self):
        conn,run=self._conn,self._run
        now=int(self._clock())
        cid,path=run["campaign_id"],run["path"]
        permission=_permission(conn,cid,path)
        if (_run(conn,cid,run["id"])!=run or get_campaign(conn,cid).paused
                or permission!=self._permission or permission is None
                or permission[3] or now<permission[1]
                or (permission[2] is not None and now>=permission[2])
                or _candidate(conn,cid,path)!=self._candidate
                or _owned(conn,run,*self._selection)!=self._owned
                or read_settings(conn)!=self._settings
                or not 1<=running_count(conn,now)<=self._cap):
            raise ValueError("Sequential PCM ownership or policy changed")

    def check(self,*,full=False):
        """Fresh read snapshot, never adopt or roll back a caller transaction."""
        if self._stopped or self._conn.in_transaction:
            self._stopped=True
            raise ValueError("Sequential PCM fence unavailable")
        conn=self._conn
        try:
            conn.execute("BEGIN")
            try:
                self._check_locked()
                if full:
                    _eligible(conn,self._run,self._clock)
            finally:
                conn.rollback()
            # Full source hashing can take time. Re-read current metadata
            # outside the earlier snapshot before accepting the boundary.
            if full:
                self.check()
        except (sqlite3.Error,OSError,ValueError):
            self._stopped=True
            raise

    def cancelled(self):
        """Cooperative decoder poll on the owning thread; failure is sticky."""
        try:
            self.check()
        except (sqlite3.Error,OSError,ValueError):
            return True
        return False

    def check_snapshot_identity(self,identity):
        """Reconcile already verified snapshot bytes, not an untrusted path."""
        self.check(full=True)
        if (type(identity) is not dict or set(identity)!={"source_sha256","source_size_bytes"}
                or identity["source_sha256"]!=self._permission[0]
                or type(identity["source_size_bytes"]) is not int
                or identity["source_size_bytes"]!=self._candidate[0]):
            self._stopped=True
            raise ValueError("Sequential PCM source snapshot differs")


def pin_owned_spool(conn,campaign_id,run_id,index,*,attempt,slot,review,byte_budget,
                    sample,memory_estimate,confirmed=False,clock=time.time):
    """Pin an existing configured reservation without performing any work.

    Admission re-evaluates the supplied measurement excluding the exact
    already-owned slot. The disk lower bound includes a source copy, full
    PCM spool and reserve above the configured free-space floor. This is
    not a live measurement or global disk reservation.
    """
    if (confirmed is not True or conn.in_transaction
            or not all(_hex(v,32) for v in (campaign_id,run_id,slot))
            or not _hex(review,64) or type(index) is not int
            or type(attempt) is not int or not 1<=attempt<=3):
        raise ValueError("Explicit owned sequential PCM attempt required")
    conn.execute("BEGIN")
    try:
        run=_run(conn,campaign_id,run_id)
        if (run["simulated"]!=0 or run["provider"]!="faster-whisper"
                or not 0<=index<len(_plan(run))
                or not isinstance(memory_estimate,ModelMemoryEstimate)
                or memory_estimate.config_sha256!=run["config_sha256"]
                or memory_estimate.device!=run["device"]):
            raise ValueError("Sequential PCM attempt configuration differs")
        size=_expected(run["total_ms"],byte_budget)
        owned=_owned(conn,run,index,attempt,slot,review)
        _eligible(conn,run,clock)
        permission=_permission(conn,campaign_id,run["path"])
        candidate=_candidate(conn,campaign_id,run["path"])
        if (permission is None or candidate is None or permission[3]
                or _hash(_encode(permission))!=run["permission_sha256"]
                or type(candidate[0]) is not int or not 1<=candidate[0]<=2*1024**3):
            raise ValueError("Sequential PCM source unavailable")
        settings=read_settings(conn)
        running=running_count(conn,int(clock()))
        if running<1:
            raise ValueError("Sequential PCM reservation missing")
        decision=admission(settings,sample,running=running-1,requires_gpu=run["device"]=="cuda",
                           memory_estimate=memory_estimate)
        reasons=list(decision["reasons"])
        if (sample.free_disk_bytes is not None and sample.free_disk_bytes<
                settings["min_free_disk_gb"]*GIB+candidate[0]+size+DISK_RESERVE_BYTES):
            reasons.append("sequential_spool_disk_low")
        if reasons:
            raise ResourceDeferred(reasons)
        fence=_Fence(conn,run,index,attempt,slot,review,owned,permission,candidate,settings,
                     decision["worker_limit"],clock)
    finally:
        conn.rollback()
    fence.check()
    return fence
