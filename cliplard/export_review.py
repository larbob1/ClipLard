"""Read-only export lineage and recorded metadata review, not a QC certificate."""
from contextlib import closing
import math
from pathlib import Path
import re
import sqlite3
import stat
import time

from .backup import DB_NAME
from .campaigns import get_campaign
from .clip_library import _row,_integrity,MAX_OUTPUT_BYTES,valid_output_record
from .clip_candidates import _row as candidate_row
from .crop_plans import _hex,_digest
from .database_health import MAX_BYTES
from .migrations import SCHEMA_VERSION
from .processing_input import _permission
from .render_profiles import get_profile
from .renderer import DURATION_TOLERANCE

MAX_EPOCH=4102444800


def preview(conn,campaign_id,clip_id,*,verify_bytes=False,clock=time.time):
    if (conn.in_transaction or type(verify_bytes) is not bool or any(
            not isinstance(v,str) or not re.fullmatch(r"[0-9a-f]{32}",v)
            for v in (campaign_id,clip_id))):
        raise ValueError("Invalid export review request")
    now=int(clock())
    if not 0<=now<=MAX_EPOCH:
        raise ValueError("Invalid observation time")
    with conn:
        conn.execute("BEGIN")
        campaign=get_campaign(conn,campaign_id)
        row=_row(conn,campaign_id,clip_id)
        candidate=candidate_row(conn,campaign_id,row["candidate_id"])
        path,transcript_digest,simulated=conn.execute(
            "SELECT path,source_sha256,simulated FROM transcripts WHERE id=? AND campaign_id=?",
            (candidate["transcript_id"],campaign_id)).fetchone()
        permission=_permission(conn,campaign_id,path)
        rights=conn.execute("SELECT rights_status FROM source_videos WHERE path=?",(path,)).fetchone()
        if (rights and rights[0]=="revoked") or (permission and permission[3]):
            state="revoked"
        elif permission is None or permission[1]>now or rights is None:
            state="unverified"
        elif permission[2] is not None and permission[2]<=now:
            state="expired"
        else:
            state="recorded"
        review_matches=candidate["state"]=="approved" and all(
            row[k]==candidate[k] for k in ("reviewed_at","source_sha256","transcript_sha256"))
        source_record_matches=bool(permission and permission[0]==row["source_sha256"]==transcript_digest)
        warnings=[]
        if row["state"]!="exported":
            warnings.append("export_not_finalized")
        if campaign.paused:
            warnings.append("campaign_paused")
        if state!="recorded":
            warnings.append("permission_"+state)
        if not review_matches:
            warnings.append("candidate_review_changed")
        if not source_record_matches:
            warnings.append("recorded_source_digest_mismatch")
        if simulated:
            warnings.append("simulated_transcript")
        layout=None
        try:
            layout=get_profile(row["profile"])
        except ValueError:
            warnings.append("unknown_recorded_profile")
        duration=row["duration_seconds"]
        size=row["size_bytes"]
        expected=(candidate["end_ms"]-candidate["start_ms"])/1000
        valid_size=type(size) is int and 0<size<MAX_OUTPUT_BYTES
        valid_duration=type(duration) in (float,int) and math.isfinite(duration) and 0<duration<=120+DURATION_TOLERANCE
        valid_geometry=all(type(row[k]) is int and 1<=row[k]<=16384 for k in ("width","height"))
        if not valid_size:
            warnings.append("recorded_size_outside_limit")
        if not valid_duration or abs(duration-expected)>DURATION_TOLERANCE:
            warnings.append("recorded_duration_mismatch")
        if not valid_geometry or (layout and layout.dimensions and tuple(layout.dimensions)!=(row["width"],row["height"])):
            warnings.append("recorded_geometry_mismatch")
        if not _hex(row["output_sha256"]):
            warnings.append("invalid_recorded_output_digest")
        crop=row["crop_plan_sha256"]
        caption=row["caption_sha256"]
        if layout is not None:
            if layout.dynamic!=(crop is not None) or (crop is not None and not _hex(crop)):
                warnings.append("recorded_crop_reference_invalid")
            if (layout.caption_style is not None)!=(caption is not None) or (caption is not None and not _hex(caption)):
                warnings.append("recorded_caption_reference_invalid")
        crop_status="not_linked"
        if crop is not None:
            match=conn.execute("SELECT payload_json FROM crop_plans WHERE candidate_id=? AND sha256=?",
                               (candidate["id"],crop)).fetchone()
            crop_status="recorded_payload_matches" if match and isinstance(match[0],str) and len(match[0])<=65536 and _digest(match[0])==crop else "missing_or_changed"
            if crop_status=="missing_or_changed":
                warnings.append("crop_payload_missing_or_changed")
        linked=conn.execute("""SELECT candidate_id,revision,revision_sha256
            FROM export_caption_revisions WHERE clip_id=?""",(clip_id,)).fetchone()
        caption_status="generated_or_unlinked" if caption is not None else "not_linked"
        if linked is not None:
            revision=conn.execute("""SELECT payload_json,payload_sha256,approved_at
                FROM caption_revisions WHERE candidate_id=? AND revision=?""",linked[:2]).fetchone()
            if (caption is not None and linked[0]==candidate["id"] and revision and
                    _hex(linked[2]) and revision[1]==linked[2] and isinstance(revision[0],str)
                    and len(revision[0])<=256*1024 and _digest(revision[0])==linked[2]
                    and revision[2] is not None and revision[2]<=row["created_at"]):
                caption_status="recorded_approved_payload_matches"
            else:
                caption_status="missing_or_changed"
                warnings.append("caption_revision_missing_or_changed")
        counts=dict.fromkeys(("prepared","exported","failed"),0)
        counts.update(dict(conn.execute("SELECT state,COUNT(*) FROM rendered_clips WHERE candidate_id=? GROUP BY state",
                                        (candidate["id"],))))
        duplicates=conn.execute("""SELECT COUNT(*) FROM (
            SELECT r.id FROM rendered_clips r JOIN clip_candidates c ON c.id=r.candidate_id
            JOIN transcripts t ON t.id=c.transcript_id WHERE t.campaign_id=? AND r.id!=?
            AND r.state='exported' AND r.output_sha256=? AND r.size_bytes=? LIMIT 51)""",
            (campaign_id,clip_id,row["output_sha256"],size)).fetchone()[0]
        if duplicates:
            warnings.append("recorded_duplicate")
        integrity="not_checked"
        if verify_bytes and row["state"]=="exported":
            if valid_output_record(size,row["output_sha256"]):
                integrity=_integrity(row)
                if integrity!="verified":
                    warnings.append("output_"+integrity)
            else:
                warnings.append("output_verification_not_attempted")
        return {"schema_version":1,"campaign_id":campaign_id,"clip_id":clip_id,
                "candidate_id":candidate["id"],"observed_at":now,"state":row["state"],
                "candidate_review_matches":review_matches,"permission_record_status":state,
                "source_record_digest_matches":source_record_matches,"campaign_paused":campaign.paused,
                "recorded_profile":row["profile"] if layout is not None else None,
                "recorded_duration_seconds":duration if valid_duration else None,
                "expected_candidate_duration_seconds":expected,
                "recorded_dimensions":[row["width"],row["height"]] if valid_geometry else None,
                "recorded_size_bytes":size if valid_size else None,
                "crop_record_status":crop_status,"caption_record_status":caption_status,
                "candidate_export_counts":counts,"duplicate_records_at_least":min(duplicates,50),
                "duplicate_count_exact":duplicates<=50,"other_files_verified":False,
                "integrity":integrity,"warnings":warnings,"status":"review_only",
                "decoded_qc":"not_recorded","source_bytes_checked":False,
                "caption_render_digest_recompiled":False,"crop_geometry_revalidated":False,
                "timeline_and_branding_export_links_supported":False,
                "local_processing_eligibility_verified":False,"native_decode_performed":False,
                "read_only":True,"recovery_performed":False,"publishing_enabled":False}


def report(data_dir,campaign_id,clip_id,**options):
    path=Path(data_dir).expanduser()/DB_NAME
    info=path.lstat()
    if not stat.S_ISREG(info.st_mode) or not 0<info.st_size<=MAX_BYTES:
        raise ValueError("Unsupported database file")
    with closing(sqlite3.connect(path.resolve(strict=True).as_uri()+"?mode=ro",uri=True,timeout=1)) as conn:
        conn.execute("PRAGMA trusted_schema=OFF")
        conn.execute("PRAGMA query_only=ON")
        if conn.execute("PRAGMA user_version").fetchone()[0]!=SCHEMA_VERSION:
            raise ValueError("Incompatible database schema")
        return preview(conn,campaign_id,clip_id,**options)
