"""Atomic completion for the explicitly confirmed experimental configured worker."""
import time

from .long_execution_schema import TABLE,FIELDS
from .long_execution_receipt import canonical_identity,observation_sha256
from .long_transcription import (_check_observation_locked,_eligible,_finish,_plan,
                                  _encode,MAX_RUN_PAYLOAD)
from .transcript_reader import decode_transcript


def _finish_observed_locked(conn,run,window,attempt,slot,review,payload,fields,digest,*,clock=time.time):
    """Complete one owned attempt and insert its observation in the same savepoint.

    Caller must hold the existing writer transaction and perform configured
    worker guard checks. This internal helper is not an ingestion endpoint.
    """
    if not conn.in_transaction or conn.execute("PRAGMA foreign_keys").fetchone()!=(1,):
        raise ValueError("Observed completion requires a foreign-key-enabled transaction")
    fields=canonical_identity(fields)
    plan=_plan(run)
    if not 0<=window.index<len(plan) or window!=plan[window.index]:
        raise ValueError("Observed window differs from plan")
    decoded=decode_transcript(payload)
    if decoded.audio_ms!=window.duration_ms or _encode(decoded.to_dict())!=payload:
        raise ValueError("Observed payload is not canonical")
    if observation_sha256(fields)!=digest:
        raise ValueError("Observation identity differs")
    conn.execute("SAVEPOINT observed_completion")
    try:
        _eligible(conn,run,clock)
        _check_observation_locked(conn,run,window,attempt,slot,review,payload,fields,digest)
        size=conn.execute("""SELECT COALESCE(SUM(length(CAST(payload_json AS BLOB))),0)
            FROM long_transcription_windows WHERE run_id=?""",(run["id"],)).fetchone()[0]
        if size+len(payload.encode("utf-8"))>MAX_RUN_PAYLOAD:
            raise ValueError("Run payload exceeds limit")
        _finish(conn,run["id"],window.index,slot,payload=payload,require_evidence=True)
        conn.execute(f"INSERT INTO {TABLE} (observation_sha256,"+",".join(FIELDS)+") VALUES ("+
                     ",".join("?" for _ in range(len(FIELDS)+1))+")",
                     (digest,*(fields[k] for k in FIELDS)))
    except BaseException:
        conn.execute("ROLLBACK TO observed_completion")
        conn.execute("RELEASE observed_completion")
        raise
    else:
        conn.execute("RELEASE observed_completion")
