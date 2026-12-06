"""Generation-bound, metadata-only caption revision removal review.

No disposal command is exposed here. A selection is not authorization, and a
historical receipt is not proof of present absence or secure erasure.
"""
from .advisory_caption_generation import read_locked
from .advisory_caption_history import _select,_parent_locked,_counts,_item,_COLUMNS,_bounded
from .advisory_edit_drafts import _read
from .advisory_edit_recipe import _hex
from .long_transcription import _encode,_hash
from .migrations import SCHEMA_VERSION


def _selection_locked(conn,campaign_id,lineage_sha256,draft_sha256,record_sha256):
    """Return the exact selected row and its text-free generation-bound identity.

    Internal row includes private data; only the selection may enter a report.
    Caller owns the snapshot and, for any future mutation, the writer lock.
    """
    generation,_,_=read_locked(conn)
    _,parent,draft=_parent_locked(conn,campaign_id,lineage_sha256,draft_sha256)
    _counts(conn,campaign_id,lineage_sha256,draft_sha256)
    row=conn.execute("SELECT "+_COLUMNS+" FROM advisory_caption_revisions WHERE campaign_id=? "
        "AND lineage_sha256=? AND draft_sha256=? AND record_sha256=?",
        (campaign_id,lineage_sha256,draft_sha256,record_sha256)).fetchone()
    item=None if row is None else _item(row,parent,draft)
    selection={"schema_version":1,"kind":"advisory-caption-removal-selection-v2",
        "database_schema":SCHEMA_VERSION,"generation":generation,"campaign_id":campaign_id,
        "lineage_sha256":lineage_sha256,"draft_sha256":draft_sha256,"record_sha256":record_sha256,
        "parent_recorded_at":parent["recorded_at"],"draft_recorded_at":draft["recorded_at"],"item":item}
    return row,selection


def preview(conn,campaign_id,lineage_sha256,draft_sha256,record_sha256):
    """Read an exact historical selection and generation in one snapshot."""
    _select(conn,campaign_id,lineage_sha256,draft_sha256)
    if not _hex(record_sha256,64):
        raise ValueError("Invalid caption removal selection")
    with conn:
        conn.execute("BEGIN")
        row,selection=_selection_locked(conn,campaign_id,lineage_sha256,draft_sha256,record_sha256)
        found=row is not None
        return _bounded({**selection,"selection_sha256":_hash(_encode(selection)) if found else None,
            "found":found,"selected_row_count":int(found),"read_only":True,"historical_only":True,
            "record_digest_checked":found,"current_permission_verified":False,"journal_revalidated":False,
            "deletion_performed":False,"deletion_authorized":False,"secure_erasure_verified":False,
            "backup_contents_checked":False,"automatic_eviction_enabled":False,"publishing_enabled":False,
            "limitations":["review_only_no_disposal_operation","generation_is_not_authorization",
                "manual_database_copies_outside_generation_guarantee",
                "local_plaintext_may_remain_in_backups_wal_snapshots_or_freed_pages",
                "no_media_or_parent_removal","no_reclaimable_bytes_estimate",
                "missing_row_does_not_prove_erasure","pending_saves_may_change_storage"]})


def receipt(conn,expected_generation,selection_sha256):
    """Reconcile one supplied opaque identity against the latest stored marker.

    Never disclose unrelated markers or assert that a missing match means a
    removal failed. The future writer must commit marker and removal together.
    """
    if (conn.in_transaction or not _hex(expected_generation,64) or not _hex(selection_sha256,64)
            or conn.execute("PRAGMA user_version").fetchone()!=(SCHEMA_VERSION,)):
        raise ValueError("Invalid caption removal receipt selection")
    with conn:
        conn.execute("BEGIN")
        current,previous,selected=read_locked(conn)
        matched=(previous==expected_generation and selected==selection_sha256)
        return _bounded({"schema_version":1,"kind":"advisory-caption-removal-receipt-lookup-v1",
            "database_schema":SCHEMA_VERSION,"expected_generation":expected_generation,
            "selection_sha256":selection_sha256,"latest_marker_matches":matched,
            "status":"latest_marker_matched" if matched else "unknown",
            "generation_changed":current!=expected_generation,"read_only":True,"historical_only":True,
            "deletion_performed":False,"current_absence_verified":False,"secure_erasure_verified":False,
            "backup_contents_checked":False,"publishing_enabled":False,
            "limitations":["latest_marker_only","marker_is_not_current_absence_or_erasure",
                "missing_match_does_not_prove_failure","restores_clear_marker",
                "manual_database_copies_outside_generation_guarantee"]})


def preview_report(data_dir,campaign_id,lineage_sha256,draft_sha256,record_sha256):
    return _read(data_dir,preview,campaign_id,lineage_sha256,draft_sha256,record_sha256)


def receipt_report(data_dir,expected_generation,selection_sha256):
    return _read(data_dir,receipt,expected_generation,selection_sha256)
