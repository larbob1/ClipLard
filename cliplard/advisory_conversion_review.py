"""Metadata-only review of an exact saved advisory edit for future conversion.

This is deliberately not a production candidate, render or export gate.
Recorded evidence and reconstructed bytes cannot attest native inference.
"""
import json
import time

from .advisory_caption_generation import read_locked
from .advisory_caption_history import _select,_counts,_record,_COLUMNS,_bounded
from .advisory_coordinate_adapter import prepare as prepare_coordinates
from .advisory_edit_drafts import _reconstruct_saved_locked,_read
from .advisory_edit_recipe import _hex
from .long_transcription import _eligible,_encode,_hash


def review(conn,campaign_id,lineage_sha256,draft_sha256,*,record_sha256,
           expected_base_sha256,expected_revision_sha256,expected_review_sha256=None,
           clock=time.time):
    """Require an explicit original (None) or exact saved correction selection.

    Never silently choose a revision or fall back to original text.
    Fingerprint binds generation and selected metadata, not authorization.
    """
    _select(conn,campaign_id,lineage_sha256,draft_sha256)
    if (any(not _hex(v,64) for v in (expected_base_sha256,expected_revision_sha256))
            or any(v is not None and not _hex(v,64) for v in (record_sha256,expected_review_sha256))):
        raise ValueError("Invalid advisory conversion selection")
    with conn:
        conn.execute("BEGIN")
        run,response=_review_locked(conn,campaign_id,lineage_sha256,draft_sha256,
            record_sha256=record_sha256,expected_base_sha256=expected_base_sha256,
            expected_revision_sha256=expected_revision_sha256,
            expected_review_sha256=expected_review_sha256,clock=clock)
        _eligible(conn,run,clock)
    _eligible(conn,run,clock)
    return response


def _review_locked(conn,campaign_id,lineage_sha256,draft_sha256,*,record_sha256,
                   expected_base_sha256,expected_revision_sha256,expected_review_sha256,clock):
    """Internal exact reconstruction; caller owns transaction and final eligibility checks."""
    if not conn.in_transaction:
        raise ValueError("Conversion review requires transaction")
    generation,_,_=read_locked(conn)
    _counts(conn,campaign_id,lineage_sha256,draft_sha256)
    run,parent,draft,compatibility,cues=_reconstruct_saved_locked(
        conn,campaign_id,lineage_sha256,draft_sha256,clock=clock)
    recorded_at=None
    record_json=None
    if record_sha256 is not None:
        row=conn.execute("SELECT "+_COLUMNS+" FROM advisory_caption_revisions WHERE "
            "campaign_id=? AND lineage_sha256=? AND draft_sha256=? AND record_sha256=?",
            (campaign_id,lineage_sha256,draft_sha256,record_sha256)).fetchone()
        if row is None:
            raise ValueError("Selected caption revision not found")
        record=_record(row,parent,draft)
        if (record["base_sha256"]!=expected_base_sha256 or
                record["revision_sha256"]!=expected_revision_sha256 or
                not run["created_at"]<=row[6]<=int(clock())):
            raise ValueError("Selected caption revision differs")
        recorded_at=row[6]
        record_json=row[5]
    projection=prepare_coordinates(draft["recipe"],draft_sha256,compatibility,cues,
        expected_base_sha256=expected_base_sha256,expected_revision_sha256=expected_revision_sha256,
        record_sha256=record_sha256,record_json=record_json)
    coordinate=json.loads(projection.manifest_json)
    identity={"schema_version":2,"kind":"advisory-conversion-review-v2",
        "campaign_id":campaign_id,"lineage_sha256":lineage_sha256,"draft_sha256":draft_sha256,
        "generation":generation,"run_id":parent["run_id"],"journal_sha256":parent["journal_sha256"],
        "attempt_evidence_sha256":parent["attempt_evidence_sha256"],
        "compatibility_sha256":compatibility["compatibility_sha256"],
        "parent_recorded_at":parent["recorded_at"],"draft_recorded_at":draft["recorded_at"],
        "record_sha256":record_sha256,"recorded_at":recorded_at,
        "caption_selection":"original" if record_sha256 is None else "saved_revision",
        "source_audio_ms":compatibility["source_audio_ms"],
        "source_start_ms":compatibility["source_start_ms"],"source_end_ms":compatibility["source_end_ms"],
        "duration_ms":coordinate["output_duration_ms"],"base_sha256":coordinate["base_sha256"],
        "revision_sha256":coordinate["revision_sha256"],"cue_count":coordinate["cue_count"],
        "changed_count":coordinate["changed_count"],"srt_sha256":coordinate["srt_sha256"],"srt_bytes":coordinate["srt_bytes"],
        "coordinate_manifest_sha256":projection.manifest_sha256,
        "caption_time_basis":coordinate["caption_time_basis"],
        "coordinate_arithmetic_checked":True,
        "simulated":parent["simulated"],
        "all_completed_windows_have_evidence":parent["all_completed_windows_have_evidence"]}
    digest=_hash(_encode(identity))
    if expected_review_sha256 is not None and digest!=expected_review_sha256:
        raise ValueError("Advisory conversion review changed")
    blockers=["native_runtime_provenance_unverified","native_media_duration_and_seek_unverified",
              "production_coordinate_adapter_not_implemented","production_authorization_not_implemented"]
    if identity["simulated"]:
        blockers.append("simulated_run")
    if not identity["all_completed_windows_have_evidence"]:
        blockers.append("incomplete_recorded_attempt_evidence")
    if not identity["cue_count"]:
        blockers.append("no_complete_caption_cues")
    response=_bounded({**identity,"review_sha256":digest,
        "expected_review_matched":expected_review_sha256 is not None,"blockers":blockers,
        "read_only":True,"advisory_only":True,"exact_replay_matched":True,
        "current_eligibility_checked":True,"runtime_verified":False,"media_duration_verified":False,
        "production_lineage_verified":False,"legacy_insert_authorized":False,
        "candidate_creation_authorized":False,"caption_export_authorized":False,
        "rendering_enabled":False,"publishing_enabled":False,"conversion_ready":False})
    return run,response


def report(data_dir,campaign_id,lineage_sha256,draft_sha256,**options):
    return _read(data_dir,review,campaign_id,lineage_sha256,draft_sha256,**options)
