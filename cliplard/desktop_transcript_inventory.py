"""Metadata-only recorded transcript and completed-window run selection."""
import time

from . import publication_inspection
from .desktop_validation import parse_request
from .publication_drafts import _id
from .scheduler_config import _epoch
from .segmented_audio import plan_windows

MAX_INPUT=512
PAGE_SIZE=25
CAPACITY=10000

# Window completeness here is a recorded state, not payload or source verification.
_TRANSCRIPTS=""" FROM transcripts t WHERE t.campaign_id=? AND t.simulated=0 AND t.provider<>'fixture'"""
_RUNS=""" FROM long_transcription_runs t WHERE t.campaign_id=?
    AND EXISTS (SELECT 1 FROM long_transcription_windows w WHERE w.run_id=t.id)
    AND NOT EXISTS (SELECT 1 FROM long_transcription_windows w WHERE w.run_id=t.id AND w.state<>'completed')"""


def _request(raw):
    request=parse_request(raw,MAX_INPUT)
    if (not isinstance(request,dict) or set(request)!={"mode","campaign_id","page"}
            or request["mode"] not in ("transcript","long_run")
            or type(request["page"]) is not int or not 0<=request["page"]<CAPACITY//PAGE_SIZE):
        raise ValueError("Invalid transcript inventory selection")
    _id(request["campaign_id"])
    return request


def report(data_dir,raw,*,clock=time.time):
    request=_request(raw)
    cid,mode,page=(request[k] for k in ("campaign_id","mode","page"))
    now=_epoch(int(clock()))
    long=mode=="long_run"
    scope=_RUNS if long else _TRANSCRIPTS
    fields="t.id,t.total_ms,t.created_at,t.simulated,t.core_ms,t.context_ms" if long else "t.id,t.audio_ms,t.created_at,t.simulated,NULL,NULL"
    with publication_inspection.database(data_dir) as conn:
        with conn:
            conn.execute("BEGIN")
            if conn.execute("SELECT 1 FROM campaigns WHERE id=?",(cid,)).fetchone() is None:
                raise ValueError("Unknown campaign")
            observed=conn.execute("SELECT COUNT(*) FROM (SELECT t.id"+scope+" LIMIT ?)",(cid,CAPACITY+1)).fetchone()[0]
            total=min(observed,CAPACITY)
            page=min(page,max(0,(total-1)//PAGE_SIZE))
            limit=min(PAGE_SIZE,max(0,total-page*PAGE_SIZE))
            rows=conn.execute("SELECT "+fields+scope+" ORDER BY t.created_at DESC,t.id LIMIT ? OFFSET ?",
                              (cid,limit,page*PAGE_SIZE)).fetchall()
            items=[]
            for identifier,duration,created,simulated,core,context in rows:
                _id(identifier)
                if (type(duration) is not int or not 1<=duration<=(7200000 if long else 600000)
                        or type(created) is not int or not 0<=created<=now
                        or type(simulated) is not int or simulated not in (0,1)
                        or not long and simulated!=0):
                    raise ValueError("Invalid recorded transcript identity")
                window_count=None
                if long:
                    expected=plan_windows(duration,core_ms=core,context_ms=context)
                    windows=conn.execute("""SELECT window_index FROM long_transcription_windows
                        WHERE run_id=? AND state='completed' ORDER BY window_index LIMIT 257""",(identifier,)).fetchall()
                    if windows!=[(w.index,) for w in expected]:
                        raise ValueError("Incomplete or inconsistent recorded window journal")
                    window_count=len(expected)
                items.append({"id":identifier,"duration_ms":duration,"created_at":created,
                              "simulated":bool(simulated),"recorded_completed_windows":window_count})
            if len(items)!=limit or len({x["id"] for x in items})!=limit:
                raise ValueError("Inconsistent transcript inventory")
            return {"schema_version":1,"mode":mode,"campaign_id":cid,"observed_at":now,"page":page,
                    "page_size":PAGE_SIZE,"capacity":CAPACITY,"total":total,"truncated":observed>CAPACITY,
                    "items":items,"read_only":True,"recorded_only":True,"record_eligibility_checked":False,
                    "payload_integrity_checked":False,"media_integrity_checked":False,
                    "speech_accuracy_verified":False,"publishing_enabled":False}
