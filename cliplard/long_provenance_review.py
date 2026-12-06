"""Inventory recorded long-run provenance without attesting native execution.

Existing experimental attempt rows bind a runtime *review* digest, not a
trusted execution receipt. No caller-provided evidence upgrades this report.
"""
import time

from .advisory_edit_recipe import _hex
from .long_attempt_evidence import inspect_locked,_read_report
from .long_execution_reader import _inspect_locked as inspect_observations_locked
from .long_transcription import _merged_run_locked,_plan,_eligible,_encode,_hash


def preview(conn,campaign_id,run_id,*,expected_journal_sha256,
            expected_attempt_evidence_sha256,expected_inventory_sha256=None,
            clock=time.time):
    """Reconstruct exact completed journal and inventory final-attempt evidence.

    The inventory binds the complete ordered window plan and payload hashes,
    including missing recorded attempts. It contains no transcript text,
    local paths, model paths or executable commands.
    """
    if (conn.in_transaction or not _hex(campaign_id,32) or not _hex(run_id,32)
            or not _hex(expected_journal_sha256,64) or not _hex(expected_attempt_evidence_sha256,64)
            or (expected_inventory_sha256 is not None and not _hex(expected_inventory_sha256,64))):
        raise ValueError("Invalid provenance review selection")
    with conn:
        conn.execute("BEGIN")
        run,merged=_merged_run_locked(conn,campaign_id,run_id,clock=clock,include_lineage=True)
        if (merged["journal_sha256"]!=expected_journal_sha256 or
                merged["attempt_evidence_sha256"]!=expected_attempt_evidence_sha256):
            raise ValueError("Recorded provenance selection changed")
        result=_inventory_locked(conn,run,expected_journal_sha256=expected_journal_sha256,
            expected_attempt_evidence_sha256=expected_attempt_evidence_sha256,
            expected_inventory_sha256=expected_inventory_sha256,clock=clock)
        _eligible(conn,run,clock)
    _eligible(conn,run,clock)
    return result


def _inventory_locked(conn,run,*,expected_journal_sha256,expected_attempt_evidence_sha256,
                      expected_inventory_sha256=None,clock=time.time):
    """Internal only: caller must already have reconstructed exact journal
    and verified eligibility in this same transaction. No independent claim."""
    if not conn.in_transaction:
        raise ValueError("Recorded provenance inventory requires transaction")
    campaign_id,run_id=run["campaign_id"],run["id"]
    windows=_plan(run)
    evidence=inspect_locked(conn,run,windows)
    if evidence["attempt_evidence_sha256"]!=expected_attempt_evidence_sha256:
        raise ValueError("Recorded attempt evidence changed")
    final={(v["window_index"],v["attempt"]):v for v in evidence["attempts"] if v["state"]=="completed"}
    rows=conn.execute("""SELECT window_index,attempts,payload_sha256
        FROM long_transcription_windows WHERE run_id=? ORDER BY window_index LIMIT 257""",
        (run_id,)).fetchall()
    if [row[0] for row in rows]!=list(range(len(windows))):
        raise ValueError("Recorded provenance window mismatch")
    inventory=[]
    review_digests=set()
    for window,(index,attempt,payload) in zip(windows,rows):
        item=final.get((index,attempt))
        if item is not None:
            if item["payload_sha256"]!=payload:
                raise ValueError("Recorded provenance payload differs")
            review_digests.add(item["review_sha256"])
        inventory.append({"index":index,"start_ms":window.start_ms,"end_ms":window.end_ms,
            "core_start_ms":window.core_start_ms,"core_end_ms":window.core_end_ms,
            "attempt":attempt,"payload_sha256":payload,
            "recorded_runtime_review_sha256":None if item is None else item["review_sha256"],
            "recorded_started_at":None if item is None else item["started_at"]})
    covered=len(final)
    if covered!=evidence["completed_windows_with_evidence"]:
        raise ValueError("Recorded provenance coverage differs")
    observations=inspect_observations_locked(conn,run,clock=clock)
    if (observations["window_count"]!=len(windows)
            or observations["completed_window_count"]!=len(windows)
            or observations["recorded_observation_count"]>covered):
        raise ValueError("Recorded observation coverage differs")
    identity={"schema_version":2,"kind":"long-recorded-provenance-inventory-v2",
        "campaign_id":campaign_id,"run_id":run_id,"journal_sha256":expected_journal_sha256,
        "attempt_evidence_sha256":expected_attempt_evidence_sha256,
        "config_sha256":run["config_sha256"],"permission_sha256":run["permission_sha256"],
        "simulated":bool(run["simulated"]),"source_audio_ms":run["total_ms"],
        "window_count":len(windows),"recorded_final_attempt_count":covered,
        "missing_final_attempt_count":len(windows)-covered,
        "unrecorded_attempt_count":evidence["unrecorded_attempts"],
        "distinct_recorded_runtime_reviews":len(review_digests),
        "window_inventory_sha256":_hash(_encode(inventory)),
        "observation_inventory_sha256":observations["inventory_sha256"],
        "recorded_observation_count":observations["recorded_observation_count"],
        "missing_completed_observation_count":observations["missing_completed_observation_count"]}
    digest=_hash(_encode(identity))
    if expected_inventory_sha256 is not None and digest!=expected_inventory_sha256:
        raise ValueError("Recorded provenance inventory changed")
    blockers=["trusted_execution_receipts_missing",
        "loaded_runtime_identity_unverified","native_seek_accuracy_unverified",
        "production_admission_not_implemented"]
    if identity["missing_completed_observation_count"]:
        blockers.extend(("recorded_execution_observations_missing","decoded_pcm_fingerprints_missing"))
    # Even full recorded coverage cannot authenticate a native producer or
    # independently reproduce decoded PCM.
    blockers.append("decoded_pcm_not_independently_verified")
    if identity["simulated"]:
        blockers.append("simulated_run")
    if identity["missing_final_attempt_count"]:
        blockers.append("final_attempt_evidence_missing")
    if identity["unrecorded_attempt_count"]:
        blockers.append("attempt_history_incomplete")
    if identity["distinct_recorded_runtime_reviews"]>1:
        blockers.append("mixed_recorded_runtime_reviews")
    result={**identity,"inventory_sha256":digest,
        "expected_inventory_matched":expected_inventory_sha256 is not None,
        "read_only":True,"journal_payload_checks_passed":True,
        "current_eligibility_checked":True,"blockers":blockers,
        "recorded_observation_checks_passed":True,"trusted_producer_verified":False,"pcm_recomputed":False,
        "runtime_verified":False,"inference_provenance_verified":False,
        "media_duration_verified":False,"native_seek_verified":False,
        "admission_allowed":False,"rendering_enabled":False,"publishing_enabled":False}
    return result


def report(data_dir,campaign_id,run_id,**options):
    return _read_report(data_dir,campaign_id,run_id,preview,**options)
