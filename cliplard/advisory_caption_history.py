"""Bounded, text-free historical advisory caption revision reads.

History verifies stored metadata, not current eligibility or source evidence.
No raw record, replacement text or original caption is returned.
"""
import json

from .advisory_caption_revision import decode
from .advisory_caption_schema import MAX_REVISIONS_PER_DRAFT,MAX_REVISIONS_PER_LINEAGE
from .advisory_caption_storage import _metadata
from .advisory_edit_drafts import _selection,_parent,_lookup_locked,_read
from .advisory_edit_recipe import _hex
from .campaigns import get_campaign
from .migrations import SCHEMA_VERSION

PAGE_SIZE=10
MAX_PAGE=(MAX_REVISIONS_PER_DRAFT-1)//PAGE_SIZE
MAX_RESPONSE_BYTES=65536
_COLUMNS="record_sha256,campaign_id,lineage_sha256,draft_sha256,revision_sha256,record_json,recorded_at"


def _select(conn,campaign_id,lineage_sha256,draft_sha256):
    _selection(conn,campaign_id,lineage_sha256,draft_sha256)
    if not _hex(draft_sha256,64) or conn.execute("PRAGMA user_version").fetchone()!=(SCHEMA_VERSION,):
        raise ValueError("Invalid caption revision history selection")


def _parent_locked(conn,campaign_id,lineage_sha256,draft_sha256):
    campaign=get_campaign(conn,campaign_id)
    parent=_parent(conn,campaign_id,lineage_sha256)
    draft=_lookup_locked(conn,parent,draft_sha256)
    if draft is None:
        raise ValueError("Advisory draft not found")
    return campaign,parent,draft


def _record(row,parent,draft):
    digest,campaign_id,lineage_sha256,draft_sha256,revision_sha256,raw,recorded_at=row
    record=decode(raw,digest)
    recipe=draft["recipe"]
    if ((campaign_id,lineage_sha256,draft_sha256)!=(parent["campaign_id"],parent["lineage_sha256"],draft["draft_sha256"])
            or any(record[k]!=v for k,v in (("campaign_id",campaign_id),("lineage_sha256",lineage_sha256),
                ("draft_sha256",draft_sha256),("revision_sha256",revision_sha256),
                ("compatibility_sha256",recipe["compatibility_sha256"])))
            or record["duration_ms"]!=recipe["trim_end_ms"]-recipe["trim_start_ms"]
            or type(recorded_at) is not int or not draft["recorded_at"]<=recorded_at<=4102444800):
        raise ValueError("Invalid stored caption revision metadata")
    return record


def _item(row,parent,draft):
    record=_record(row,parent,draft)
    return {**_metadata(record,row[0]),"recorded_at":row[6],"persisted":True}


def _flags():
    return {"read_only":True,"historical_only":True,"current_permission_verified":False,
        "current_eligibility_checked":False,"journal_revalidated":False,"exact_replay_matched":False,
        "parent_manifest_checked":True,"draft_recipe_checked":True,"runtime_verified":False,
        "media_duration_verified":False,"editing_authorized":False,"caption_export_authorized":False,
        "candidate_creation_authorized":False,"rendering_enabled":False,"publishing_enabled":False}


def _scope(campaign,parent,draft):
    return {"schema_version":1,"campaign_id":parent["campaign_id"],"lineage_sha256":parent["lineage_sha256"],
        "draft_sha256":draft["draft_sha256"],"campaign_paused":campaign.paused,
        "parent":parent,"draft":draft,**_flags()}


def _counts(conn,campaign_id,lineage_sha256,draft_sha256):
    lineage_count=conn.execute("SELECT COUNT(*) FROM (SELECT 1 FROM advisory_caption_revisions "
        "WHERE campaign_id=? AND lineage_sha256=? LIMIT ?)",
        (campaign_id,lineage_sha256,MAX_REVISIONS_PER_LINEAGE+1)).fetchone()[0]
    total=conn.execute("SELECT COUNT(*) FROM (SELECT 1 FROM advisory_caption_revisions "
        "WHERE campaign_id=? AND lineage_sha256=? AND draft_sha256=? LIMIT ?)",
        (campaign_id,lineage_sha256,draft_sha256,MAX_REVISIONS_PER_DRAFT+1)).fetchone()[0]
    if total>MAX_REVISIONS_PER_DRAFT or lineage_count>MAX_REVISIONS_PER_LINEAGE:
        raise ValueError("Stored caption revision quota exceeded")
    return total


def _bounded(report):
    if len((json.dumps(report)+"\n").encode("utf-8"))>MAX_RESPONSE_BYTES:
        raise ValueError("Caption revision history exceeds response bound")
    return report


def history(conn,campaign_id,lineage_sha256,draft_sha256,*,page=0):
    """One snapshot; stable newest-first ordering, clamped final page."""
    _select(conn,campaign_id,lineage_sha256,draft_sha256)
    if type(page) is not int or not 0<=page<=MAX_PAGE:
        raise ValueError("Invalid caption revision history page")
    with conn:
        conn.execute("BEGIN")
        campaign,parent,draft=_parent_locked(conn,campaign_id,lineage_sha256,draft_sha256)
        total=_counts(conn,campaign_id,lineage_sha256,draft_sha256)
        page=min(page,max(0,(total-1)//PAGE_SIZE))
        rows=conn.execute("SELECT "+_COLUMNS+" FROM advisory_caption_revisions WHERE campaign_id=? "
            "AND lineage_sha256=? AND draft_sha256=? ORDER BY recorded_at DESC,record_sha256 DESC LIMIT ? OFFSET ?",
            (campaign_id,lineage_sha256,draft_sha256,PAGE_SIZE,page*PAGE_SIZE)).fetchall()
        items=[_item(row,parent,draft) for row in rows]
        return _bounded({**_scope(campaign,parent,draft),"page":page,"page_size":PAGE_SIZE,
            "total":total,"items":items,"record_digests_checked":True})


def lookup(conn,campaign_id,lineage_sha256,draft_sha256,record_sha256):
    """Exact historical metadata lookup; a missing row is not a write receipt."""
    _select(conn,campaign_id,lineage_sha256,draft_sha256)
    if not _hex(record_sha256,64):
        raise ValueError("Invalid caption revision record fingerprint")
    with conn:
        conn.execute("BEGIN")
        campaign,parent,draft=_parent_locked(conn,campaign_id,lineage_sha256,draft_sha256)
        _counts(conn,campaign_id,lineage_sha256,draft_sha256)
        row=conn.execute("SELECT "+_COLUMNS+" FROM advisory_caption_revisions WHERE campaign_id=? "
            "AND lineage_sha256=? AND draft_sha256=? AND record_sha256=?",
            (campaign_id,lineage_sha256,draft_sha256,record_sha256)).fetchone()
        item=None if row is None else _item(row,parent,draft)
        return _bounded({**_scope(campaign,parent,draft),"record_sha256":record_sha256,
            "found":item is not None,"item":item,"record_digest_checked":item is not None})


def history_report(data_dir,campaign_id,lineage_sha256,draft_sha256,*,page=0):
    return _read(data_dir,history,campaign_id,lineage_sha256,draft_sha256,page=page)


def lookup_report(data_dir,campaign_id,lineage_sha256,draft_sha256,record_sha256):
    return _read(data_dir,lookup,campaign_id,lineage_sha256,draft_sha256,record_sha256)
