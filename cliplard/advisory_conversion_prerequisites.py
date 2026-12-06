"""Exact combined prerequisite review; not an admission or native receipt.

Both nested reports are rebuilt in one read snapshot. The version-2 digest
binds receipt-aware recorded provenance and the existing conversion review.
"""
import time

from .advisory_caption_history import _select,_bounded
from .advisory_conversion_review import _review_locked
from .advisory_edit_drafts import _read
from .advisory_edit_recipe import _hex
from .long_provenance_review import _inventory_locked
from .long_transcription import _eligible,_encode,_hash


def preview(conn,campaign_id,lineage_sha256,draft_sha256,*,record_sha256,
            expected_base_sha256,expected_revision_sha256,expected_review_sha256,
            expected_prerequisites_sha256=None,clock=time.time):
    """Require a previously reviewed exact selection; never choose a new one."""
    _select(conn,campaign_id,lineage_sha256,draft_sha256)
    if (any(not _hex(v,64) for v in (expected_base_sha256,expected_revision_sha256,expected_review_sha256))
            or any(v is not None and not _hex(v,64) for v in (record_sha256,expected_prerequisites_sha256))):
        raise ValueError("Invalid conversion prerequisite selection")
    with conn:
        conn.execute("BEGIN")
        run,review=_review_locked(conn,campaign_id,lineage_sha256,draft_sha256,
            record_sha256=record_sha256,expected_base_sha256=expected_base_sha256,
            expected_revision_sha256=expected_revision_sha256,
            expected_review_sha256=expected_review_sha256,clock=clock)
        inventory=_inventory_locked(conn,run,expected_journal_sha256=review["journal_sha256"],
            expected_attempt_evidence_sha256=review["attempt_evidence_sha256"],clock=clock)
        if (inventory["campaign_id"]!=campaign_id or inventory["run_id"]!=review["run_id"]
                or inventory["simulated"] is not review["simulated"]
                or inventory["source_audio_ms"]!=review["source_audio_ms"]
                or (inventory["missing_final_attempt_count"]==0)!=review["all_completed_windows_have_evidence"]):
            raise ValueError("Conversion provenance inventory differs")
        identity={"schema_version":2,"kind":"advisory-conversion-prerequisites-v2",
            "campaign_id":campaign_id,"lineage_sha256":lineage_sha256,"draft_sha256":draft_sha256,
            "generation":review["generation"],"review_sha256":review["review_sha256"],
            "inventory_sha256":inventory["inventory_sha256"]}
        digest=_hash(_encode(identity))
        if expected_prerequisites_sha256 is not None and digest!=expected_prerequisites_sha256:
            raise ValueError("Conversion prerequisite review changed")
        result=_bounded({**identity,"prerequisites_sha256":digest,
            "expected_prerequisites_matched":expected_prerequisites_sha256 is not None,
            "conversion_review":review,"recorded_provenance":inventory,
            "read_only":True,"same_snapshot_checked":True,"current_eligibility_checked":True,
            "trusted_runtime_verified":False,"native_seek_verified":False,
            "admission_allowed":False,"rendering_enabled":False,"publishing_enabled":False})
        _eligible(conn,run,clock)
    _eligible(conn,run,clock)
    return result


def report(data_dir,campaign_id,lineage_sha256,draft_sha256,**options):
    return _read(data_dir,preview,campaign_id,lineage_sha256,draft_sha256,**options)
