"""Read-only historical slot lookup; not a reservation receipt or retry."""
from . import publication_drafts as drafts, publication_inspection
from .crop_plans import _hex
from .desktop_validation import parse_request
from .mock_publication_schedule import _public
from .scheduler_config import _epoch,_zone

MAX_INPUT=2048
_FIELDS={"campaign_id","draft_id","account_id","platform","draft_sha256",
         "export_provenance_sha256","scheduled_at","timezone","spacing_seconds"}


def _request(value):
    if not isinstance(value,dict) or set(value)!=_FIELDS:
        raise ValueError("Invalid reservation recovery fields")
    for key in ("campaign_id","draft_id","account_id"):
        drafts._id(value[key])
    if (not isinstance(value["platform"],str) or value["platform"] not in drafts.LIMITS
            or not _hex(value["draft_sha256"]) or not _hex(value["export_provenance_sha256"])
            or type(value["spacing_seconds"]) is not int or not 60<=value["spacing_seconds"]<=86400):
        raise ValueError("Invalid reservation recovery reference")
    _epoch(value["scheduled_at"])
    _zone(value["timezone"])
    return value


def lookup(conn,request):
    request=_request(request)
    if conn.in_transaction:
        raise ValueError("Reservation recovery requires idle connection")
    with conn:
        conn.execute("BEGIN")
        return _lookup_snapshot(conn,request)


def _lookup_snapshot(conn,request,*,now=None):
    if not conn.in_transaction:
        raise ValueError("Reservation lookup requires active transaction")
    cid,did,aid=(request[k] for k in ("campaign_id","draft_id","account_id"))
    # Verify exact campaign/draft/account scope without checking readiness or
    # opening media. Read only bounded stored payloads; no metadata returned.
    draft=conn.execute("""SELECT d.payload_sha256,d.provenance_sha256,d.created_at,a.platform,
        CASE WHEN typeof(d.payload_json)='text' AND length(CAST(d.payload_json AS BLOB))<=?
             THEN d.payload_json ELSE NULL END
        FROM publication_drafts d JOIN campaigns m ON m.id=d.campaign_id
        JOIN mock_accounts a ON a.id=d.account_id
        JOIN rendered_clips r ON r.id=d.clip_id
        JOIN clip_candidates c ON c.id=r.candidate_id
        JOIN transcripts t ON t.id=c.transcript_id AND t.campaign_id=d.campaign_id
        WHERE d.campaign_id=? AND d.id=? AND d.account_id=?""",
        (drafts.MAX_INPUT,cid,did,aid)).fetchone()
    if draft is None:
        raise ValueError("Reservation recovery scope unavailable")
    digest,provenance,created,platform,raw=draft
    if (not _hex(digest) or not _hex(provenance) or platform not in drafts.LIMITS
            or not isinstance(raw,str) or drafts._digest(raw)!=digest):
        raise ValueError("Draft recovery integrity unavailable")
    _epoch(created)
    if now is not None and created>now:
        raise ValueError("Recorded draft postdates observation")
    metadata=drafts._metadata(platform,parse_request(raw,drafts.MAX_INPUT))
    if drafts._json(metadata)!=raw:
        raise ValueError("Noncanonical draft recovery payload")
    same_draft=(digest==request["draft_sha256"] and provenance==request["export_provenance_sha256"]
                and platform==request["platform"])
    rows=conn.execute("""SELECT draft_id,campaign_id,account_id,scheduled_at,timezone,
        spacing_seconds,created_at FROM mock_publication_slots WHERE draft_id=? LIMIT 2""",(did,)).fetchall()
    record=None
    state="absent"
    if rows:
        if len(rows)!=1 or rows[0][:3]!=(did,cid,aid):
            raise ValueError("Invalid recorded reservation scope")
        slot=_public(rows[0])
        if slot["created_at"]<created or now is not None and slot["created_at"]>now:
            raise ValueError("Invalid recorded reservation chronology")
        record={"draft_sha256":digest,"export_provenance_sha256":provenance,
                "platform":platform,"slot":slot}
        state=("matching" if same_draft and all(slot[k]==request[k] for k in
                ("scheduled_at","timezone","spacing_seconds")) else "conflicting")
    elif not same_draft:
        raise ValueError("Reservation recovery draft changed")
    return {"schema_version":1,"reference":dict(request),"state":state,"record":record,
            "read_only":True,"simulated":True,"draft_payload_integrity_checked":True,
            "reservation_attempt_verified":False,"absence_proves_failure":False,
            "media_integrity_checked":False,"local_eligibility_checked":False,
            "account_readiness_checked":False,"attempt_history_checked":False,
            "reservation_written":False,"dispatch_performed":False,
            "publication_permission_verified":False,"published":False,"publishing_enabled":False}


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
