"""Recorded mock draft identities only; no payload, media or account readiness checks."""
from contextlib import closing
from pathlib import Path
import sqlite3
import stat

from .backup import DB_NAME
from .database_health import MAX_BYTES
from .desktop_validation import parse_request
from .migrations import SCHEMA_VERSION
from .mock_accounts import PLATFORMS
from .publication_drafts import CAPACITY,_id

PAGE_SIZE=25
MAX_INPUT=512


def preview(conn,campaign_id,page):
    _id(campaign_id)
    if conn.in_transaction or type(page) is not int or not 0<=page<CAPACITY//PAGE_SIZE:
        raise ValueError("Invalid draft inventory page")
    with conn:
        conn.execute("BEGIN")
        if conn.execute("SELECT 1 FROM campaigns WHERE id=?",(campaign_id,)).fetchone() is None:
            raise ValueError("Unknown campaign")
        total=conn.execute("""SELECT COUNT(*) FROM (
            SELECT id FROM publication_drafts WHERE campaign_id=? LIMIT ?)""",
            (campaign_id,CAPACITY+1)).fetchone()[0]
        if total>CAPACITY:
            raise ValueError("Draft inventory capacity exceeded")
        page=min(page,max(0,(total-1)//PAGE_SIZE))
        rows=conn.execute("""SELECT d.id,d.clip_id,d.account_id,a.platform,d.created_at
            FROM publication_drafts d LEFT JOIN mock_accounts a ON a.id=d.account_id
            WHERE d.campaign_id=? ORDER BY d.created_at DESC,d.id LIMIT ? OFFSET ?""",
            (campaign_id,PAGE_SIZE,page*PAGE_SIZE)).fetchall()
        items=[]
        for identifier,clip,account,platform,created in rows:
            _id(identifier);_id(clip);_id(account)
            if platform not in PLATFORMS or type(created) is not int or not 0<=created<=4102444800:
                raise ValueError("Invalid recorded draft identity")
            items.append({"id":identifier,"clip_id":clip,"account_id":account,
                          "platform":platform,"created_at":created})
        if len(items)!=min(PAGE_SIZE,max(0,total-page*PAGE_SIZE)):
            raise ValueError("Inconsistent draft inventory page")
        return {"schema_version":1,"campaign_id":campaign_id,"page":page,"page_size":PAGE_SIZE,
                "total":total,"items":items,"read_only":True,"simulated":True,
                "payload_integrity_checked":False,"local_eligibility_checked":False,
                "account_readiness_checked":False,"publication_permission_verified":False,
                "publishing_enabled":False}


def report(data_dir,raw):
    request=parse_request(raw,MAX_INPUT)
    if not isinstance(request,dict) or set(request)!={"campaign_id","page"}:
        raise ValueError("Invalid draft inventory request")
    _id(request["campaign_id"])
    page=request["page"]
    if type(page) is not int or not 0<=page<CAPACITY//PAGE_SIZE:
        raise ValueError("Invalid draft inventory page")
    path=Path(data_dir).expanduser()/DB_NAME
    info=path.lstat()
    if not stat.S_ISREG(info.st_mode) or not 0<info.st_size<=MAX_BYTES:
        raise ValueError("Unsupported database file")
    with closing(sqlite3.connect(path.resolve(strict=True).as_uri()+"?mode=ro",uri=True,timeout=1)) as conn:
        conn.execute("PRAGMA trusted_schema=OFF")
        conn.execute("PRAGMA query_only=ON")
        if conn.execute("PRAGMA user_version").fetchone()[0]!=SCHEMA_VERSION:
            raise ValueError("Incompatible database schema")
        return preview(conn,request["campaign_id"],page)
