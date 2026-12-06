"""Fixed read-only desktop clip reviews, not rendering or publication requests."""
import re
import time

from . import timeline_preflight,composition_preflight,export_review,clip_revision_references
from .desktop_validation import parse_request
from .render_profiles import get_profile

MAX_INPUT=2048
TIMELINE_FIELDS={"revision","revision_sha256","profile"}
COMPOSITION_FIELDS=TIMELINE_FIELDS|{"caption_revision","caption_sha256","template_id","template_revision","template_sha256"}


def _id(v,n):
    return isinstance(v,str) and re.fullmatch(r"[0-9a-f]{"+str(n)+"}",v) is not None


def _revision(v):
    return type(v) is int and 1<=v<=10000


def report(data_dir,raw,*,clock=time.time):
    data=parse_request(raw,MAX_INPUT)
    if not isinstance(data,dict) or set(data)!={"mode","campaign_id","target_id","options"}:
        raise ValueError("Invalid clip review request")
    mode,cid,target,options=(data[k] for k in ("mode","campaign_id","target_id","options"))
    if not _id(cid,32) or not _id(target,32) or not isinstance(options,dict):
        raise ValueError("Invalid clip review scope")
    if mode=="references":
        if options:
            raise ValueError("Revision reference lookup accepts no options")
        return clip_revision_references.report(data_dir,cid,target,clock=clock)
    if mode in ("timeline","composition"):
        if (set(options)!=(TIMELINE_FIELDS if mode=="timeline" else COMPOSITION_FIELDS)
                or not _revision(options["revision"]) or not _id(options["revision_sha256"],64)):
            raise ValueError("Exact timeline reference required")
        layout=get_profile(options["profile"])
        if mode=="timeline":
            result=timeline_preflight.report(data_dir,cid,target,clock=clock,**options)
            fields=("review_sha256","duration_ms","start_ms","end_ms","original_start_ms","original_end_ms","encoder","caption_style","output_dimensions")
            summary={k:result[k] for k in fields}
            summary["crop_keyframe_count"]=len(result["crop"]["keyframes"]) if result["crop"] else 0
        else:
            if (layout.caption_style is None or not _revision(options["caption_revision"])
                    or not _id(options["caption_sha256"],64)):
                raise ValueError("Exact caption reference required")
            tid,rev,digest=(options[k] for k in ("template_id","template_revision","template_sha256"))
            if not (tid is None and rev is None and digest is None) and not (
                    _id(tid,32) and _revision(rev) and _id(digest,64)):
                raise ValueError("Exact optional branding reference required")
            result=composition_preflight.report(data_dir,cid,target,clock=clock,**options)
            fields=("review_sha256","timeline_review_sha256","caption_payload_sha256","duration_ms","trim_offset_ms","caption_style","included_cue_count","excluded_cue_count")
            summary={k:result[k] for k in fields}
            summary["branding_checked"]=result["branding"] is not None
        notes=result["blockers"]
        source_checked=result["source_bytes_checked"]
    elif mode=="export":
        if set(options)!={"verify_bytes"} or type(options["verify_bytes"]) is not bool:
            raise ValueError("Explicit export byte check selection required")
        result=export_review.report(data_dir,cid,target,clock=clock,**options)
        fields=("observed_at","state","candidate_id","candidate_review_matches","permission_record_status",
                "source_record_digest_matches","campaign_paused","recorded_profile","recorded_duration_seconds",
                "expected_candidate_duration_seconds","recorded_dimensions","recorded_size_bytes","crop_record_status",
                "caption_record_status","duplicate_records_at_least","duplicate_count_exact","integrity","decoded_qc")
        summary={k:result[k] for k in fields}
        notes=result["warnings"]
        source_checked=False
    else:
        raise ValueError("Unsupported clip review mode")
    return {"schema_version":1,"selection":data,"summary":summary,"notes":notes,
            "source_bytes_checked":source_checked,"read_only":True,"native_render_verified":False,
            "rendering_enabled":False,"launch_authorized":False,"worker_started":False,"publishing_enabled":False}
