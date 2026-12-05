"""Explicit, campaign-scoped permission management for registered source IDs."""
import hashlib
import json
from .desktop_validation import parse_request
from pathlib import Path
import re
import time

from .campaigns import get_campaign
from .eligibility import _candidate,record_local_permission,revoke_local_permission,local_processing_eligibility
from .processing_input import _permission,DEFAULT_MAX_BYTES
from .discovery import VIDEO_SUFFIXES
from .permission_evidence import encode_evidence

MAX_SOURCE_LOOKUP=100000
MAX_REQUEST_BYTES=16384


def _resolve(conn,campaign_id,source_id):
    if not isinstance(campaign_id,str) or not re.fullmatch(r"[0-9a-f]{32}",campaign_id) or (
            not isinstance(source_id,str) or not re.fullmatch(r"[0-9a-f]{64}",source_id)):
        raise ValueError("Invalid source identifier")
    get_campaign(conn,campaign_id)
    for (path,) in conn.execute("SELECT path FROM campaign_candidates WHERE campaign_id=? ORDER BY path LIMIT ?",
                                (campaign_id,MAX_SOURCE_LOOKUP)):
        if hashlib.sha256((campaign_id+"\0"+path).encode()).hexdigest()==source_id:
            return path
    raise ValueError("Unknown source or lookup limit exceeded")


def _snapshot(conn,campaign_id,path):
    candidate=_candidate(conn,campaign_id,path)
    if candidate is None:
        raise ValueError("Source not registered")
    return candidate,_permission(conn,campaign_id,path)


def _revision(snapshot):
    return hashlib.sha256(json.dumps(snapshot,separators=(",",":")).encode()).hexdigest()


def source_detail(conn,campaign_id,source_id,*,clock=time.time):
    if conn.in_transaction:
        raise ValueError("Source detail requires idle connection")
    with conn:
        conn.execute("BEGIN")
        path=_resolve(conn,campaign_id,source_id)
        snapshot=_snapshot(conn,campaign_id,path)
        if len(path)>4096:
            raise ValueError("Source path exceeds desktop limit")
        candidate,permission=snapshot
        # Local import avoids the existing lifecycle -> desktop resolver dependency.
        from .permission_lifecycle import _now,_warnings_locked,_impact_locked
        now=_now(clock)
        warnings=_warnings_locked(conn,campaign_id,30,now)
        impact=_impact_locked(conn,campaign_id,source_id,path,candidate,permission)
        # Count stored related records, not deletions or verified eligibility.
        summary={"observed_at":now,"warning_days":30,"campaign_counts":warnings["counts"],
                 "campaign_total":warnings["total"],"transcripts":impact["transcripts"],
                 "candidates":sum(impact["candidates"].values()),
                 "exports":sum(impact["exports"].values()),
                 "media_tasks":sum(impact["media_tasks"].values()),
                 "queued_tasks":impact["media_tasks"].get("queued",0),
                 "running_tasks":impact["media_tasks"].get("running",0),
                 "unclassified_malformed_tasks":impact["unclassified_malformed_tasks"],
                 "file_integrity_checked":False,"changed_records":0,"publishing_enabled":False}
        return {"id":source_id,"campaign_id":campaign_id,"path":path,
                "size_bytes":candidate[0],"globally_revoked":candidate[2]=="revoked",
                "permission_exists":permission is not None,
                "recorded_at":permission[1] if permission else None,
                "expires_at":permission[2] if permission else None,
                "revoked":bool(permission and permission[3]),
                "revision":_revision(snapshot),"review_summary":summary,"publishing_enabled":False}


def change_permission(conn,payload,*,clock=time.time):
    if conn.in_transaction:
        raise ValueError("Invalid permission request")
    data=parse_request(payload,MAX_REQUEST_BYTES)
    base={"action","campaign_id","source_id","revision","confirmed"}
    if not isinstance(data,dict) or data.get("confirmed") is not True:
        raise ValueError("Explicit permission review required")
    action=data.get("action")
    if action=="record":
        fields=base|{"evidence","expires_at"}
    elif action=="revoke":
        fields=base
    else:
        raise ValueError("Invalid permission action")
    if set(data)!=fields or not isinstance(data["revision"],str) or not re.fullmatch(r"[0-9a-f]{64}",data["revision"]):
        raise ValueError("Invalid permission fields")
    campaign_id,source_id=data["campaign_id"],data["source_id"]
    now=int(clock())
    with conn:
        conn.execute("BEGIN IMMEDIATE")
        path=_resolve(conn,campaign_id,source_id)
        snapshot=_snapshot(conn,campaign_id,path)
        if _revision(snapshot)!=data["revision"]:
            raise ValueError("Source or permission changed; refresh")
        if action=="record":
            evidence=data["evidence"]
            if isinstance(evidence,dict):
                evidence=encode_evidence(evidence)
            if (not isinstance(evidence,str) or not evidence.strip() or len(evidence)>2000
                    or any(ord(c)<32 or ord(c)==127 or 0xD800<=ord(c)<=0xDFFF for c in evidence)):
                raise ValueError("Documented permission reference required")
            if (Path(path).suffix.lower() not in VIDEO_SUFFIXES or
                    snapshot[0][0]>DEFAULT_MAX_BYTES or Path(path).stat().st_size>DEFAULT_MAX_BYTES):
                raise ValueError("Unsupported source size or extension")
            record_local_permission(conn,campaign_id,path,evidence,now=now,expires_at=data["expires_at"])
        else:
            if snapshot[1] is None or snapshot[1][3]:
                raise ValueError("No active record to revoke")
            revoke_local_permission(conn,campaign_id,path)
    return {"id":source_id,"action":action,"publishing_enabled":False}


def check_source(conn,campaign_id,source_id,*,clock=time.time):
    if conn.in_transaction:
        raise ValueError("Source check requires idle connection")
    path=_resolve(conn,campaign_id,source_id)
    before=_snapshot(conn,campaign_id,path)
    if before[0][0]>DEFAULT_MAX_BYTES:
        raise ValueError("Source exceeds desktop check limit")
    state=local_processing_eligibility(conn,campaign_id,path,now=int(clock()))
    if _snapshot(conn,campaign_id,path)!=before:
        raise ValueError("Source changed during check")
    return {"id":source_id,"eligibility":state,"publishing_enabled":False}
