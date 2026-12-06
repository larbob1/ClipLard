"""Bounded, read-only observation reconciliation; not native attestation."""
import time

from .long_execution_schema import TABLE,FIELDS
from .long_execution_receipt import canonical_identity,observation_sha256,_hex
from .long_transcription import (_run,_plan,_encode,_hash,_eligible,_observation_context,
                                 MAX_PAYLOAD,MAX_RUN_PAYLOAD)
from .long_attempt_evidence import inspect_locked
from .processing_input import _permission
from .transcript_reader import decode_transcript


def _inspect_stored_locked(conn,run,*,source_sha256=None):
    """Reconcile recorded identity, without reading media or current permissions.

    Historical permission identity is pinned to the run, not to a possibly
    replaced or revoked current permission row. A supplied source digest is
    an extra comparison for the current-eligibility reader only.
    """
    if not conn.in_transaction:
        raise ValueError("Observation inspection requires transaction")
    if _run(conn,run["campaign_id"],run["id"])!=run:
        raise ValueError("Observation run changed")
    windows=_plan(run)
    evidence=inspect_locked(conn,run,windows,include_snapshot=True)
    completed={(item["window_index"],item["attempt"]):item for item in evidence["attempts"]
               if item["state"]=="completed"}
    size=conn.execute("""SELECT COALESCE(SUM(length(CAST(payload_json AS BLOB))),0)
        FROM long_transcription_windows WHERE run_id=?""",(run["id"],)).fetchone()[0]
    if size>MAX_RUN_PAYLOAD:
        raise ValueError("Observation payload budget exceeded")
    journal=conn.execute("""SELECT window_index,state,attempts,payload_sha256,
        length(CAST(payload_json AS BLOB)),slot_id FROM long_transcription_windows
        WHERE run_id=? ORDER BY window_index LIMIT 257""",(run["id"],)).fetchall()
    if [row[0] for row in journal]!=list(range(len(windows))):
        raise ValueError("Observation window journal mismatch")
    # Select scalar columns only; no raw transcript or source data in results.
    rows=conn.execute(f"SELECT observation_sha256,"+",".join(FIELDS)+f" FROM {TABLE} "
        "WHERE run_id=? ORDER BY window_index LIMIT 257",(run["id"],)).fetchall()
    if len(rows)>len(windows):
        raise ValueError("Observation count exceeds window plan")
    seen={}
    source_identity=None
    for digest,*values in rows:
        fields=canonical_identity(dict(zip(FIELDS,values)))
        index=fields["window_index"]
        if (index>=len(windows) or index in seen or not _hex(digest,64)
                or observation_sha256(fields)!=digest):
            raise ValueError("Stored observation digest or window differs")
        _,state,attempt,payload_digest,payload_size,slot=journal[index]
        final=completed.get((index,attempt))
        if (state!="completed" or slot is not None or final is None
                or not _hex(payload_digest,64) or type(payload_size) is not int
                or not 1<=payload_size<=MAX_PAYLOAD
                or (source_sha256 is not None and fields["source_sha256"]!=source_sha256)):
            raise ValueError("Stored observation has no matching completed attempt")
        payload=conn.execute("""SELECT payload_json FROM long_transcription_windows
            WHERE run_id=? AND window_index=?""",(run["id"],index)).fetchone()[0]
        transcript=decode_transcript(payload)
        window=windows[index]
        if (transcript.audio_ms!=window.duration_ms or _encode(transcript.to_dict())!=payload
                or _hash(payload)!=payload_digest
                or any(fields[k]!=v for k,v in _observation_context(
                    run,window,attempt,final["review_sha256"],payload).items())):
            raise ValueError("Stored observation payload or context differs")
        current_source=(fields["source_sha256"],fields["source_size_bytes"])
        if source_identity is not None and current_source!=source_identity:
            raise ValueError("Stored observations disagree on source identity")
        source_identity=current_source
        seen[index]=digest
    # Bind absence and final journal identity as well as present observations.
    # A deleted receipt changes the inventory; absence alone is not corruption
    # because historical attempts legitimately have no receipt.
    identity={"schema_version":1,"kind":"long-execution-observation-inventory-v1",
        "campaign_id":run["campaign_id"],"run_id":run["id"],
        "permission_sha256":run["permission_sha256"],"config_sha256":run["config_sha256"],
        "attempt_snapshot_sha256":evidence["snapshot_sha256"],
        "windows":[[i,state,attempt,payload_digest,seen.get(i)]
                   for i,state,attempt,payload_digest,_,_ in journal]}
    digest=_hash(_encode(identity))
    count=len(seen)
    total_completed=evidence["completed_windows"]
    return {"schema_version":1,"kind":identity["kind"],"campaign_id":run["campaign_id"],
        "run_id":run["id"],"inventory_sha256":digest,"window_count":len(windows),
        "completed_window_count":total_completed,"recorded_observation_count":count,
        "missing_completed_observation_count":total_completed-count,
        "all_windows_observed":count==len(windows),"read_only":True,
        "recorded_observation_checks_passed":True,"current_eligibility_checked":False,
        "trusted_producer_verified":False,"runtime_verified":False,"native_seek_verified":False,
        "pcm_recomputed":False,"admission_allowed":False,"cache_authorized":False,
        "rendering_enabled":False,"publishing_enabled":False}


def _inspect_locked(conn,run,*,clock=time.time):
    """Current-eligibility wrapper; never relax live processing permission."""
    if not conn.in_transaction:
        raise ValueError("Observation inspection requires transaction")
    _eligible(conn,run,clock)
    permission=_permission(conn,run["campaign_id"],run["path"])
    if permission is None or not _hex(permission[0],64):
        raise ValueError("Observation permission missing")
    result=_inspect_stored_locked(conn,run,source_sha256=permission[0])
    _eligible(conn,run,clock)
    return {**result,"current_eligibility_checked":True}


def preview(conn,campaign_id,run_id,*,expected_inventory_sha256=None,clock=time.time):
    if (conn.in_transaction or not _hex(campaign_id,32) or not _hex(run_id,32)
            or (expected_inventory_sha256 is not None and not _hex(expected_inventory_sha256,64))):
        raise ValueError("Invalid execution observation selection")
    with conn:
        conn.execute("BEGIN")
        run=_run(conn,campaign_id,run_id)
        result=_inspect_locked(conn,run,clock=clock)
        if expected_inventory_sha256 is not None and result["inventory_sha256"]!=expected_inventory_sha256:
            raise ValueError("Execution observation inventory changed")
    _eligible(conn,run,clock)
    return {**result,"expected_inventory_matched":expected_inventory_sha256 is not None}


def report(data_dir,campaign_id,run_id,**options):
    """Open the existing current-schema database read-only; never migrate."""
    from .long_attempt_evidence import _read_report
    return _read_report(data_dir,campaign_id,run_id,preview,**options)
