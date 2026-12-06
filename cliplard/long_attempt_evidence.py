"""Read-only recorded experimental attempt evidence, never runtime attestation."""
from contextlib import closing
from pathlib import Path
import re
import sqlite3
import stat

from .backup import DB_NAME
from .database_health import MAX_BYTES
from .migrations import SCHEMA_VERSION

_FIELDS=("window_index","attempt","config_sha256","review_sha256","started_at",
         "state","payload_sha256","error_code")
_STATES=("running","completed","failed","interrupted")


def _digest(value):
    return isinstance(value,str) and re.fullmatch(r"[0-9a-f]{64}",value) is not None


def inspect_locked(conn,run,windows,*,include_snapshot=False):
    """Use the caller's transaction; verify metadata consistency, not payload bytes."""
    if not conn.in_transaction:
        raise ValueError("Evidence inspection requires transaction")
    from .long_transcription import _encode,_hash
    rows=conn.execute("""SELECT window_index,state,attempts,error_code,payload_sha256
        FROM long_transcription_windows WHERE run_id=? ORDER BY window_index LIMIT 257""",
        (run["id"],)).fetchall()
    if [r[0] for r in rows]!=list(range(len(windows))):
        raise ValueError("Window journal mismatch")
    indexed={}
    for index,state,attempts,error,payload in rows:
        if (type(attempts) is not int or not 0<=attempts<=3
                or state not in ("queued","running","completed","failed")
                or (state=="completed" and not _digest(payload))
                or (state!="completed" and payload is not None)
                or (state=="failed" and error not in ("window_failed","source_changed","interrupted"))
                or (state!="failed" and error is not None)):
            raise ValueError("Invalid window evidence metadata")
        indexed[index]=(state,attempts,error,payload)
    evidence=conn.execute("""SELECT window_index,attempt,config_sha256,review_sha256,started_at,
        state,payload_sha256,error_code FROM long_window_attempt_evidence
        WHERE run_id=? ORDER BY window_index,attempt LIMIT 769""",(run["id"],)).fetchall()
    if len(evidence)>3*len(windows):
        raise ValueError("Attempt evidence exceeds bound")
    seen=set()
    covered=set()
    items=[]
    for row in evidence:
        index,attempt,config,review,started,state,payload,error=row
        if (index not in indexed or type(attempt) is not int or not 1<=attempt<=3
                or (index,attempt) in seen or not _digest(config) or config!=run["config_sha256"]
                or not _digest(review) or type(started) is not int or started<0
                or state not in _STATES or run["simulated"]!=0 or run["provider"]!="faster-whisper"):
            raise ValueError("Invalid attempt evidence")
        seen.add((index,attempt))
        current,total,current_error,current_payload=indexed[index]
        if (attempt>total or (state=="completed" and (attempt!=total or current!="completed"
                or not _digest(payload) or payload!=current_payload or error is not None))
                or (state=="running" and (attempt!=total or current!="running"))
                or (state!="completed" and payload is not None)
                or (state=="failed" and error not in ("window_failed","source_changed"))
                or (state=="interrupted" and error!="interrupted")
                or (state=="running" and error is not None)
                or (attempt==total and state in ("failed","interrupted") and
                    (current not in ("queued","failed") or (current=="failed" and current_error!=error)))):
            raise ValueError("Attempt evidence conflicts with window journal")
        if state=="completed":
            covered.add(index)
        items.append(dict(zip(_FIELDS,row)))
    completed=sum(state=="completed" for state,_,_,_ in indexed.values())
    digest=_hash(_encode({"version":1,"run_id":run["id"],"attempts":items}))
    result={"attempt_evidence_sha256":digest,"recorded_attempts":len(items),
            "unrecorded_attempts":sum(n for _,n,_,_ in indexed.values())-len(items),
            "completed_windows":completed,"completed_windows_with_evidence":len(covered),
            "all_completed_windows_have_evidence":completed==len(windows)==len(covered),
            "attempts":items}
    if include_snapshot:
        # Separate domain: preserve the original attempt digest and downstream
        # highlight journal semantics. All inputs are from this transaction.
        result["snapshot_sha256"]=_hash(_encode({"version":1,"kind":"attempt-evidence-page",
            "campaign_id":run["campaign_id"],"run_id":run["id"],"config_sha256":run["config_sha256"],
            "simulated":run["simulated"],"provider":run["provider"],"device":run["device"],
            "plan":[run["total_ms"],run["core_ms"],run["context_ms"]],
            "attempt_evidence_sha256":digest,"windows":rows}))
    return result


def preview(conn,campaign_id,run_id,*,include_snapshot=False):
    from .long_transcription import _run,_plan
    if (conn.in_transaction or any(not isinstance(v,str) or not re.fullmatch(r"[0-9a-f]{32}",v)
                                   for v in (campaign_id,run_id))):
        raise ValueError("Invalid attempt evidence request")
    with conn:
        conn.execute("BEGIN")
        run=_run(conn,campaign_id,run_id)
        result=inspect_locked(conn,run,_plan(run),include_snapshot=include_snapshot)
    return {"schema_version":1,"campaign_id":campaign_id,"run_id":run_id,
            "simulated":bool(run["simulated"]),**result,"read_only":True,
            "permission_verified":False,"payload_integrity_verified":False,
            "runtime_verified":False,"candidate_creation_authorized":False,
            "cache_authorized":False,"publishing_enabled":False}


def _read_report(data_dir,campaign_id,run_id,reader,**options):
    path=Path(data_dir).expanduser()/DB_NAME
    info=path.lstat()
    if not stat.S_ISREG(info.st_mode) or not 0<info.st_size<=MAX_BYTES:
        raise ValueError("Unsupported database file")
    with closing(sqlite3.connect(path.resolve(strict=True).as_uri()+"?mode=ro",uri=True,timeout=1)) as conn:
        conn.execute("PRAGMA trusted_schema=OFF")
        conn.execute("PRAGMA query_only=ON")
        if conn.execute("PRAGMA user_version").fetchone()[0]!=SCHEMA_VERSION:
            raise ValueError("Incompatible database schema")
        return reader(conn,campaign_id,run_id,**options)

def report(data_dir,campaign_id,run_id):
    return _read_report(data_dir,campaign_id,run_id,preview)


# The desktop bridge has a fixed 64 KiB stdout limit. Keep full CLI evidence
# unchanged; return a bounded page with the digest of the entire journal.
PAGE_SIZE=25
MAX_PAGE=30


def page_preview(conn,campaign_id,run_id,*,page=0,expected_evidence_sha256=None,expected_snapshot_sha256=None):
    if (type(page) is not int or not 0<=page<=MAX_PAGE
            or (expected_evidence_sha256 is not None and not _digest(expected_evidence_sha256))
            or (expected_snapshot_sha256 is not None and not _digest(expected_snapshot_sha256))
            or (page>0 and expected_evidence_sha256 is None and expected_snapshot_sha256 is None)):
        raise ValueError("Invalid attempt evidence page selection")
    result=preview(conn,campaign_id,run_id,include_snapshot=True)
    if (expected_evidence_sha256 is not None
            and result["attempt_evidence_sha256"]!=expected_evidence_sha256):
        raise ValueError("Attempt evidence changed; refresh from first page")
    if (expected_snapshot_sha256 is not None
            and result["snapshot_sha256"]!=expected_snapshot_sha256):
        raise ValueError("Attempt evidence snapshot changed; refresh from first page")
    items=result.pop("attempts")
    page=min(page,max(0,(len(items)-1)//PAGE_SIZE))
    return {**result,"schema_version":2,"page":page,"page_size":PAGE_SIZE,
            "attempts":items[page*PAGE_SIZE:(page+1)*PAGE_SIZE]}


def page_report(data_dir,campaign_id,run_id,**options):
    return _read_report(data_dir,campaign_id,run_id,page_preview,**options)
