"""Revision-bound offline draft compatibility review; never writes drafts."""
from contextlib import closing
import hashlib
from pathlib import Path
import sqlite3
import stat
import time

from . import publication_drafts as drafts,metadata_editor,translation,mock_accounts,clip_library
from .backup import DB_NAME
from .database_health import MAX_BYTES
from .migrations import SCHEMA_VERSION
from .crop_plans import _hex
from .scheduler_config import _epoch
from .captions import encode_srt


def preview(conn,campaign_id,draft_id,*,draft_sha256,metadata_revision,metadata_sha256,
            target_language=None,translation_revision=None,translation_sha256=None,clock=time.time):
    drafts._id(campaign_id)
    drafts._id(draft_id)
    if (conn.in_transaction or not _hex(draft_sha256) or type(metadata_revision) is not int
            or not 1<=metadata_revision<=metadata_editor.MAX_REVISIONS or not _hex(metadata_sha256)):
        raise ValueError("Exact draft and metadata references required")
    if target_language is None:
        if translation_revision is not None or translation_sha256 is not None:
            raise ValueError("Incomplete translation reference")
    else:
        translation.language(target_language)
        if (type(translation_revision) is not int or not 1<=translation_revision<=translation.MAX_REVISIONS
                or not _hex(translation_sha256)):
            raise ValueError("Exact translation reference required")
    now=_epoch(int(clock()))
    with conn:
        conn.execute("BEGIN")
        row=conn.execute("SELECT * FROM publication_drafts WHERE campaign_id=? AND id=?",
                         (campaign_id,draft_id)).fetchone()
        if row is None or row[5]!=draft_sha256:
            raise ValueError("Draft missing or changed")
        account=mock_accounts.detail(conn,row[3],clock=lambda:now)
        draft=drafts._decode(row,account)
        if account["health"]!="mock_ready":
            raise ValueError("Mock account not ready")
        clip_id=row[2]
        provenance=drafts._provenance(conn,campaign_id,clip_id,lambda:now)
        if provenance!=row[6]:
            raise ValueError("Draft provenance changed")
        candidate_id=clip_library._row(conn,campaign_id,clip_id)["candidate_id"]
        platform=draft["platform"]
        base,texts=metadata_editor._context(conn,campaign_id,candidate_id,platform,lambda:now)
        head=metadata_editor._head(conn,candidate_id,platform)
        if (head is None or (head[0],head[2])!=(metadata_revision,metadata_sha256)
                or head[4] is None or not head[3]<=head[4]<=now):
            raise ValueError("Current approved metadata required")
        data=metadata_editor._decode(head,platform)
        if data["base_sha256"]!=base:
            raise ValueError("Metadata provenance changed")
        metadata=data["metadata"]
        grounded=metadata_editor._grounded(metadata,texts)
        if data["origin"]=="extractive_fixture_v1" and not grounded:
            raise ValueError("Fixture grounding changed")
        proposed=drafts._metadata(platform,{k:metadata[k] for k in ("title","description")})
        translated=None
        if target_language is not None:
            source,cues,duration,translation_base=translation._source(conn,campaign_id,clip_id,target_language,lambda:now)
            th=translation._head(conn,clip_id,target_language)
            if (th is None or (th[0],th[2])!=(translation_revision,translation_sha256)
                    or th[4] is None or not th[3]<=th[4]<=now):
                raise ValueError("Current approved translation required")
            checked=translation._checked(th,source,cues,duration,translation_base)
            payload=encode_srt(checked,duration_ms=duration)
            translated={"target_language":target_language,"revision":translation_revision,
                        "sha256":translation_sha256,"source_sha256":translation_base,
                        "subtitle_payload_sha256":hashlib.sha256(payload).hexdigest(),
                        "cue_count":len(checked),"duration_ms":duration}
        identity={"schema_version":1,"campaign_id":campaign_id,"draft_id":draft_id,
                  "draft_sha256":draft_sha256,"export_provenance_sha256":provenance,
                  "account_revision":account["revision"],"platform":platform,
                  "metadata_revision":metadata_revision,"metadata_sha256":metadata_sha256,
                  "translation":translated}
        return {**identity,"review_sha256":drafts._digest(drafts._json(identity)),
                "status":"review_only","title_matches":draft["metadata"]["title"]==proposed["title"],
                "description_matches":draft["metadata"]["description"]==proposed["description"],
                "draft_metadata_matches":draft["metadata"]==proposed,
                "proposed_metadata":proposed,"reviewed_hashtags":metadata["hashtags"],
                "hashtags_applied":False,"metadata_origin":data["origin"],
                "extractive_match":grounded,"semantic_accuracy_verified":False,
                "translated_metadata_supported":False,"translation_is_subtitles_only":True,
                "local_source_and_export_checked":True,"read_only":True,
                "draft_written":False,"platform_contacted":False,"simulated":True,
                "publication_permission_verified":False,"published":False,"publishing_enabled":False}


def report(data_dir,campaign_id,draft_id,**options):
    path=Path(data_dir).expanduser()/DB_NAME
    info=path.lstat()
    if not stat.S_ISREG(info.st_mode) or not 0<info.st_size<=MAX_BYTES:
        raise ValueError("Unsupported database file")
    with closing(sqlite3.connect(path.resolve(strict=True).as_uri()+"?mode=ro",uri=True,timeout=1)) as conn:
        conn.execute("PRAGMA trusted_schema=OFF")
        conn.execute("PRAGMA query_only=ON")
        if conn.execute("PRAGMA user_version").fetchone()[0]!=SCHEMA_VERSION:
            raise ValueError("Incompatible database schema")
        return preview(conn,campaign_id,draft_id,**options)
