"""Fixed read-only draft reference and compatibility review requests."""
from contextlib import closing
from pathlib import Path
import sqlite3
import stat
import time

from . import draft_review,metadata_editor,translation,mock_accounts
from .backup import DB_NAME
from .database_health import MAX_BYTES
from .desktop_validation import parse_request
from .migrations import SCHEMA_VERSION
from .publication_drafts import _id
from .crop_plans import _hex
from .scheduler_config import _epoch

MAX_INPUT=2048
MAX_LANGUAGES=25
REVIEW_FIELDS={"draft_sha256","metadata_revision","metadata_sha256",
               "target_language","translation_revision","translation_sha256"}


def _reference(row,now,limit):
    if row is None:
        return None
    revision,digest,created,approved=row
    if (type(revision) is not int or not 1<=revision<=limit or not _hex(digest)
            or type(created) is not int or not 0<=created<=now
            or approved is not None and (type(approved) is not int or not created<=approved<=now)):
        raise ValueError("Invalid recorded revision reference")
    return {"revision":revision,"sha256":digest,"created_at":created,"approved_at":approved}


def references(conn,campaign_id,draft_id,*,clock=time.time):
    _id(campaign_id);_id(draft_id)
    if conn.in_transaction:
        raise ValueError("Draft reference lookup requires idle connection")
    now=_epoch(int(clock()))
    with conn:
        conn.execute("BEGIN")
        row=conn.execute("""SELECT d.clip_id,d.account_id,d.payload_sha256,d.created_at,
                r.candidate_id,a.platform
            FROM publication_drafts d JOIN rendered_clips r ON r.id=d.clip_id
            JOIN clip_candidates c ON c.id=r.candidate_id
            JOIN transcripts t ON t.id=c.transcript_id
            JOIN mock_accounts a ON a.id=d.account_id
            JOIN campaigns p ON p.id=d.campaign_id
            WHERE d.id=? AND d.campaign_id=? AND t.campaign_id=d.campaign_id""",
            (draft_id,campaign_id)).fetchone()
        if row is None:
            raise ValueError("Unknown draft scope")
        clip,account,digest,created,candidate,platform=row
        _id(clip);_id(account);_id(candidate)
        if not _hex(digest) or platform not in mock_accounts.PLATFORMS or type(created) is not int or not 0<=created<=now:
            raise ValueError("Invalid recorded draft identity")
        metadata=_reference(conn.execute("""SELECT revision,payload_sha256,created_at,approved_at
            FROM metadata_revisions WHERE candidate_id=? AND platform=? ORDER BY revision DESC LIMIT 1""",
            (candidate,platform)).fetchone(),now,metadata_editor.MAX_REVISIONS)
        languages=conn.execute("""SELECT DISTINCT target_language FROM translation_revisions
            WHERE clip_id=? ORDER BY target_language LIMIT ?""",(clip,MAX_LANGUAGES+1)).fetchall()
        translations=[]
        for (target,) in languages[:MAX_LANGUAGES]:
            translation.language(target)
            head=_reference(conn.execute("""SELECT revision,payload_sha256,created_at,approved_at
                FROM translation_revisions WHERE clip_id=? AND target_language=? ORDER BY revision DESC LIMIT 1""",
                (clip,target)).fetchone(),now,translation.MAX_REVISIONS)
            if head is None:
                raise ValueError("Missing recorded translation head")
            translations.append({"target_language":target,**head})
        return {"schema_version":1,"campaign_id":campaign_id,"draft_id":draft_id,
                "clip_id":clip,"account_id":account,"candidate_id":candidate,"platform":platform,
                "draft_sha256":digest,"draft_created_at":created,"observed_at":now,
                "metadata":metadata,"translations":translations,"translations_truncated":len(languages)>MAX_LANGUAGES,
                "read_only":True,"simulated":True,"payload_integrity_checked":False,
                "local_eligibility_checked":False,"account_readiness_checked":False,
                "publication_permission_verified":False,"publishing_enabled":False}


def report(data_dir,raw,*,clock=time.time):
    request=parse_request(raw,MAX_INPUT)
    if not isinstance(request,dict) or set(request)!={"mode","campaign_id","draft_id","options"}:
        raise ValueError("Invalid draft review request")
    mode,cid,did,options=(request[k] for k in ("mode","campaign_id","draft_id","options"))
    _id(cid);_id(did)
    if not isinstance(options,dict):
        raise ValueError("Invalid draft review options")
    if mode=="review":
        if set(options)!=REVIEW_FIELDS:
            raise ValueError("Exact draft review fields required")
        return draft_review.report(data_dir,cid,did,clock=clock,**options)
    if mode!="references" or options:
        raise ValueError("Invalid recorded reference request")
    path=Path(data_dir).expanduser()/DB_NAME
    info=path.lstat()
    if not stat.S_ISREG(info.st_mode) or not 0<info.st_size<=MAX_BYTES:
        raise ValueError("Unsupported database file")
    with closing(sqlite3.connect(path.resolve(strict=True).as_uri()+"?mode=ro",uri=True,timeout=1)) as conn:
        conn.execute("PRAGMA trusted_schema=OFF")
        conn.execute("PRAGMA query_only=ON")
        if conn.execute("PRAGMA user_version").fetchone()[0]!=SCHEMA_VERSION:
            raise ValueError("Incompatible database schema")
        return references(conn,cid,did,clock=clock)
