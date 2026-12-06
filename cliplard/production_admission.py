"""Pure preparation of a proposed local render intent; never an admission grant.

A matching advisory report is not trusted runtime evidence or current permission.
There is deliberately no allowed/launch path until a separate trusted verifier
and transactional production worker exist.
"""
from .advisory_edit_recipe import _hex
from .clip_time_map import ClipTimeMap
from .long_transcription import _encode,_hash
from .render_profiles import VERTICAL_CROP_CAPTIONS,VERTICAL_PAD_CAPTIONS

# Initial scope is fixed CPU layouts with static burned captions, not arbitrary
# filters, dynamic crop, hardware fallback, external media or publication.
INTENT_PROFILES=(VERTICAL_CROP_CAPTIONS,VERTICAL_PAD_CAPTIONS)
_DIGESTS=("lineage_sha256","draft_sha256","generation","journal_sha256","attempt_evidence_sha256",
    "compatibility_sha256","base_sha256","revision_sha256","coordinate_manifest_sha256")
_IDENTITY=("schema_version","kind","campaign_id","run_id",*_DIGESTS,
    "parent_recorded_at","draft_recorded_at","record_sha256","recorded_at","caption_selection",
    "source_audio_ms","source_start_ms","source_end_ms","duration_ms","cue_count","changed_count",
    "srt_sha256","srt_bytes","simulated","all_completed_windows_have_evidence",
    "caption_time_basis","coordinate_arithmetic_checked")
_TRUE=("read_only","advisory_only","exact_replay_matched","current_eligibility_checked")
_FALSE=("runtime_verified","media_duration_verified","production_lineage_verified","legacy_insert_authorized",
    "candidate_creation_authorized","caption_export_authorized","rendering_enabled","publishing_enabled","conversion_ready")
_BASE_BLOCKERS=("native_runtime_provenance_unverified","native_media_duration_and_seek_unverified",
    "production_coordinate_adapter_not_implemented","production_authorization_not_implemented")
_REQUIRED=("trusted_native_inference_provenance_bound_to_run_and_source",
    "exact_permission_and_source_snapshot_revalidated_at_admission",
    "native_duration_and_seek_verified_on_same_snapshot",
    "production_coordinate_worker_and_output_validation_implemented",
    "explicit_operation_and_profile_confirmation_bound_to_fresh_intent",
    "transactional_admission_and_precommit_revalidation_implemented")


def _bounded_int(value,low,high):
    return type(value) is int and low<=value<=high


def prepare(review,*,expected_review_sha256,profile):
    """Validate a v2 review's shape and digest, then describe a denied intent.

    This checks metadata consistency only, even if the review is fabricated
    with a recomputed digest. No caller-provided evidence flags can lift denial.
    The caller must later reconstruct all inputs under a trusted worker boundary.
    """
    if (type(review) is not dict or set(review)!=set((*_IDENTITY,*_TRUE,*_FALSE,
            "review_sha256","expected_review_matched","blockers"))
            or profile not in INTENT_PROFILES or not _hex(expected_review_sha256,64)
            or review["review_sha256"]!=expected_review_sha256
            or type(review["schema_version"]) is not int or review["schema_version"]!=2
            or review["kind"]!="advisory-conversion-review-v2"
            or any(not _hex(review[k],32) for k in ("campaign_id","run_id"))
            or any(not _hex(review[k],64) for k in _DIGESTS)
            or any(review[k] is not True for k in (*_TRUE,"coordinate_arithmetic_checked"))
            or any(review[k] is not False for k in _FALSE)
            or any(type(review[k]) is not bool for k in ("simulated","all_completed_windows_have_evidence","expected_review_matched"))
            or review["caption_time_basis"]!="trim_relative_ms"):
        raise ValueError("Invalid local render intent review")
    mapping=ClipTimeMap(review["source_audio_ms"],review["source_start_ms"],review["source_end_ms"])
    if (type(review["duration_ms"]) is not int or review["duration_ms"]!=mapping.duration_ms
            or not _bounded_int(review["parent_recorded_at"],0,4102444800)
            or not _bounded_int(review["draft_recorded_at"],review["parent_recorded_at"],4102444800)
            or not _bounded_int(review["cue_count"],0,min(2000,mapping.duration_ms))
            or not _bounded_int(review["changed_count"],0,review["cue_count"])
            or not _bounded_int(review["srt_bytes"],0,1048576)
            or (review["cue_count"]==0 and (review["srt_sha256"] is not None or review["srt_bytes"]!=0))
            or (review["cue_count"]>0 and (not _hex(review["srt_sha256"],64) or review["srt_bytes"]==0))):
        raise ValueError("Invalid local render intent coordinates")
    if review["caption_selection"]=="original":
        if review["record_sha256"] is not None or review["recorded_at"] is not None or review["changed_count"]!=0:
            raise ValueError("Invalid original caption intent")
    elif review["caption_selection"]=="saved_revision":
        if (not _hex(review["record_sha256"],64) or review["changed_count"]==0
                or not _bounded_int(review["recorded_at"],review["draft_recorded_at"],4102444800)):
            raise ValueError("Invalid saved caption intent")
    else:
        raise ValueError("Invalid caption intent selection")
    blockers=list(_BASE_BLOCKERS)
    if review["simulated"]:
        blockers.append("simulated_run")
    if not review["all_completed_windows_have_evidence"]:
        blockers.append("incomplete_recorded_attempt_evidence")
    if not review["cue_count"]:
        blockers.append("no_complete_caption_cues")
    if type(review["blockers"]) is not list or review["blockers"]!=blockers:
        raise ValueError("Invalid local render intent blockers")
    if _hash(_encode({k:review[k] for k in _IDENTITY}))!=expected_review_sha256:
        raise ValueError("Local render intent review fingerprint differs")
    identity={"schema_version":1,"kind":"proposed-local-render-intent-v1",
        "operation":"local_captioned_render","profile":profile,"allow_cpu_fallback":False,
        **{k:review[k] for k in ("campaign_id","run_id","lineage_sha256","draft_sha256","generation",
            "coordinate_manifest_sha256","record_sha256","caption_selection","base_sha256","revision_sha256",
            "source_start_ms","source_end_ms","duration_ms","srt_sha256","srt_bytes")},
        "review_sha256":expected_review_sha256}
    return {**identity,"intent_sha256":_hash(_encode(identity)),
        "review_digest_matched":True,"requirements":list(_REQUIRED),"blockers":blockers,
        "read_only":True,"admission_allowed":False,"fresh_eligibility_verified":False,
        "trusted_runtime_verified":False,"native_seek_verified":False,"explicit_authorization_verified":False,
        "worker_started":False,"rendering_enabled":False,"publishing_enabled":False}
