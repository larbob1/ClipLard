"""Read-only review of an exact saved timeline revision, not a render request.

Validates current local source bytes using the existing timeline eligibility
contract. No decoder, encoder, export, task creation or publication.
"""
from contextlib import closing
from pathlib import Path
import re
import sqlite3
import stat
import time

from .backup import DB_NAME
from .database_health import MAX_BYTES
from .migrations import SCHEMA_VERSION
from .timeline_editor import _base,_head,_decode,validate_decision,MAX_REVISIONS
from .crop_plans import _hex,_payload,_digest,read_plan
from .render_profiles import get_profile


def preview(conn,campaign_id,candidate_id,*,revision,revision_sha256,profile,clock=time.time):
    if conn.in_transaction:
        raise ValueError("Timeline preflight requires idle connection")
    with conn:
        conn.execute("BEGIN")
        return _preview_locked(conn,campaign_id,candidate_id,revision=revision,
                               revision_sha256=revision_sha256,profile=profile,clock=clock)


def _preview_locked(conn,campaign_id,candidate_id,*,revision,revision_sha256,profile,clock):
    if (not conn.in_transaction or type(revision) is not int or not 1<=revision<=MAX_REVISIONS
            or not _hex(revision_sha256) or
            any(not isinstance(v,str) or not re.fullmatch(r"[0-9a-f]{32}",v)
                for v in (campaign_id,candidate_id))):
        raise ValueError("Invalid timeline preflight request")
    layout=get_profile(profile)
    row,base=_base(conn,campaign_id,candidate_id,clock)
    stored=_head(conn,candidate_id)
    if stored is None or stored[0]!=revision or stored[2]!=revision_sha256:
        raise ValueError("Timeline revision changed; refresh")
    data=_decode(stored)
    if data["base_sha256"]!=base:
        raise ValueError("Timeline approval or permission changed")
    decision=validate_decision(conn,campaign_id,row,data["decision"])
    start,end=decision["start_ms"],decision["end_ms"]
    crop=None
    if decision["crop_plan_id"] is not None:
        digest,plan=read_plan(conn,campaign_id,row,decision["crop_plan_id"])
        if digest!=decision["crop_plan_sha256"]:
            raise ValueError("Crop plan changed")
        crop={"base_sha256":digest,"source_width":plan["source_width"],
              "source_height":plan["source_height"],
              "width":plan["points"][0]["width"],"height":plan["points"][0]["height"],
              "keyframes":decision["keyframes"],"time_basis":"trim_relative_ms"}
    if layout.dynamic!=(crop is not None):
        raise ValueError("Profile and edited crop geometry mismatch")
    # A review fingerprint binds exact inputs but is never a launch token.
    identity={"schema_version":1,"campaign_id":campaign_id,"candidate_id":candidate_id,
              "revision":revision,"revision_sha256":revision_sha256,"base_sha256":base,
              "profile":profile,"start_ms":start,"end_ms":end,"crop":crop}
    blockers=["timeline_revision_render_integration_pending",
              "native_media_geometry_and_encoder_unverified"]
    if layout.caption_style is not None:
        blockers.append("trim_relative_caption_compatibility_unverified")
    if crop is not None:
        blockers.append("manual_keyframe_render_semantics_unverified")
    return {**identity,"status":"review_only","review_sha256":_digest(_payload(identity)),
            "duration_ms":end-start,"original_start_ms":row["start_ms"],
            "original_end_ms":row["end_ms"],"encoder":layout.encoder,
            "output_dimensions":list(layout.dimensions) if layout.dimensions else None,
            "caption_style":layout.caption_style,"blockers":blockers,
            "candidate_and_permission_checked":True,"source_bytes_checked":True,
            "media_geometry_verified":False,"runtime_verified":False,
            "read_only":True,"rendering_enabled":False,"launch_authorized":False,
            "worker_started":False,"publishing_enabled":False}


def report(data_dir,campaign_id,candidate_id,**options):
    """Existing database only, no migration or event persistence."""
    path=Path(data_dir).expanduser()/DB_NAME
    info=path.lstat()
    if not stat.S_ISREG(info.st_mode) or not 0<info.st_size<=MAX_BYTES:
        raise ValueError("Unsupported database file")
    with closing(sqlite3.connect(path.resolve(strict=True).as_uri()+"?mode=ro",uri=True,timeout=1)) as conn:
        conn.execute("PRAGMA trusted_schema=OFF")
        conn.execute("PRAGMA query_only=ON")
        if conn.execute("PRAGMA user_version").fetchone()[0]!=SCHEMA_VERSION:
            raise ValueError("Incompatible database schema")
        return preview(conn,campaign_id,candidate_id,**options)
