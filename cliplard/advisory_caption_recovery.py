"""Explicit saved-caption recovery, never historical text disclosure.

Reconstruct every original cue and the saved correction on every page.
Only requested page text is returned; no full private patch payload.
"""
import json
import time

from .advisory_caption_history import _select,_counts,_record,_COLUMNS
from .advisory_caption_pages import _page,MAX_PAGE,MAX_RESPONSE_BYTES
from .advisory_caption_revision import replay
from .advisory_caption_storage import _metadata
from .advisory_edit_drafts import _reconstruct_saved_locked,_read
from .advisory_edit_recipe import _hex
from .long_transcription import _eligible


def replay_page(conn,campaign_id,lineage_sha256,draft_sha256,record_sha256,*,
                expected_base_sha256,expected_revision_sha256,page=0,clock=time.time):
    """Read one exact stored revision page with fresh eligibility.

    The immutable record fingerprint and both preview identities are required
    even on page zero. Historical metadata alone cannot grant text access.
    """
    _select(conn,campaign_id,lineage_sha256,draft_sha256)
    if (any(not _hex(v,64) for v in (record_sha256,expected_base_sha256,expected_revision_sha256))
            or type(page) is not int or not 0<=page<=MAX_PAGE):
        raise ValueError("Invalid stored caption replay selection")
    with conn:
        conn.execute("BEGIN")
        _counts(conn,campaign_id,lineage_sha256,draft_sha256)
        run,parent,draft,compatibility,cues=_reconstruct_saved_locked(
            conn,campaign_id,lineage_sha256,draft_sha256,clock=clock)
        row=conn.execute("SELECT "+_COLUMNS+" FROM advisory_caption_revisions WHERE campaign_id=? "
            "AND lineage_sha256=? AND draft_sha256=? AND record_sha256=?",
            (campaign_id,lineage_sha256,draft_sha256,record_sha256)).fetchone()
        if row is None:
            raise ValueError("Saved caption revision not found")
        record=_record(row,parent,draft)
        if (record["base_sha256"]!=expected_base_sha256
                or record["revision_sha256"]!=expected_revision_sha256
                or row[6]<run["created_at"] or row[6]>int(clock())):
            raise ValueError("Saved caption revision selection differs")
        result=replay(row[5],record_sha256,draft["recipe"],draft_sha256,compatibility,cues)
        caption_page=_page(result,campaign_id,lineage_sha256,compatibility["compatibility_sha256"],page)
        # The nested preview is an in-memory reconstruction, not a new save.
        # Persistence of the selected record is represented by the receipt.
        response={"schema_version":1,"campaign_id":campaign_id,"lineage_sha256":lineage_sha256,
            "draft_sha256":draft_sha256,"record_sha256":record_sha256,
            "record":{**_metadata(record,record_sha256),"recorded_at":row[6],"persisted":True},
            "caption_page":caption_page,"read_only":True,"historical_only":False,
            "exact_replay_matched":True,"record_digest_checked":True,"journal_revalidated":True,
            "current_eligibility_checked":True,"runtime_verified":False,"media_duration_verified":False,
            "editing_authorized":False,"caption_export_authorized":False,"candidate_creation_authorized":False,
            "rendering_enabled":False,"publishing_enabled":False}
        if len((json.dumps(response)+"\n").encode("utf-8"))>MAX_RESPONSE_BYTES:
            raise ValueError("Saved caption replay exceeds transport bound")
        _eligible(conn,run,clock)
    # Do not return text if the source changed after the snapshot was released.
    _eligible(conn,run,clock)
    return response


def replay_report(data_dir,campaign_id,lineage_sha256,draft_sha256,record_sha256,**options):
    return _read(data_dir,replay_page,campaign_id,lineage_sha256,draft_sha256,record_sha256,**options)
