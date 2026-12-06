"""Bounded database-only audit of runs containing durable observations.

No current media/permission eligibility, no writes, and no authority.
A budget result is incomplete, never a successful integrity check.
"""
import time

from .long_execution_schema import TABLE
from .long_execution_reader import _inspect_stored_locked
from .long_transcription import _run

MAX_RUNS=128
MAX_OBSERVATIONS=4096
MAX_PAYLOAD_BYTES=64*1024**2


def audit_locked(conn,*,deadline=None):
    if not conn.in_transaction:
        raise ValueError("Observation audit requires transaction")
    result={"status":"complete","checked_runs":0,"checked_observations":0,
            "current_eligibility_checked":False,"runtime_verified":False}
    # The unique run/window index supports ordered grouping. Read one extra
    # identity to detect an incomplete audit, rather than claiming full coverage.
    rows=conn.execute(f"""SELECT run_id FROM {TABLE} GROUP BY run_id
        ORDER BY run_id LIMIT ?""",(MAX_RUNS+1,)).fetchall()
    used_bytes=0
    for (run_id,) in rows:
        if result["checked_runs"]>=MAX_RUNS or (deadline is not None and time.monotonic()>=deadline):
            return {**result,"status":"budget_exceeded"}
        owner=conn.execute("SELECT campaign_id FROM long_transcription_runs WHERE id=?",(run_id,)).fetchone()
        if owner is None:
            raise ValueError("Observation audit run missing")
        count=conn.execute(f"SELECT COUNT(*) FROM {TABLE} WHERE run_id=?",(run_id,)).fetchone()[0]
        size=conn.execute("""SELECT COALESCE(SUM(length(CAST(payload_json AS BLOB))),0)
            FROM long_transcription_windows WHERE run_id=?""",(run_id,)).fetchone()[0]
        if result["checked_observations"]+count>MAX_OBSERVATIONS or used_bytes+size>MAX_PAYLOAD_BYTES:
            return {**result,"status":"budget_exceeded"}
        run=_run(conn,owner[0],run_id)
        checked=_inspect_stored_locked(conn,run)
        if checked["recorded_observation_count"]!=count:
            raise ValueError("Observation audit count differs")
        result["checked_runs"]+=1
        result["checked_observations"]+=count
        used_bytes+=size
        if deadline is not None and time.monotonic()>=deadline:
            return {**result,"status":"budget_exceeded"}
    return result
