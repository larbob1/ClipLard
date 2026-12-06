"""Read-only exact proposal preflight; never promotes a long journal."""
import re
import time

from .highlights import preview_long_highlights
from .long_attempt_evidence import _read_report


def preview(conn,campaign_id,run_id,*,expected_review_sha256,proposal_sha256,
            min_ms=15000,target_ms=30000,max_ms=60000,keywords=(),limit=5,clock=time.time):
    for value,size in ((campaign_id,32),(run_id,32),(expected_review_sha256,64),(proposal_sha256,64)):
        if not isinstance(value,str) or re.fullmatch(r"[0-9a-f]{%d}"%size,value) is None:
            raise ValueError("Invalid long proposal selection")
    result=preview_long_highlights(conn,campaign_id,run_id,clock=clock,
        min_ms=min_ms,target_ms=target_ms,max_ms=max_ms,keywords=keywords,limit=limit,
        expected_review_sha256=expected_review_sha256)
    selected=next((p for p in result["candidates"] if p["proposal_sha256"]==proposal_sha256),None)
    if selected is None:
        raise ValueError("Proposal not present in exact review")
    timing=(0<=selected["start_ms"]<selected["end_ms"]<=result["audio_ms"]
            and 1000<=selected["end_ms"]-selected["start_ms"]<=120000)
    blockers=[]
    if result["simulated"]:
        blockers.append("simulated_run")
    if not result["all_completed_windows_have_evidence"]:
        blockers.append("attempt_evidence_incomplete")
    if not timing:
        blockers.append("proposal_range_incompatible")
    if result["audio_ms"]>600000:
        blockers.append("legacy_transcript_duration_exceeded")
    # Even complete recorded evidence does not establish native inference
    # provenance, decoded coverage, source duration or a production adapter.
    blockers.extend(("runtime_not_verified","media_duration_not_verified",
                     "production_lineage_adapter_missing"))
    return {"schema_version":1,"campaign_id":campaign_id,"run_id":run_id,
            "journal_sha256":result["journal_sha256"],"review_sha256":result["review_sha256"],
            "attempt_evidence_sha256":result["attempt_evidence_sha256"],
            "proposal":selected,"audio_ms":result["audio_ms"],"simulated":result["simulated"],
            "all_completed_windows_have_evidence":result["all_completed_windows_have_evidence"],
            "exact_review_matched":True,"local_source_eligibility_checked":True,
            "journal_payload_checks_passed":True,"proposal_range_compatible":timing,
            "runtime_verified":False,"media_duration_verified":False,
            "production_lineage_verified":False,"read_only":True,
            "candidate_creation_authorized":False,"publishing_enabled":False,
            "blockers":blockers}


def report(data_dir,campaign_id,run_id,**options):
    return _read_report(data_dir,campaign_id,run_id,preview,**options)
