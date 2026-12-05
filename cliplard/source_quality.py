"""Campaign-scoped read-only source audit; no file bytes read or metadata changed."""
import hashlib
from pathlib import Path
import re
import stat
import time

from .campaigns import get_campaign

PAGE_SIZE=25
SORTS={"path":"v.path","size":"v.size_bytes DESC,v.path","modified":"v.mtime_ns DESC,v.path"}
FILE_STATES=("unchanged_metadata","changed_metadata","missing","unavailable","not_checked")


def _file_state(path,size,mtime):
    path=Path(path)
    try:
        if not path.is_absolute() or path.is_symlink() or path.is_junction():
            return "unavailable"
        current=path.stat()
        if not stat.S_ISREG(current.st_mode) or path.resolve(strict=True)!=path:
            return "unavailable"
        if (current.st_size,current.st_mtime_ns)!=(size,mtime):
            return "changed_metadata"
        return "unchanged_metadata"
    except FileNotFoundError:
        return "missing"
    except (OSError,RuntimeError,ValueError):
        return "unavailable"


def source_audit(conn,campaign_id,*,page=0,sort="path",search="",monotonic=time.monotonic):
    if (conn.in_transaction or not isinstance(campaign_id,str) or not re.fullmatch(r"[0-9a-f]{32}",campaign_id)
            or type(page) is not int or not 0<=page<=40000 or sort not in SORTS
            or not isinstance(search,str) or len(search)>100
            or any(ord(c)<32 or ord(c)==127 or 0xD800<=ord(c)<=0xDFFF for c in search)):
        raise ValueError("Invalid source audit request")
    where=""" FROM campaign_candidates c JOIN source_videos v ON v.path=c.path
        LEFT JOIN local_permissions p ON p.campaign_id=c.campaign_id AND p.path=c.path
        WHERE c.campaign_id=? AND (?='' OR instr(lower(v.path),lower(?))>0)"""
    args=(campaign_id,search,search)
    with conn:
        conn.execute("BEGIN")
        campaign=get_campaign(conn,campaign_id)
        total=conn.execute("SELECT COUNT(*)"+where,args).fetchone()[0]
        page=min(page,max(0,(total-1)//PAGE_SIZE))
        # Group recorded SHA-256 values across the campaign, not just this page.
        # Historical records, including expired/revoked ones, are not current proof.
        rows=conn.execute("""SELECT v.path,v.size_bytes,v.mtime_ns,p.sha256,
            CASE WHEN p.sha256 IS NULL THEN 0 ELSE (SELECT COUNT(*) FROM local_permissions q
              WHERE q.campaign_id=c.campaign_id AND q.sha256=p.sha256) END"""+
            where+" ORDER BY "+SORTS[sort]+" LIMIT ? OFFSET ?",(*args,PAGE_SIZE,page*PAGE_SIZE)).fetchall()
    deadline=monotonic()+5
    counts=dict.fromkeys(FILE_STATES,0)
    items=[]
    for path,size,mtime,digest,group_count in rows:
        state="not_checked" if monotonic()>=deadline else _file_state(path,size,mtime)
        counts[state]+=1
        # Opaque grouping key; do not return permission evidence or raw digest.
        group=hashlib.sha256(("recorded-group:"+campaign_id+":"+digest).encode()).hexdigest() if group_count>1 else None
        items.append({"id":hashlib.sha256((campaign_id+"\0"+path).encode()).hexdigest(),
                      "filename":Path(path).name[:255],"size_bytes":size,"file_state":state,
                      "recorded_duplicate_group":group,"recorded_group_count":group_count if group else 0})
    return {"schema_version":1,"campaign_id":campaign_id,"campaign_name":campaign.name,
            "page":page,"page_size":PAGE_SIZE,"total":total,"items":items,"counts":counts,
            "changed_records":0,"deleted":0,"publishing_enabled":False}
