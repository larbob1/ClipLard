"""Confirmed advisory edit metadata persistence, never production editing."""
from contextlib import closing
import time

from .advisory_edit_recipe import build,decode,encode,match_report,replay_options
from .long_caption_compatibility import _compatibility_snapshot
from .long_clip_lineage import _STORAGE_FIELDS
from .long_lineage_history import _item,_open,_check_schema
from .long_transcription import _merged_run_locked,_eligible

MAX_DRAFTS_PER_LINEAGE=100


def _parent(conn,campaign_id,lineage_sha256):
    row=conn.execute("SELECT "+",".join(_STORAGE_FIELDS)+",recorded_at FROM advisory_clip_lineage "
        "WHERE campaign_id=? AND lineage_sha256=?",(campaign_id,lineage_sha256)).fetchone()
    if row is None:
        raise ValueError("Save the exact parent advisory lineage first")
    return _item(row,campaign_id)


def _match_parent(recipe,parent):
    pairs=(("campaign_id","campaign_id"),("run_id","run_id"),("review_sha256","review_sha256"),
        ("proposal_sha256","proposal_sha256"),("lineage_sha256","lineage_sha256"),
        ("source_audio_ms","source_audio_ms"),("proposal_source_start_ms","source_start_ms"),
        ("proposal_source_end_ms","source_end_ms"))
    if any(recipe[a]!=parent[b] for a,b in pairs):
        raise ValueError("Advisory draft parent differs")


def save(conn,campaign_id,recipe,*,expected_draft_sha256,confirmed=False,clock=time.time):
    """Rebuild the exact recipe under a writer transaction; no implicit parent save.

    The supplied recipe is selection metadata, not trusted compatibility evidence.
    External files are not locked by SQLite. Revalidate immediately before insertion.
    """
    if confirmed is not True or conn.in_transaction:
        raise ValueError("Explicit draft save requires idle connection")
    raw,digest=encode(recipe)
    if digest!=expected_draft_sha256:
        raise ValueError("Advisory draft fingerprint differs")
    # Canonical copy prevents caller changes to the input dict during replay.
    recipe=decode(raw,digest)
    if recipe["campaign_id"]!=campaign_id:
        raise ValueError("Advisory draft campaign differs")
    if conn.execute("PRAGMA foreign_keys").fetchone()!=(1,):
        raise ValueError("Advisory draft save requires foreign key enforcement")
    lineage_sha256=recipe["lineage_sha256"]
    run_id=recipe["run_id"]
    with conn:
        conn.execute("BEGIN IMMEDIATE")
        parent=_parent(conn,campaign_id,lineage_sha256)
        _match_parent(recipe,parent)
        run,snapshot=_merged_run_locked(conn,campaign_id,run_id,clock=clock,include_lineage=True)
        compatibility,lineage=_compatibility_snapshot(snapshot,campaign_id,run_id,**replay_options(recipe))
        if any(lineage.get(k)!=v for k,v in parent.items() if k!="recorded_at"):
            raise ValueError("Stored parent does not match current projection")
        if not match_report(recipe,compatibility):
            raise ValueError("Advisory draft compatibility differs")
        rebuilt=build(compatibility,**{k:recipe[k] for k in ("min_ms","target_ms","max_ms","limit")})
        if rebuilt!=(raw,digest):
            raise ValueError("Reconstructed advisory draft differs")
        row=conn.execute("SELECT campaign_id,lineage_sha256,recipe_json,recorded_at FROM advisory_edit_drafts "
            "WHERE draft_sha256=?",(digest,)).fetchone()
        if row is not None:
            if (row[:3]!=(campaign_id,lineage_sha256,raw) or type(row[3]) is not int
                    or not parent["recorded_at"]<=row[3]<=4102444800):
                raise ValueError("Conflicting advisory draft record")
            _eligible(conn,run,clock)
            recorded_at=row[3]
            created=False
        else:
            count=conn.execute("SELECT COUNT(*) FROM (SELECT 1 FROM advisory_edit_drafts "
                "WHERE campaign_id=? AND lineage_sha256=? LIMIT ?)",
                (campaign_id,lineage_sha256,MAX_DRAFTS_PER_LINEAGE)).fetchone()[0]
            if count>=MAX_DRAFTS_PER_LINEAGE:
                raise ValueError("Advisory draft limit reached")
            _eligible(conn,run,clock)
            recorded_at=int(clock())
            if not max(parent["recorded_at"],run["created_at"])<=recorded_at<=4102444800:
                raise ValueError("Invalid advisory draft recording time")
            conn.execute("INSERT INTO advisory_edit_drafts(draft_sha256,campaign_id,lineage_sha256,recipe_json,recorded_at) "
                "VALUES (?,?,?,?,?)",(digest,campaign_id,lineage_sha256,raw,recorded_at))
            created=True
    return {"schema_version":1,"campaign_id":campaign_id,"run_id":run_id,"lineage_sha256":lineage_sha256,
        "compatibility_sha256":recipe["compatibility_sha256"],"draft_sha256":digest,"recorded_at":recorded_at,
        "created":created,"advisory_only":True,"runtime_verified":False,"media_duration_verified":False,
        "editing_authorized":False,"caption_export_authorized":False,"candidate_creation_authorized":False,
        "rendering_enabled":False,"publishing_enabled":False}


def save_report(data_dir,campaign_id,recipe,*,expected_draft_sha256,confirmed=False,clock=time.time):
    """Existing exact-schema database only, never migrate or create implicitly."""
    if confirmed is not True:
        raise ValueError("Explicit advisory draft save confirmation required")
    _,digest=encode(recipe)
    if digest!=expected_draft_sha256 or recipe["campaign_id"]!=campaign_id:
        raise ValueError("Invalid advisory draft selection")
    with closing(_open(data_dir,"rw")) as conn:
        _check_schema(conn)
        conn.execute("PRAGMA foreign_keys=ON")
        return save(conn,campaign_id,recipe,expected_draft_sha256=expected_draft_sha256,confirmed=True,clock=clock)
