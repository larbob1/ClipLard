"""Confirmed single-row logical removal; no desktop route.

Caller must review the exact generation-bound preview and explicitly disclose
that copies may retain private text. This operation never erases backups.
"""
from contextlib import closing
from .long_lineage_history import _open,_check_schema
from .advisory_caption_generation import require_locked,advance_locked,read_locked
from .advisory_caption_retention import _selection_locked
from .advisory_caption_history import _select,_bounded,_parent_locked
from .advisory_edit_recipe import _hex
from .long_transcription import _encode,_hash


def remove(conn,campaign_id,lineage_sha256,draft_sha256,record_sha256,*,
           expected_generation=None,expected_selection_sha256=None,confirmed=False):
    """Commit exactly one logical removal and generation rotation together.

    Missing/stale selection is never a successful no-op. No source access or
    permission is required. Caller supplies an idle trusted local connection.
    """
    if confirmed is not True or any(not _hex(v,64) for v in
            (record_sha256,expected_generation,expected_selection_sha256)):
        raise ValueError("Explicit caption removal confirmation required")
    _select(conn,campaign_id,lineage_sha256,draft_sha256)
    if conn.execute("PRAGMA foreign_keys").fetchone()!=(1,):
        raise ValueError("Caption removal requires foreign keys")
    scope=(campaign_id,lineage_sha256,draft_sha256,record_sha256)
    with conn:
        conn.execute("BEGIN IMMEDIATE")
        require_locked(conn,expected_generation)
        # No triggers or temp shadow tables are part of the supported schema.
        if (conn.execute("SELECT 1 FROM main.sqlite_schema WHERE type='trigger' LIMIT 1").fetchone()
                or conn.execute("SELECT 1 FROM temp.sqlite_schema LIMIT 1").fetchone()):
            raise ValueError("Unexpected caption removal database objects")
        row,selection=_selection_locked(conn,*scope)
        if row is None or _hash(_encode(selection))!=expected_selection_sha256:
            raise ValueError("Confirmed caption removal selection differs")
        _,parent,draft=_parent_locked(conn,*scope[:3])
        changes=conn.total_changes
        cursor=conn.execute("DELETE FROM main.advisory_caption_revisions WHERE campaign_id=? AND "
            "lineage_sha256=? AND draft_sha256=? AND record_sha256=? AND revision_sha256=? "
            "AND record_json=? AND recorded_at=?",(*scope,row[4],row[5],row[6]))
        if cursor.rowcount!=1 or conn.total_changes!=changes+1:
            raise ValueError("Caption removal affected unexpected rows")
        new_generation=advance_locked(conn,expected_generation,removed_selection_sha256=expected_selection_sha256)
        if conn.total_changes!=changes+2:
            raise ValueError("Caption removal affected unexpected rows")
        remaining,_=_selection_locked(conn,*scope)
        _,after_parent,after_draft=_parent_locked(conn,*scope[:3])
        if (remaining is not None or parent!=after_parent or draft!=after_draft
                or read_locked(conn)!=(new_generation,expected_generation,expected_selection_sha256)
                or conn.execute("PRAGMA foreign_key_check").fetchone() is not None):
            raise ValueError("Caption removal integrity check failed")
        result=_bounded({"schema_version":1,"kind":"advisory-caption-removal-receipt-v1",
            "campaign_id":campaign_id,"lineage_sha256":lineage_sha256,"draft_sha256":draft_sha256,
            "record_sha256":record_sha256,"expected_generation":expected_generation,
            "selection_sha256":expected_selection_sha256,"removed_row_count":1,
            "deletion_performed":True,"generation_rotated":True,"parent_preserved":True,
            "logical_removal_only":True,"secure_erasure_verified":False,"backup_contents_checked":False,
            "publishing_enabled":False})
    return result


def remove_report(data_dir,campaign_id,lineage_sha256,draft_sha256,record_sha256,*,
                  expected_generation=None,expected_selection_sha256=None,confirmed=False):
    """Existing current-schema database only; never create or migrate."""
    if (confirmed is not True or not _hex(campaign_id,32) or
            any(not _hex(v,64) for v in (lineage_sha256,draft_sha256,record_sha256,
                                        expected_generation,expected_selection_sha256))):
        raise ValueError("Explicit caption removal confirmation required")
    with closing(_open(data_dir,"rw")) as conn:
        _check_schema(conn)
        conn.execute("PRAGMA foreign_keys=ON")
        return remove(conn,campaign_id,lineage_sha256,draft_sha256,record_sha256,
            expected_generation=expected_generation,expected_selection_sha256=expected_selection_sha256,
            confirmed=True)
