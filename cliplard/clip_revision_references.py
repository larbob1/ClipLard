"""Bounded, recorded-only revision reference lookup; never an eligibility check."""
from contextlib import closing
from pathlib import Path
import re
import sqlite3
import stat
import time

from .backup import DB_NAME
from .database_health import MAX_BYTES
from .migrations import SCHEMA_VERSION

MAX_REVISION=10000
MAX_EPOCH=4102444800
MAX_BRANDING_REFERENCES=25


def _hex(value,size):
    return isinstance(value,str) and re.fullmatch(r"[0-9a-f]{"+str(size)+r"}",value) is not None


def _reference(row,now,*,caption=False):
    if row is None:
        return None
    revision,digest,created=row[:3]
    if (type(revision) is not int or not 1<=revision<=MAX_REVISION or not _hex(digest,64)
            or type(created) is not int or not 0<=created<=now):
        raise ValueError("Invalid recorded revision reference")
    result={"revision":revision,"sha256":digest,"created_at":created}
    if caption:
        approved=row[3]
        if approved is not None and (type(approved) is not int or not created<=approved<=now):
            raise ValueError("Invalid recorded caption approval")
        result["approved_at"]=approved
    return result


def _branding_references(conn,campaign_id,now):
    # Fetch bounded distinct IDs, then only the current metadata for each.
    identifiers=conn.execute("""SELECT DISTINCT template_id FROM branding_templates
        WHERE campaign_id=? ORDER BY template_id LIMIT ?""",
        (campaign_id,MAX_BRANDING_REFERENCES+1)).fetchall()
    result=[]
    for (identifier,) in identifiers[:MAX_BRANDING_REFERENCES]:
        if not _hex(identifier,32):
            raise ValueError("Invalid recorded template identifier")
        head=conn.execute("""SELECT revision,payload_sha256,created_at FROM branding_templates
            WHERE campaign_id=? AND template_id=? ORDER BY revision DESC LIMIT 1""",
            (campaign_id,identifier)).fetchone()
        result.append({"template_id":identifier,**_reference(head,now)})
    return result,len(identifiers)>MAX_BRANDING_REFERENCES


def preview(conn,campaign_id,candidate_id,*,clock=time.time):
    if conn.in_transaction or not _hex(campaign_id,32) or not _hex(candidate_id,32):
        raise ValueError("Invalid revision reference scope")
    now=int(clock())
    if not 0<=now<=MAX_EPOCH:
        raise ValueError("Invalid observation time")
    with conn:
        conn.execute("BEGIN")
        row=conn.execute("""SELECT c.state FROM clip_candidates c JOIN transcripts t ON t.id=c.transcript_id
            WHERE c.id=? AND t.campaign_id=?""",(candidate_id,campaign_id)).fetchone()
        if row is None or row[0] not in ("pending","approved","rejected"):
            raise ValueError("Unknown candidate scope")
        timeline=_reference(conn.execute("""SELECT revision,payload_sha256,created_at
            FROM timeline_revisions WHERE candidate_id=? ORDER BY revision DESC LIMIT 1""",
            (candidate_id,)).fetchone(),now)
        caption=_reference(conn.execute("""SELECT revision,payload_sha256,created_at,approved_at
            FROM caption_revisions WHERE candidate_id=? ORDER BY revision DESC LIMIT 1""",
            (candidate_id,)).fetchone(),now,caption=True)
        branding,truncated=_branding_references(conn,campaign_id,now)
        return {"schema_version":2,"campaign_id":campaign_id,"candidate_id":candidate_id,
                "observed_at":now,"candidate_state":row[0],"timeline":timeline,"caption":caption,
                "branding":branding,"branding_truncated":truncated,
                "read_only":True,"payload_integrity_checked":False,"current_eligibility_checked":False,
                "source_bytes_checked":False,"rendering_enabled":False,"launch_authorized":False,
                "publishing_enabled":False}


def report(data_dir,campaign_id,candidate_id,*,clock=time.time):
    path=Path(data_dir).expanduser()/DB_NAME
    info=path.lstat()
    if not stat.S_ISREG(info.st_mode) or not 0<info.st_size<=MAX_BYTES:
        raise ValueError("Unsupported database file")
    with closing(sqlite3.connect(path.resolve(strict=True).as_uri()+"?mode=ro",uri=True,timeout=1)) as conn:
        conn.execute("PRAGMA trusted_schema=OFF")
        conn.execute("PRAGMA query_only=ON")
        if conn.execute("PRAGMA user_version").fetchone()[0]!=SCHEMA_VERSION:
            raise ValueError("Incompatible database schema")
        return preview(conn,campaign_id,candidate_id,clock=clock)
