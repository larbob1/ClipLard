"""Exact, metadata-only review of one saved caption revision.

No disposal command exists here. A preview fingerprint identifies reviewed
content, not a database incarnation, removal authorization or erasure proof.
"""
from .advisory_caption_history import lookup,_bounded
from .advisory_edit_drafts import _read
from .long_transcription import _encode,_hash
from .migrations import SCHEMA_VERSION


def preview(conn,campaign_id,lineage_sha256,draft_sha256,record_sha256):
    """Read a verified historical selection without opening source media."""
    result=lookup(conn,campaign_id,lineage_sha256,draft_sha256,record_sha256)
    item=result["item"]
    selection={"schema_version":1,"kind":"advisory-caption-removal-selection-v1",
        "database_schema":SCHEMA_VERSION,"campaign_id":campaign_id,"lineage_sha256":lineage_sha256,
        "draft_sha256":draft_sha256,"record_sha256":record_sha256,
        "parent_recorded_at":result["parent"]["recorded_at"],"draft_recorded_at":result["draft"]["recorded_at"],
        "item":item}
    return _bounded({**selection,"selection_sha256":_hash(_encode(selection)) if item is not None else None,
        "found":item is not None,"selected_row_count":int(item is not None),
        "read_only":True,"historical_only":True,"record_digest_checked":item is not None,
        "current_permission_verified":False,"journal_revalidated":False,"deletion_performed":False,
        "deletion_authorized":False,"secure_erasure_verified":False,"backup_contents_checked":False,
        "automatic_eviction_enabled":False,"publishing_enabled":False,
        "limitations":["review_only_no_disposal_operation","not_a_database_incarnation_token",
            "local_plaintext_may_remain_in_backups_wal_snapshots_or_freed_pages",
            "no_media_or_parent_removal","no_reclaimable_bytes_estimate",
            "missing_row_does_not_prove_erasure","pending_saves_may_change_storage"]})


def preview_report(data_dir,campaign_id,lineage_sha256,draft_sha256,record_sha256):
    return _read(data_dir,preview,campaign_id,lineage_sha256,draft_sha256,record_sha256)
