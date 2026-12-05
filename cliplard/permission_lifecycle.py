"""Read-only permission lifecycle reports and local export provenance manifests."""
import re
from pathlib import Path
import time

from .campaigns import get_campaign
from .desktop_permissions import _resolve,_snapshot
from .permission_evidence import evidence_summary
from .clip_library import _row as clip_row


def _id(value):
    if not isinstance(value,str) or not re.fullmatch(r"[0-9a-f]{32}",value):
        raise ValueError("Invalid identifier")
    return value


def _now(clock):
    now=int(clock())
    if not 0<=now<=2**53-1-90*86400:
        raise ValueError("Invalid observation time")
    return now


def permission_warnings(conn,campaign_id,*,days=30,clock=time.time):
    if conn.in_transaction or type(days) is not int or not 1<=days<=90:
        raise ValueError("Invalid warning request")
    _id(campaign_id)
    now=_now(clock)
    with conn:
        conn.execute("BEGIN")
        get_campaign(conn,campaign_id)
        return _warnings_locked(conn,campaign_id,days,now)


def _warnings_locked(conn,campaign_id,days,now):
    if not conn.in_transaction:
        raise ValueError("Warning report requires active transaction")
    rows=conn.execute("""SELECT CASE
        WHEN v.rights_status='revoked' OR p.revoked=1 THEN 'revoked'
        WHEN p.path IS NULL OR p.recorded_at>? THEN 'unverified'
        WHEN p.expires_at<=? THEN 'expired'
        WHEN p.expires_at<=? THEN 'expiring'
        ELSE 'recorded' END AS status,COUNT(*)
        FROM campaign_candidates c JOIN source_videos v ON v.path=c.path
        LEFT JOIN local_permissions p ON p.campaign_id=c.campaign_id AND p.path=c.path
        WHERE c.campaign_id=? GROUP BY status""",(now,now,now+days*86400,campaign_id))
    counts=dict.fromkeys(("revoked","unverified","expired","expiring","recorded"),0)
    counts.update(dict(rows))
    return {"campaign_id":campaign_id,"observed_at":now,"warning_days":days,"counts":counts,
            "total":sum(counts.values()),"publishing_enabled":False}


def revocation_impact(conn,campaign_id,source_id):
    if conn.in_transaction:
        raise ValueError("Impact preview requires idle connection")
    with conn:
        conn.execute("BEGIN")
        path=_resolve(conn,campaign_id,source_id)
        candidate,permission=_snapshot(conn,campaign_id,path)
        return _impact_locked(conn,campaign_id,source_id,path,candidate,permission)


def _impact_locked(conn,campaign_id,source_id,path,candidate,permission):
    if not conn.in_transaction:
        raise ValueError("Impact preview requires active transaction")
    scope=(campaign_id,path)
    transcript_count=conn.execute("SELECT COUNT(*) FROM transcripts WHERE campaign_id=? AND path=?",scope).fetchone()[0]
    candidates=dict(conn.execute("""SELECT k.state,COUNT(*) FROM clip_candidates k
        JOIN transcripts t ON t.id=k.transcript_id WHERE t.campaign_id=? AND t.path=? GROUP BY k.state""",scope))
    exports=dict(conn.execute("""SELECT r.state,COUNT(*) FROM rendered_clips r
        JOIN clip_candidates k ON k.id=r.candidate_id JOIN transcripts t ON t.id=k.transcript_id
        WHERE t.campaign_id=? AND t.path=? GROUP BY r.state""",scope))
    # Guard JSON extraction on malformed historical records; count them separately.
    tasks=dict(conn.execute("""SELECT m.state,COUNT(*) FROM media_tasks m
        WHERE m.campaign_id=? AND (CASE WHEN json_valid(m.request_json) THEN
            CASE WHEN m.kind='transcribe' THEN json_extract(m.request_json,'$.path')=?
            WHEN m.kind='render' THEN EXISTS(SELECT 1 FROM clip_candidates k
                JOIN transcripts t ON t.id=k.transcript_id WHERE t.campaign_id=m.campaign_id
                AND t.path=? AND k.id=json_extract(m.request_json,'$.candidate.id'))
            ELSE 0 END ELSE 0 END) GROUP BY m.state""",(campaign_id,path,path)))
    unknown=conn.execute("""SELECT COUNT(*) FROM media_tasks WHERE campaign_id=?
        AND NOT json_valid(request_json)""",(campaign_id,)).fetchone()[0]
    return {"campaign_id":campaign_id,"source_id":source_id,"permission_exists":permission is not None,
            "revoked":candidate[2]=="revoked" or bool(permission and permission[3]),"transcripts":transcript_count,
            "candidates":candidates,"exports":exports,"media_tasks":tasks,"unclassified_malformed_tasks":unknown,
            "changed_records":0,"deleted":0,"publishing_enabled":False}


def export_manifest(conn,campaign_id,clip_id):
    """Return stored export provenance only; no byte check or publication grant."""
    if conn.in_transaction:
        raise ValueError("Manifest requires idle connection")
    _id(campaign_id)
    _id(clip_id)
    with conn:
        conn.execute("BEGIN")
        row=clip_row(conn,campaign_id,clip_id)
        if row["state"]!="exported":
            raise ValueError("Only exported records have manifests")
        source=conn.execute("""SELECT t.path,k.start_ms,k.end_ms,p.sha256,p.evidence,p.recorded_at,p.revoked,
                p.expires_at,v.rights_status
            FROM clip_candidates k JOIN transcripts t ON t.id=k.transcript_id
            JOIN source_videos v ON v.path=t.path LEFT JOIN local_permissions p
            ON p.campaign_id=t.campaign_id AND p.path=t.path WHERE k.id=? AND t.campaign_id=?""",
            (row["candidate_id"],campaign_id)).fetchone()
        if source is None:
            raise ValueError("Export source unavailable")
        path,start,end,digest,evidence,recorded,revoked,expires,global_status=source
        current=evidence_summary(evidence) if digest==row["source_sha256"] else {"kind":"unavailable","attribution":None}
        return {"schema_version":1,"campaign_id":campaign_id,"clip_id":clip_id,
                "filename":Path(row["path"]).name[:255],"source_filename":Path(path).name[:255],
                "candidate_id":row["candidate_id"],"start_ms":start,"end_ms":end,
                "output_sha256":row["output_sha256"],"source_sha256":row["source_sha256"],
                "transcript_sha256":row["transcript_sha256"],"profile":row["profile"],
                "size_bytes":row["size_bytes"],"created_at":row["created_at"],
                "caption_sha256":row["caption_sha256"],"crop_plan_sha256":row["crop_plan_sha256"],
                "current_recorded_attribution":current["attribution"],"current_evidence_kind":current["kind"],
                "current_recorded_at":recorded,"current_expires_at":expires,
                "current_record_revoked":bool(revoked or global_status=="revoked"),
                "current_record_matches_source_digest":digest==row["source_sha256"],
                "historical_attribution_verified":False,"file_integrity_checked":False,
                "publishing_enabled":False}
