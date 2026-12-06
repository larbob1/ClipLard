"""Persistent, permission-bound long transcription journal.

Internal worker API: trusted callers supply an immutable configuration digest,
provider and executable. Model asset fingerprinting is a separate prerequisite
for a production CLI worker. Simulated results remain explicitly labelled.
"""
import hashlib
import json
from pathlib import Path
import re
import time
from uuid import uuid4

from .campaigns import get_campaign
from .desktop_permissions import _resolve
from .eligibility import local_processing_eligibility
from .processing_input import _permission,verified_input,_verified_input_observed
from .media_slots import running_count,ResourceDeferred
from .resources import admission
from .settings import read_settings
from .media_tools import _tool
from .segmented_audio import plan_windows,transcribe_window,merge_windows,_transcribe_window_observed
from .long_execution_receipt import KIND,canonical_identity,observation_sha256
from .transcript_reader import decode_transcript
from .transcription_cache import cache_key,lookup as cache_lookup,record as cache_record

RUN_FIELDS=("id","campaign_id","path","permission_sha256","provider","model","config_sha256",
            "simulated","device","total_ms","core_ms","context_ms","created_at")
MAX_PAYLOAD=4*1024**2
MAX_RUN_PAYLOAD=16*1024**2


def _encode(value):
    return json.dumps(value,sort_keys=True,separators=(",",":"),ensure_ascii=False,allow_nan=False)


def _hash(value):
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def _identity(provider,model,simulated,device,config_sha256):
    if (any(not isinstance(v,str) or not v.strip() or len(v)>200 for v in (provider,model))
            or type(simulated) is not bool or device not in ("cpu","cuda")
            or not isinstance(config_sha256,str) or not re.fullmatch(r"[0-9a-f]{64}",config_sha256)
            or (provider=="fixture" and not simulated)):
        raise ValueError("Invalid provider configuration")
    return provider,model,config_sha256,int(simulated),device


def _run(conn,campaign_id,run_id):
    row=conn.execute("SELECT * FROM long_transcription_runs WHERE campaign_id=? AND id=?",
                     (campaign_id,run_id)).fetchone()
    if row is None:
        raise ValueError("Unknown transcription run")
    return dict(zip(RUN_FIELDS,row))


def _plan(run):
    return plan_windows(run["total_ms"],core_ms=run["core_ms"],context_ms=run["context_ms"])


def _eligible(conn,run,clock):
    cid,path=run["campaign_id"],run["path"]
    if (get_campaign(conn,cid).paused or _hash(_encode(_permission(conn,cid,path)))!=run["permission_sha256"]
            or local_processing_eligibility(conn,cid,path,now=int(clock()))!="eligible"):
        raise ValueError("Permission or source changed")


def create_run(conn,campaign_id,source_id,*,total_ms,provider,model,simulated,device,config_sha256,
               core_ms=300000,context_ms=2000,confirmed=False,clock=time.time):
    if conn.in_transaction or confirmed is not True:
        raise ValueError("Explicit run confirmation required")
    windows=plan_windows(total_ms,core_ms=core_ms,context_ms=context_ms)
    identity=_identity(provider,model,simulated,device,config_sha256)
    with conn:
        conn.execute("BEGIN IMMEDIATE")
        identifier=_create_locked(conn,campaign_id,source_id,windows,identity,total_ms,core_ms,context_ms,clock)
    return run_status(conn,campaign_id,identifier)


def _create_locked(conn,campaign_id,source_id,windows,identity,total_ms,core_ms,context_ms,clock):
    if not conn.in_transaction:
        raise ValueError("Run creation requires writer transaction")
    path=_resolve(conn,campaign_id,source_id)
    permission=_permission(conn,campaign_id,path)
    if get_campaign(conn,campaign_id).paused or local_processing_eligibility(
            conn,campaign_id,path,now=int(clock()))!="eligible":
        raise ValueError("Source not eligible")
    identifier=uuid4().hex
    conn.execute("INSERT INTO long_transcription_runs VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)",
                 (identifier,campaign_id,path,_hash(_encode(permission)),*identity,total_ms,core_ms,context_ms,int(clock())))
    conn.executemany("INSERT INTO long_transcription_windows(run_id,window_index,state) VALUES (?,?,'queued')",
                     ((identifier,w.index) for w in windows))
    return identifier


def create_configured_run(conn,campaign_id,source_id,*,total_ms,expected_config_sha256,
                          core_ms=300000,context_ms=2000,confirmed=False,clock=time.time):
    """Explicit queued plan using freshly checked registered model bytes.

    Duration is caller-supplied; no decoder, provider import, resource claim or
    runtime fingerprint. A queued plan is not authorization to execute it.
    """
    from .local_models import preference,verified_preference,_row
    if conn.in_transaction or confirmed is not True or not isinstance(expected_config_sha256,str) or not re.fullmatch(
            r"[0-9a-f]{64}",expected_config_sha256):
        raise ValueError("Explicit configured run confirmation required")
    windows=plan_windows(total_ms,core_ms=core_ms,context_ms=context_ms)
    selected=preference(conn,campaign_id)["preference"]
    if selected is None or selected["config_sha256"]!=expected_config_sha256:
        raise ValueError("Model configuration changed; review again")
    row=_row(conn,selected["model_id"])
    config,digest=verified_preference(conn,campaign_id)
    if digest!=expected_config_sha256:
        raise ValueError("Model configuration changed; review again")
    identity=_identity("faster-whisper",config.model_label,False,config.device,digest)
    with conn:
        conn.execute("BEGIN IMMEDIATE")
        if preference(conn,campaign_id)["preference"]!=selected or _row(conn,row[0])!=row:
            raise ValueError("Model preference or registration changed")
        identifier=_create_locked(conn,campaign_id,source_id,windows,identity,total_ms,core_ms,context_ms,clock)
    result=run_status(conn,campaign_id,identifier)
    return {**result,"config_sha256":digest,"duration_verified":False,"runtime_verified":False,
            "worker_started":False,"launch_authorized":False}


def run_status(conn,campaign_id,run_id):
    if conn.in_transaction:
        raise ValueError("Status requires idle connection")
    with conn:
        conn.execute("BEGIN")
        run=_run(conn,campaign_id,run_id)
        windows=_plan(run)
        rows=conn.execute("""SELECT window_index,state,attempts,error_code FROM long_transcription_windows
            WHERE run_id=? ORDER BY window_index""",(run_id,)).fetchall()
        if [r[0] for r in rows]!=list(range(len(windows))):
            raise ValueError("Window journal mismatch")
        items=[{"index":i,"state":state,"attempts":attempts,"error_code":error,
                "core_start_ms":windows[i].core_start_ms,"core_end_ms":windows[i].core_end_ms}
               for i,state,attempts,error in rows]
    covered=sum(x["core_end_ms"]-x["core_start_ms"] for x in items if x["state"]=="completed")
    return {"id":run_id,"campaign_id":campaign_id,"total_ms":run["total_ms"],"completed_core_ms":covered,
            "complete":all(x["state"]=="completed" for x in items),"simulated":bool(run["simulated"]),
            "windows":items,"publishing_enabled":False}


def _finish(conn,run_id,index,slot,*,payload=None,error=None,require_evidence=False):
    state="completed" if error is None else "failed"
    if conn.execute("""UPDATE long_transcription_windows SET state=?,slot_id=NULL,error_code=?,payload_json=?,payload_sha256=?
        WHERE run_id=? AND window_index=? AND state='running' AND slot_id=?""",
        (state,error,payload,_hash(payload) if payload is not None else None,run_id,index,slot)).rowcount!=1:
        raise ValueError("Window ownership changed")
    attempt=conn.execute("SELECT attempts FROM long_transcription_windows WHERE run_id=? AND window_index=?",
                         (run_id,index)).fetchone()[0]
    evidence=conn.execute("SELECT state FROM long_window_attempt_evidence WHERE run_id=? AND window_index=? AND attempt=?",
                          (run_id,index,attempt)).fetchone()
    if evidence is None:
        if require_evidence:
            raise ValueError("Experimental attempt evidence missing")
    else:
        if evidence[0]!="running":
            raise ValueError("Experimental attempt evidence already closed")
        evidence_state="interrupted" if error=="interrupted" else state
        conn.execute("""UPDATE long_window_attempt_evidence SET state=?,payload_sha256=?,error_code=?
            WHERE run_id=? AND window_index=? AND attempt=? AND state='running'""",
            (evidence_state,_hash(payload) if payload is not None else None,error,run_id,index,attempt))
    conn.execute("DELETE FROM media_slots WHERE id=?",(slot,))


def _check_window_claim(conn,campaign_id,run_id,index,expected_attempts=None):
    """Check run ownership and target eligibility within the writer transaction."""
    row=conn.execute("""SELECT EXISTS(SELECT 1 FROM long_transcription_windows active
            WHERE active.run_id=r.id AND active.state='running'),w.state,w.attempts
        FROM long_transcription_runs r LEFT JOIN long_transcription_windows w
            ON w.run_id=r.id AND w.window_index=?
        WHERE r.id=? AND r.campaign_id=?""",(index,run_id,campaign_id)).fetchone()
    if row is not None and row[0]:
        raise ResourceDeferred(("run_active",))
    if row is None or row[1]!="queued" or row[2]>=3 or (expected_attempts is not None and row[2]!=expected_attempts):
        raise ValueError("Window not claimable")


def _observation_context(run,window,attempt,review,payload):
    return {"schema_version":1,"kind":KIND,"campaign_id":run["campaign_id"],"run_id":run["id"],
            "window_index":window.index,"attempt":attempt,"source_audio_ms":run["total_ms"],
            "start_ms":window.start_ms,"end_ms":window.end_ms,
            "core_start_ms":window.core_start_ms,"core_end_ms":window.core_end_ms,
            "permission_sha256":run["permission_sha256"],"config_sha256":run["config_sha256"],
            "runtime_review_sha256":review,"device":run["device"],"payload_sha256":_hash(payload)}


def _capture_configured_payload(conn,run,window,attempt,ffmpeg,provider,guard,clock):
    """Internal attempt-local capture; never accept an observation from the caller."""
    if run["simulated"]!=0 or run["provider"]!="faster-whisper":
        raise ValueError("Configured observation requires experimental provider")
    with _verified_input_observed(conn,run["campaign_id"],Path(run["path"]),clock=clock) as (snapshot,source):
        _eligible(conn,run,clock)
        guard.check_snapshot(snapshot)
        result,pcm=_transcribe_window_observed(ffmpeg,snapshot,window,provider)
        payload=_encode(result.to_dict())
        if len(payload.encode("utf-8"))>MAX_PAYLOAD:
            raise ValueError("Window transcript exceeds limit")
        fields=canonical_identity({**source,**pcm,**_observation_context(run,window,attempt,guard.digest,payload)})
        digest=observation_sha256(fields)
    return payload,fields,digest


def _check_observation_locked(conn,run,window,attempt,slot,review,payload,fields,digest):
    """Reconcile ephemeral observation with current owned attempt before finish.

    No runtime/seek attestation. Receipt insertion shares the writer
    transaction and existing atomic payload completion.
    """
    if not conn.in_transaction:
        raise ValueError("Observation reconciliation requires transaction")
    current=_run(conn,run["campaign_id"],run["id"])
    row=conn.execute("""SELECT w.state,w.attempts,w.slot_id,s.kind,
        e.state,e.config_sha256,e.review_sha256,e.started_at,s.started_at,e.payload_sha256,e.error_code
        FROM long_transcription_windows w
        LEFT JOIN media_slots s ON s.id=w.slot_id
        LEFT JOIN long_window_attempt_evidence e ON e.run_id=w.run_id
            AND e.window_index=w.window_index AND e.attempt=w.attempts
        WHERE w.run_id=? AND w.window_index=?""",(run["id"],window.index)).fetchone()
    permission=_permission(conn,run["campaign_id"],run["path"])
    if (current!=run or current["simulated"]!=0 or current["provider"]!="faster-whisper"
            or row is None or row[:7]!=("running",attempt,slot,"transcribe","running",run["config_sha256"],review)
            or row[7]!=row[8] or row[9:]!=(None,None)
            or permission is None or permission[3] or _hash(_encode(permission))!=run["permission_sha256"]
            or fields is None or observation_sha256(fields)!=digest
            or fields["source_sha256"]!=permission[0]
            or any(fields[k]!=v for k,v in _observation_context(run,window,attempt,review,payload).items())):
        raise ValueError("Execution observation or attempt ownership changed")


def work_window(conn,campaign_id,run_id,index,ffmpeg,provider,sample,*,config_sha256,device,
                confirmed=False,clock=time.time,runtime_sha256=None,expected_attempts=None,
                memory_estimate=None,execution_guard=None):
    if (conn.in_transaction or confirmed is not True or type(index) is not int
            or (expected_attempts is not None and (type(expected_attempts) is not int or not 0<=expected_attempts<3))
            or (execution_guard is not None and (runtime_sha256 is not None or expected_attempts is None
                or not isinstance(execution_guard.digest,str) or not re.fullmatch(r"[0-9a-f]{64}",execution_guard.digest)))
            or (memory_estimate is not None and memory_estimate.config_sha256!=config_sha256)):
        raise ValueError("Explicit window execution required")
    _tool(ffmpeg)
    identity=_identity(provider.name,provider.model,provider.simulated,device,config_sha256)
    with conn:
        conn.execute("BEGIN IMMEDIATE")
        run=_run(conn,campaign_id,run_id)
        windows=_plan(run)
        if not 0<=index<len(windows) or identity!=tuple(run[k] for k in ("provider","model","config_sha256","simulated","device")):
            raise ValueError("Window or provider configuration changed")
        _check_window_claim(conn,campaign_id,run_id,index,expected_attempts)
        if execution_guard is not None:
            execution_guard.check_locked(run)
        _eligible(conn,run,clock)
        now=int(clock())
        decision=admission(read_settings(conn),sample,running=running_count(conn,now),requires_gpu=device=="cuda",
                           memory_estimate=memory_estimate)
        if not decision["allowed"]:
            raise ResourceDeferred(decision["reasons"])
        key=None if runtime_sha256 is None else cache_key(run,windows[index],runtime_sha256)
        cached=None if key is None else cache_lookup(conn,campaign_id,key,windows[index],now)
        if cached is not None:
            size=conn.execute("SELECT COALESCE(SUM(length(CAST(payload_json AS BLOB))),0) FROM long_transcription_windows WHERE run_id=?",(run_id,)).fetchone()[0]
            if size+len(cached.encode("utf-8"))>MAX_RUN_PAYLOAD:
                raise ValueError("Run payload exceeds limit")
            _eligible(conn,run,clock)
            conn.execute("""UPDATE long_transcription_windows SET state='completed',attempts=attempts+1,
                payload_json=?,payload_sha256=? WHERE run_id=? AND window_index=?""",
                (cached,_hash(cached),run_id,index))
            conn.commit()
            return run_status(conn,campaign_id,run_id)
        slot=uuid4().hex
        conn.execute("INSERT INTO media_slots VALUES (?,'transcribe',?)",(slot,now))
        conn.execute("""UPDATE long_transcription_windows SET state='running',attempts=attempts+1,slot_id=?
            WHERE run_id=? AND window_index=?""",(slot,run_id,index))
        if execution_guard is not None:
            conn.execute("""INSERT INTO long_window_attempt_evidence
                (run_id,window_index,attempt,config_sha256,review_sha256,started_at,state)
                VALUES (?,?,?,?,?,?,'running')""",
                (run_id,index,expected_attempts+1,config_sha256,execution_guard.digest,now))
    payload=None
    observation=observation_digest=None
    error=None
    try:
        if execution_guard is not None:
            payload,observation,observation_digest=_capture_configured_payload(
                conn,run,windows[index],expected_attempts+1,ffmpeg,provider,execution_guard,clock)
        else:
            with verified_input(conn,campaign_id,Path(run["path"]),clock=clock) as snapshot:
                _eligible(conn,run,clock)
                result=transcribe_window(ffmpeg,snapshot,windows[index],provider)
                payload=_encode(result.to_dict())
                if len(payload.encode("utf-8"))>MAX_PAYLOAD:
                    raise ValueError("Window transcript exceeds limit")
    except (ValueError,OSError,RuntimeError):
        error="window_failed"
    # Unexpected termination leaves the reservation for confirmed recovery.
    with conn:
        conn.execute("BEGIN IMMEDIATE")
        try:
            _eligible(conn,run,clock)
        except (ValueError,OSError):
            error="source_changed"
        if execution_guard is not None and error is None:
            try:
                execution_guard.check_locked(_run(conn,campaign_id,run_id))
                # The storage helper reconciles observation and attempt inside
                # its savepoint, after the configured registration fence.
            except (ValueError,OSError):
                error="window_failed"
        size=conn.execute("SELECT COALESCE(SUM(length(CAST(payload_json AS BLOB))),0) FROM long_transcription_windows WHERE run_id=?",(run_id,)).fetchone()[0]
        if payload is not None and size+len(payload.encode("utf-8"))>MAX_RUN_PAYLOAD:
            error="window_failed"
        if execution_guard is not None and error is None:
            # Local import avoids a circular dependency. Database failures
            # roll back completion, leaving the running slot for recovery.
            from .long_execution_storage import _finish_observed_locked
            try:
                _finish_observed_locked(conn,run,windows[index],expected_attempts+1,slot,
                    execution_guard.digest,payload,observation,observation_digest,clock=clock)
            except (ValueError,OSError):
                error="window_failed"
        if execution_guard is None or error is not None:
            _finish(conn,run_id,index,slot,payload=payload if error is None else None,error=error,
                    require_evidence=execution_guard is not None)
        if error is None and key is not None:
            cache_record(conn,campaign_id,key,run_id,index,max(now,int(clock())))
    return run_status(conn,campaign_id,run_id)


def control_window(conn,campaign_id,run_id,index,action,*,expected_attempts,confirmed=False,clock=time.time):
    if (conn.in_transaction or confirmed is not True or type(index) is not int or
            type(expected_attempts) is not int or action not in ("retry","recover_stopped")):
        raise ValueError("Explicit window control confirmation required")
    with conn:
        conn.execute("BEGIN IMMEDIATE")
        run=_run(conn,campaign_id,run_id)
        row=conn.execute("SELECT state,attempts,slot_id FROM long_transcription_windows WHERE run_id=? AND window_index=?",
                         (run_id,index)).fetchone()
        if row is None or row[1]!=expected_attempts:
            raise ValueError("Window changed")
        if action=="recover_stopped":
            if row[0]!="running":
                raise ValueError("No interrupted reservation")
            _finish(conn,run_id,index,row[2],error="interrupted")
        else:
            if row[0]!="failed" or row[1]>=3:
                raise ValueError("Window not retryable")
            _eligible(conn,run,clock)
            conn.execute("UPDATE long_transcription_windows SET state='queued',error_code=NULL WHERE run_id=? AND window_index=?",
                         (run_id,index))
    return run_status(conn,campaign_id,run_id)


def merged_run(conn,campaign_id,run_id,*,clock=time.time,include_lineage=False):
    """Reconstruct deterministic complete output; not a legacy production transcript."""
    if conn.in_transaction:
        raise ValueError("Merge requires idle connection")
    with conn:
        conn.execute("BEGIN")
        run,result=_merged_run_locked(conn,campaign_id,run_id,clock=clock,include_lineage=include_lineage)
    _eligible(conn,run,clock)
    return result


def _merged_run_locked(conn,campaign_id,run_id,*,clock,include_lineage=False):
    """Internal reconstruction in a caller-owned read or write transaction."""
    if not conn.in_transaction:
        raise ValueError("Merge requires transaction")
    run=_run(conn,campaign_id,run_id)
    _eligible(conn,run,clock)
    windows=_plan(run)
    size=conn.execute("SELECT COALESCE(SUM(length(CAST(payload_json AS BLOB))),0) FROM long_transcription_windows WHERE run_id=?",(run_id,)).fetchone()[0]
    if size>MAX_RUN_PAYLOAD:
        raise ValueError("Run payload exceeds limit")
    rows=conn.execute("""SELECT window_index,state,payload_json,payload_sha256,attempts
        FROM long_transcription_windows WHERE run_id=? ORDER BY window_index""",(run_id,)).fetchall()
    if [r[0] for r in rows]!=list(range(len(windows))):
        raise ValueError("Window journal mismatch")
    transcripts=[]
    for _,state,payload,digest,attempts in rows:
        if (state!="completed" or not isinstance(payload,str) or _hash(payload)!=digest
                or type(attempts) is not int or not 0<=attempts<=3):
            raise ValueError("Incomplete or changed window result")
        transcripts.append(decode_transcript(payload))
    merged=merge_windows(run["total_ms"],windows,tuple(transcripts))
    from .long_attempt_evidence import inspect_locked
    evidence=inspect_locked(conn,run,windows)
    # Hash the complete source/permission/configuration-bound journal.
    # This identifies recorded evidence, not actual inference provenance.
    journal_sha256=_hash(_encode({"version":2,"run":run,"attempt_evidence_sha256":evidence["attempt_evidence_sha256"],
        "windows":[[i,state,digest,attempts] for i,state,_,digest,attempts in rows]}))
    _eligible(conn,run,clock)
    result={"id":run_id,"simulated":bool(run["simulated"]),"merged":merged,
            "journal_sha256":journal_sha256,
            "attempt_evidence_sha256":evidence["attempt_evidence_sha256"],
            "all_completed_windows_have_evidence":evidence["all_completed_windows_have_evidence"],
            "publishing_enabled":False}
    if include_lineage:
        # From the same validated read transaction, never expose local path.
        result["lineage"]={k:run[k] for k in ("config_sha256","permission_sha256","provider","model","device")}
    return run,result
