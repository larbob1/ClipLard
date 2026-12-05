"""Read-only composition review; no media rendering or asset export."""
from contextlib import closing
import hashlib
from pathlib import Path
import re
import sqlite3
import stat
import time

from .backup import DB_NAME
from .database_health import MAX_BYTES
from .migrations import SCHEMA_VERSION
from .timeline_preflight import _preview_locked
from .caption_editor import approved_cues
from .caption_styles import encode_ass
from .captions import Cue
from .branding import load,compile_preview
from .crop_plans import _hex,_payload,_digest


def preview(conn,campaign_id,candidate_id,*,revision,revision_sha256,profile,
            caption_revision,caption_sha256,template_id=None,template_revision=None,
            template_sha256=None,clock=time.time):
    if conn.in_transaction or type(caption_revision) is not int or not 1<=caption_revision<=10000 or not _hex(caption_sha256):
        raise ValueError("Exact approved caption reference required")
    if template_id is None:
        if template_revision is not None or template_sha256 is not None:
            raise ValueError("Incomplete branding reference")
    elif (not isinstance(template_id,str) or not re.fullmatch(r"[0-9a-f]{32}",template_id)
          or type(template_revision) is not int or not 1<=template_revision<=10000 or not _hex(template_sha256)):
        raise ValueError("Invalid branding reference")
    with conn:
        conn.execute("BEGIN")
        timeline=_preview_locked(conn,campaign_id,candidate_id,revision=revision,
                                 revision_sha256=revision_sha256,profile=profile,clock=clock)
        style=timeline["caption_style"]
        if style is None:
            raise ValueError("Caption-compatible profile required")
        cues,original_duration=approved_cues(conn,campaign_id,candidate_id,caption_revision,caption_sha256,clock=clock)
        offset=timeline["start_ms"]-timeline["original_start_ms"]
        duration=timeline["duration_ms"]
        end=offset+duration
        if not 0<=offset<end<=original_duration:
            raise ValueError("Invalid composition coverage")
        kept=[]
        excluded=0
        for cue in cues:
            if cue.end_ms<=offset or cue.start_ms>=end:
                excluded+=1
                continue
            if cue.start_ms<offset or cue.end_ms>end:
                raise ValueError("Trim intersects an approved caption; revise captions or trim")
            adjusted=Cue(cue.start_ms-offset,cue.end_ms-offset,cue.text)
            # ASS uses inward centisecond rounding. Reject lost cues rather than
            # silently dropping approved text or inventing new timing.
            if adjusted.end_ms//10<=(adjusted.start_ms+9)//10:
                raise ValueError("Caption too short for preview timing")
            kept.append(adjusted)
        if not kept:
            raise ValueError("No complete approved captions within trim")
        adjusted=tuple(kept)
        branding=None
        if template_id is None:
            ass=encode_ass(adjusted,duration_ms=duration,style=style)
        else:
            config=load(conn,campaign_id,template_id,template_revision,template_sha256)
            if config["caption_style"]!=style:
                raise ValueError("Branding caption style and profile mismatch")
            compiled=compile_preview(conn,campaign_id,template_id,template_revision,template_sha256,
                                     adjusted,duration_ms=duration)
            ass=compiled["ass"]
            logo=compiled["logo_png"]
            branding={"template_id":template_id,"revision":template_revision,"sha256":template_sha256,
                      "logo_sha256":hashlib.sha256(logo).hexdigest() if logo is not None else None,
                      "logo_geometry":compiled["logo_geometry"]}
            if config["logo"] is not None and branding["logo_sha256"]!=config["logo"]["sha256"]:
                raise ValueError("Logo changed")
        identity={"schema_version":1,"timeline_review_sha256":timeline["review_sha256"],
                  "caption_revision":caption_revision,"caption_sha256":caption_sha256,
                  "caption_payload_sha256":hashlib.sha256(ass).hexdigest(),"branding":branding}
        blockers=[x for x in timeline["blockers"] if x!="trim_relative_caption_compatibility_unverified"]
        blockers.append("native_caption_layout_and_fonts_unverified")
        if branding is not None:
            blockers.append("branding_render_integration_pending")
        return {**identity,"review_sha256":_digest(_payload(identity)),"status":"review_only",
                "duration_ms":duration,"trim_offset_ms":offset,"caption_style":style,
                "included_cue_count":len(kept),"excluded_cue_count":excluded,
                "caption_timing":[{"start_ms":c.start_ms,"end_ms":c.end_ms} for c in kept],
                "blockers":blockers,"read_only":True,"source_bytes_checked":True,
                "caption_payload_compiled":True,"native_render_verified":False,
                "rendering_enabled":False,"worker_started":False,"launch_authorized":False,
                "publishing_enabled":False}


def report(data_dir,campaign_id,candidate_id,**options):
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
