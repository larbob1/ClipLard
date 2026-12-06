"""Read-only lookup of a recorded draft pair, not a creation receipt or retry."""
from . import publication_drafts as drafts, publication_inspection
from .crop_plans import _hex
from .desktop_validation import parse_request
from .scheduler_config import _epoch

MAX_INPUT=1024
_FIELDS={"campaign_id","clip_id","account_id","platform","metadata_sha256","export_provenance_sha256"}


def _request(request):
    if not isinstance(request,dict) or set(request)!=_FIELDS:
        raise ValueError("Invalid draft recovery fields")
    for key in ("campaign_id","clip_id","account_id"):
        drafts._id(request[key])
    if (not isinstance(request["platform"],str) or request["platform"] not in drafts.LIMITS
            or not _hex(request["metadata_sha256"]) or not _hex(request["export_provenance_sha256"])):
        raise ValueError("Invalid draft recovery reference")
    return request


def lookup(conn,request):
    """Read one snapshot. Never interpret absence as proof a write failed."""
    request=_request(request)
    if conn.in_transaction:
        raise ValueError("Draft recovery requires idle connection")
    with conn:
        conn.execute("BEGIN")
        return _lookup_snapshot(conn,request)


def _lookup_snapshot(conn,request,*,now=None):
    if not conn.in_transaction:
        raise ValueError("Draft lookup requires active transaction")
    cid,clip,aid=(request[k] for k in ("campaign_id","clip_id","account_id"))
    scope=conn.execute("""SELECT t.campaign_id FROM rendered_clips r
        JOIN clip_candidates c ON c.id=r.candidate_id
        JOIN transcripts t ON t.id=c.transcript_id
        JOIN campaigns m ON m.id=t.campaign_id WHERE r.id=?""",(clip,)).fetchone()
    account=conn.execute("SELECT platform FROM mock_accounts WHERE id=?",(aid,)).fetchone()
    if scope!=(cid,) or account is None or account[0] not in drafts.LIMITS:
        raise ValueError("Draft recovery scope unavailable")
    platform=account[0]
    # Avoid loading an unbounded/corrupt payload; only one pair may exist.
    rows=conn.execute("""SELECT id,campaign_id,payload_sha256,provenance_sha256,created_at,
        CASE WHEN typeof(payload_json)='text' AND length(CAST(payload_json AS BLOB))<=?
             THEN payload_json ELSE NULL END
        FROM publication_drafts WHERE clip_id=? AND account_id=? LIMIT 2""",
        (drafts.MAX_INPUT,clip,aid)).fetchall()
    record=None
    state="absent"
    if rows:
        if len(rows)!=1:
            raise ValueError("Ambiguous draft recovery record")
        identifier,stored_campaign,digest,provenance,created,raw=rows[0]
        drafts._id(identifier)
        if (stored_campaign!=cid or not _hex(digest) or not _hex(provenance)
                or type(created) is not int or not 0<=created<=4102444800
                or now is not None and created>now
                or not isinstance(raw,str) or drafts._digest(raw)!=digest):
            raise ValueError("Draft recovery record integrity unavailable")
        metadata=drafts._metadata(platform,parse_request(raw,drafts.MAX_INPUT))
        if drafts._json(metadata)!=raw:
            raise ValueError("Noncanonical draft recovery payload")
        record={"id":identifier,"platform":platform,"payload_sha256":digest,
                "export_provenance_sha256":provenance,"created_at":created}
        state=("matching" if platform==request["platform"] and digest==request["metadata_sha256"]
               and provenance==request["export_provenance_sha256"] else "conflicting")
    elif platform!=request["platform"]:
        raise ValueError("Draft recovery account platform changed")
    return {"schema_version":1,"reference":dict(request),"state":state,"record":record,
            "read_only":True,"simulated":True,"payload_integrity_checked":record is not None,
            "creation_attempt_verified":False,"absence_proves_failure":False,
            "media_integrity_checked":False,"local_eligibility_checked":False,
            "account_readiness_checked":False,"publication_permission_verified":False,
            "draft_written":False,"publishing_enabled":False}


def observe_locked(conn,request,now):
    """Staged journal observation within caller-owned transaction.

    This is recorded-only evidence, never a write receipt, current
    eligibility check, dispatch, or permission to retry.
    """
    _epoch(now)
    request=_request(request)
    return {**_lookup_snapshot(conn,request,now=now),"observed_at":now}


def report(data_dir,raw):
    request=_request(parse_request(raw,MAX_INPUT))
    with publication_inspection.database(data_dir) as conn:
        return lookup(conn,request)
