"""Internal opt-in window reuse; no cross-campaign sharing or deletion.

The caller must supply verified configuration and runtime digests. This module
does not independently authenticate model assets, binaries or runtime versions.
All private cache helpers require the caller's writer transaction and eligibility
checks. Only the journal worker can attach a cached result to a new window.
"""
import hashlib
import json
import re
from dataclasses import asdict

from .campaigns import get_campaign
from .transcript_reader import decode_transcript

MAX_PAYLOAD=4*1024**2


def cache_key(run,window,runtime_sha256):
    if not isinstance(runtime_sha256,str) or not re.fullmatch(r"[0-9a-f]{64}",runtime_sha256):
        raise ValueError("Expected pinned runtime fingerprint")
    identity={k:run[k] for k in ("campaign_id","path","permission_sha256","provider","model",
                                "config_sha256","simulated","device")}
    identity.update({"version":1,"window":asdict(window),"runtime_sha256":runtime_sha256})
    return hashlib.sha256(json.dumps(identity,sort_keys=True,separators=(",",":"),
                                     ensure_ascii=True).encode("ascii")).hexdigest()


def _count(conn,cid,hit):
    conn.execute("""INSERT INTO transcription_cache_stats VALUES (?,?,?)
        ON CONFLICT(campaign_id) DO UPDATE SET hits=hits+excluded.hits,misses=misses+excluded.misses""",
        (cid,int(hit),int(not hit)))


def lookup(conn,cid,key,window,now):
    row=conn.execute("""SELECT c.payload_sha256,w.payload_sha256,w.payload_json,w.state,r.campaign_id
        FROM transcription_cache c JOIN long_transcription_windows w
        ON w.run_id=c.run_id AND w.window_index=c.window_index
        JOIN long_transcription_runs r ON r.id=w.run_id
        WHERE c.cache_key=? AND c.campaign_id=?""",(key,cid)).fetchone()
    if row is None:
        _count(conn,cid,False)
        return None
    recorded,digest,payload,state,owner=row
    if (owner!=cid or state!="completed" or not isinstance(payload,str)
            or len(payload.encode("utf-8"))>MAX_PAYLOAD or recorded!=digest
            or hashlib.sha256(payload.encode("utf-8")).hexdigest()!=digest
            or decode_transcript(payload).audio_ms!=window.duration_ms):
        raise ValueError("Invalid cached transcript")
    conn.execute("UPDATE transcription_cache SET last_used=MAX(last_used,?) WHERE cache_key=?",(now,key))
    _count(conn,cid,True)
    return payload


def record(conn,cid,key,run_id,index,now):
    row=conn.execute("""SELECT w.payload_sha256 FROM long_transcription_windows w
        JOIN long_transcription_runs r ON r.id=w.run_id
        WHERE r.campaign_id=? AND w.run_id=? AND w.window_index=? AND w.state='completed'""",
        (cid,run_id,index)).fetchone()
    if row is None:
        raise ValueError("No completed window")
    conn.execute("""INSERT INTO transcription_cache VALUES (?,?,?,?,?,?,?)
        ON CONFLICT(cache_key) DO NOTHING""",(key,cid,run_id,index,row[0],now,now))


def cache_report(conn,campaign_id,*,before=None):
    if conn.in_transaction or (before is not None and (type(before) is not int or not 0<=before<=2**53-1)):
        raise ValueError("Invalid cache report")
    with conn:
        conn.execute("BEGIN")
        get_campaign(conn,campaign_id)
        stats=conn.execute("SELECT hits,misses FROM transcription_cache_stats WHERE campaign_id=?",(campaign_id,)).fetchone() or (0,0)
        total=conn.execute("SELECT COUNT(*) FROM transcription_cache WHERE campaign_id=?",(campaign_id,)).fetchone()[0]
        stale=0 if before is None else conn.execute("SELECT COUNT(*) FROM transcription_cache WHERE campaign_id=? AND last_used<?",(campaign_id,before)).fetchone()[0]
    return {"campaign_id":campaign_id,"entries":total,"hits":stats[0],"misses":stats[1],
            "before":before,"stale_entries":stale,"deleted":0,"publishing_enabled":False}
