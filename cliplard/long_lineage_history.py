"""Explicit advisory save entrypoint and bounded historical metadata read."""
from contextlib import closing
from pathlib import Path
import re
import sqlite3
import stat

from .backup import DB_NAME
from .campaigns import get_campaign
from .database_health import MAX_BYTES
from .migrations import SCHEMA_VERSION
from .long_clip_lineage import _STORAGE_FIELDS,save
from .long_transcription import _encode,_hash

PAGE_SIZE=25
MAX_TOTAL=1000000


def _open(data_dir,mode):
    path=Path(data_dir).expanduser()/DB_NAME
    info=path.lstat()
    if not stat.S_ISREG(info.st_mode) or not 0<info.st_size<=MAX_BYTES:
        raise ValueError("Unsupported database file")
    return sqlite3.connect(path.resolve(strict=True).as_uri()+"?mode="+mode,uri=True,timeout=1)


def _check_schema(conn):
    conn.execute("PRAGMA trusted_schema=OFF")
    if conn.execute("PRAGMA user_version").fetchone()[0]!=SCHEMA_VERSION:
        raise ValueError("Incompatible database schema")


def save_report(data_dir,campaign_id,run_id,**options):
    # Do not create a missing database or migrate as a side effect of saving.
    if options.get("confirmed") is not True:
        raise ValueError("Explicit advisory save confirmation required")
    with closing(_open(data_dir,"rw")) as conn:
        _check_schema(conn)
        conn.execute("PRAGMA foreign_keys=ON")
        return save(conn,campaign_id,run_id,**options)


def _item(row,campaign_id):
    value=dict(zip((*_STORAGE_FIELDS,"recorded_at"),row))
    for key in ("campaign_id","run_id",*(k for k in _STORAGE_FIELDS if k.endswith("_sha256"))):
        field=value[key]
        length=32 if key in ("campaign_id","run_id") else 64
        if not isinstance(field,str) or re.fullmatch(r"[0-9a-f]{%d}"%length,field) is None:
            raise ValueError("Invalid stored advisory lineage identity")
    def integer(key,minimum,maximum):
        n=value[key]
        return type(n) is int and minimum<=n<=maximum
    if (value["campaign_id"]!=campaign_id or not integer("source_audio_ms",1,7200000)
            or not integer("source_start_ms",0,value["source_audio_ms"]-1)
            or not integer("source_end_ms",value["source_start_ms"]+1,value["source_audio_ms"])
            or not integer("clip_audio_ms",1000,120000)
            or value["clip_audio_ms"]!=value["source_end_ms"]-value["source_start_ms"]
            or not integer("segment_count",1,64) or not integer("word_count",0,value["segment_count"]*2000)
            or not integer("recorded_at",0,4102444800)
            or not integer("simulated",0,1) or not integer("complete_evidence",0,1)
            or (value["simulated"] and value["complete_evidence"])):
        raise ValueError("Invalid stored advisory lineage metadata")
    digest=value.pop("lineage_sha256")
    recorded_at=value.pop("recorded_at")
    value["simulated"]=bool(value["simulated"])
    value["all_completed_windows_have_evidence"]=bool(value.pop("complete_evidence"))
    manifest={"schema_version":1,"kind":"advisory-clip-projection-v1",**value}
    if _hash(_encode(manifest))!=digest:
        raise ValueError("Stored advisory lineage digest mismatch")
    return {**manifest,"lineage_sha256":digest,"recorded_at":recorded_at}


def history(conn,campaign_id,*,page=0):
    if (conn.in_transaction or not isinstance(campaign_id,str)
            or re.fullmatch(r"[0-9a-f]{32}",campaign_id) is None
            or type(page) is not int or not 0<=page<=40000):
        raise ValueError("Invalid advisory history selection")
    with conn:
        conn.execute("BEGIN")
        campaign=get_campaign(conn,campaign_id)
        total=conn.execute("SELECT COUNT(*) FROM (SELECT 1 FROM advisory_clip_lineage WHERE campaign_id=? LIMIT ?)",
                           (campaign_id,MAX_TOTAL+1)).fetchone()[0]
        if total>MAX_TOTAL:
            raise ValueError("Advisory history exceeds limit")
        page=min(page,max(0,(total-1)//PAGE_SIZE))
        rows=conn.execute("SELECT "+",".join(_STORAGE_FIELDS)+",recorded_at FROM advisory_clip_lineage "
            "WHERE campaign_id=? ORDER BY recorded_at DESC,lineage_sha256 DESC LIMIT ? OFFSET ?",
            (campaign_id,PAGE_SIZE,page*PAGE_SIZE)).fetchall()
        items=[_item(row,campaign_id) for row in rows]
    return {"schema_version":1,"campaign_id":campaign_id,"campaign_paused":campaign.paused,
            "page":page,"page_size":PAGE_SIZE,"total":total,"items":items,
            "read_only":True,"historical_only":True,"manifest_digests_checked":True,
            "current_permission_verified":False,"journal_revalidated":False,
            "runtime_verified":False,"media_duration_verified":False,
            "production_lineage_verified":False,"candidate_creation_authorized":False,
            "publishing_enabled":False}


def history_report(data_dir,campaign_id,**options):
    with closing(_open(data_dir,"ro")) as conn:
        _check_schema(conn)
        conn.execute("PRAGMA query_only=ON")
        return history(conn,campaign_id,**options)


def lookup(conn,campaign_id,lineage_sha256):
    """Read a single exact historical record, not a current eligibility check."""
    if conn.in_transaction or any(not isinstance(v,str) or re.fullmatch(r"[0-9a-f]{%d}"%n,v) is None
                                   for v,n in ((campaign_id,32),(lineage_sha256,64))):
        raise ValueError("Invalid advisory lineage lookup")
    with conn:
        conn.execute("BEGIN")
        get_campaign(conn,campaign_id)
        row=conn.execute("SELECT "+",".join(_STORAGE_FIELDS)+",recorded_at FROM advisory_clip_lineage "
            "WHERE campaign_id=? AND lineage_sha256=?",(campaign_id,lineage_sha256)).fetchone()
        item=None if row is None else _item(row,campaign_id)
    return {"schema_version":1,"campaign_id":campaign_id,"lineage_sha256":lineage_sha256,
            "found":item is not None,"item":item,"read_only":True,"historical_only":True,
            "manifest_digest_checked":item is not None,"current_permission_verified":False,
            "journal_revalidated":False,"runtime_verified":False,"media_duration_verified":False,
            "production_lineage_verified":False,"candidate_creation_authorized":False,"publishing_enabled":False}


def lookup_report(data_dir,campaign_id,lineage_sha256):
    with closing(_open(data_dir,"ro")) as conn:
        _check_schema(conn)
        conn.execute("PRAGMA query_only=ON")
        return lookup(conn,campaign_id,lineage_sha256)
