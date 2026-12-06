"""Confirmed advisory edit metadata persistence, never production editing."""
from contextlib import closing
import re
import time

from .campaigns import get_campaign

from .advisory_edit_recipe import build,decode,encode,match_report,replay_options
from .long_caption_compatibility import _compatibility_snapshot,_compatibility_cues_snapshot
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


PAGE_SIZE=25
_COLUMNS="draft_sha256,campaign_id,lineage_sha256,recipe_json,recorded_at"


def _selection(conn,campaign_id,lineage_sha256,draft_sha256=None):
    identities=[(campaign_id,32),(lineage_sha256,64)]
    if draft_sha256 is not None:
        identities.append((draft_sha256,64))
    if conn.in_transaction or any(not isinstance(v,str) or re.fullmatch(r"[0-9a-f]{%d}"%n,v) is None
                                  for v,n in identities):
        raise ValueError("Invalid advisory draft selection")


def _draft_item(row,parent):
    digest,campaign_id,lineage_sha256,raw,recorded_at=row
    recipe=decode(raw,digest)
    if (campaign_id!=parent["campaign_id"] or lineage_sha256!=parent["lineage_sha256"]
            or type(recorded_at) is not int or not parent["recorded_at"]<=recorded_at<=4102444800):
        raise ValueError("Invalid stored advisory draft metadata")
    _match_parent(recipe,parent)
    return {"draft_sha256":digest,"recorded_at":recorded_at,"recipe":recipe}


def _lookup_locked(conn,parent,draft_sha256):
    row=conn.execute("SELECT "+_COLUMNS+" FROM advisory_edit_drafts WHERE campaign_id=? "
        "AND lineage_sha256=? AND draft_sha256=?",
        (parent["campaign_id"],parent["lineage_sha256"],draft_sha256)).fetchone()
    return None if row is None else _draft_item(row,parent)


def _history_flags():
    return {"read_only":True,"historical_only":True,"current_permission_verified":False,
        "journal_revalidated":False,"runtime_verified":False,"media_duration_verified":False,
        "editing_authorized":False,"caption_export_authorized":False,
        "candidate_creation_authorized":False,"rendering_enabled":False,"publishing_enabled":False}


def history(conn,campaign_id,lineage_sha256,*,page=0):
    """Read a bounded page from a single historical database snapshot."""
    _selection(conn,campaign_id,lineage_sha256)
    if type(page) is not int or not 0<=page<=3:
        raise ValueError("Invalid advisory draft page")
    with conn:
        conn.execute("BEGIN")
        campaign=get_campaign(conn,campaign_id)
        parent=_parent(conn,campaign_id,lineage_sha256)
        total=conn.execute("SELECT COUNT(*) FROM (SELECT 1 FROM advisory_edit_drafts WHERE "
            "campaign_id=? AND lineage_sha256=? LIMIT ?)",
            (campaign_id,lineage_sha256,MAX_DRAFTS_PER_LINEAGE+1)).fetchone()[0]
        if total>MAX_DRAFTS_PER_LINEAGE:
            raise ValueError("Stored advisory draft quota exceeded")
        page=min(page,max(0,(total-1)//PAGE_SIZE))
        rows=conn.execute("SELECT "+_COLUMNS+" FROM advisory_edit_drafts WHERE campaign_id=? "
            "AND lineage_sha256=? ORDER BY recorded_at DESC,draft_sha256 DESC LIMIT ? OFFSET ?",
            (campaign_id,lineage_sha256,PAGE_SIZE,page*PAGE_SIZE)).fetchall()
        items=[_draft_item(row,parent) for row in rows]
    return {"schema_version":1,"campaign_id":campaign_id,"lineage_sha256":lineage_sha256,
        "campaign_paused":campaign.paused,"page":page,"page_size":PAGE_SIZE,"total":total,
        "parent":parent,"items":items,"parent_manifest_checked":True,"recipe_digests_checked":True,
        **_history_flags()}


def lookup(conn,campaign_id,lineage_sha256,draft_sha256):
    """Exact historical lookup scoped to an existing parent, not a replay."""
    _selection(conn,campaign_id,lineage_sha256,draft_sha256)
    if draft_sha256 is None:
        raise ValueError("Exact draft fingerprint required")
    with conn:
        conn.execute("BEGIN")
        get_campaign(conn,campaign_id)
        parent=_parent(conn,campaign_id,lineage_sha256)
        item=_lookup_locked(conn,parent,draft_sha256)
    return {"schema_version":1,"campaign_id":campaign_id,"lineage_sha256":lineage_sha256,
        "draft_sha256":draft_sha256,"found":item is not None,"item":item,"parent":parent,
        "parent_manifest_checked":True,"recipe_digest_checked":item is not None,**_history_flags()}


def _reconstruct_saved_locked(conn,campaign_id,lineage_sha256,draft_sha256,*,clock):
    """Shared saved draft evidence reconstruction inside a caller-owned transaction."""
    if not conn.in_transaction:
        raise ValueError("Saved draft reconstruction requires a transaction")
    parent=_parent(conn,campaign_id,lineage_sha256)
    item=_lookup_locked(conn,parent,draft_sha256)
    if item is None:
        raise ValueError("Advisory draft not found")
    recipe=item["recipe"]
    run,snapshot=_merged_run_locked(conn,campaign_id,recipe["run_id"],clock=clock,include_lineage=True)
    compatibility,lineage,cues=_compatibility_cues_snapshot(snapshot,campaign_id,recipe["run_id"],**replay_options(recipe))
    if any(lineage.get(k)!=v for k,v in parent.items() if k!="recorded_at"):
        raise ValueError("Stored parent does not match current projection")
    if not match_report(recipe,compatibility):
        raise ValueError("Advisory draft compatibility differs")
    if build(compatibility,**{k:recipe[k] for k in ("min_ms","target_ms","max_ms","limit")})!=encode(recipe):
        raise ValueError("Reconstructed advisory draft differs")
    return run,parent,item,compatibility,cues


def replay(conn,campaign_id,lineage_sha256,draft_sha256,*,clock=time.time):
    """Rebuild saved compatibility in one read transaction, without mutation."""
    _selection(conn,campaign_id,lineage_sha256,draft_sha256)
    if draft_sha256 is None:
        raise ValueError("Exact draft fingerprint required")
    with conn:
        conn.execute("BEGIN")
        run,parent,item,compatibility,_=_reconstruct_saved_locked(conn,campaign_id,lineage_sha256,draft_sha256,clock=clock)
        _eligible(conn,run,clock)
    _eligible(conn,run,clock)
    return {"schema_version":1,"campaign_id":campaign_id,"lineage_sha256":lineage_sha256,
        "draft_sha256":draft_sha256,"item":item,"parent":parent,"compatibility":compatibility,
        "read_only":True,"advisory_only":True,"parent_manifest_checked":True,
        "recipe_digest_checked":True,"exact_replay_matched":True,"journal_revalidated":True,
        "local_source_eligibility_checked":True,"runtime_verified":False,"media_duration_verified":False,
        "editing_authorized":False,"caption_export_authorized":False,
        "candidate_creation_authorized":False,"rendering_enabled":False,"publishing_enabled":False}


def _read(data_dir,method,*args,**options):
    with closing(_open(data_dir,"ro")) as conn:
        _check_schema(conn)
        conn.execute("PRAGMA query_only=ON")
        return method(conn,*args,**options)


def history_report(data_dir,campaign_id,lineage_sha256,*,page=0):
    return _read(data_dir,history,campaign_id,lineage_sha256,page=page)


def lookup_report(data_dir,campaign_id,lineage_sha256,draft_sha256):
    return _read(data_dir,lookup,campaign_id,lineage_sha256,draft_sha256)


def replay_report(data_dir,campaign_id,lineage_sha256,draft_sha256,*,clock=time.time):
    return _read(data_dir,replay,campaign_id,lineage_sha256,draft_sha256,clock=clock)


def prepare(conn,campaign_id,run_id,*,expected_review_sha256,proposal_sha256,expected_lineage_sha256,
            expected_compatibility_sha256,trim_start_ms,trim_end_ms,mode="segments",
            min_ms=15000,target_ms=30000,max_ms=60000,limit=5,clock=time.time):
    """Prepare an exact keyword-free recipe without saving any records."""
    from .long_clip_lineage import _validate_selection
    _selection(conn,campaign_id,expected_lineage_sha256)
    _validate_selection(campaign_id,run_id,expected_review_sha256,proposal_sha256,expected_lineage_sha256)
    if (not isinstance(expected_compatibility_sha256,str)
            or re.fullmatch(r"[0-9a-f]{64}",expected_compatibility_sha256) is None
            or type(trim_start_ms) is not int or type(trim_end_ms) is not int
            or not 0<=trim_start_ms<=trim_end_ms-1000<=119000
            or mode not in ("segments","words","emphasis")
            or any(type(n) is not int for n in (min_ms,target_ms,max_ms,limit))
            or not 1000<=min_ms<=target_ms<=max_ms<=120000 or not 1<=limit<=50):
        raise ValueError("Invalid advisory draft preparation")
    with conn:
        conn.execute("BEGIN")
        parent=_parent(conn,campaign_id,expected_lineage_sha256)
        run,snapshot=_merged_run_locked(conn,campaign_id,run_id,clock=clock,include_lineage=True)
        compatibility,lineage=_compatibility_snapshot(snapshot,campaign_id,run_id,
            expected_review_sha256=expected_review_sha256,proposal_sha256=proposal_sha256,
            expected_lineage_sha256=expected_lineage_sha256,expected_compatibility_sha256=expected_compatibility_sha256,
            trim_start_ms=trim_start_ms,trim_end_ms=trim_end_ms,mode=mode,
            min_ms=min_ms,target_ms=target_ms,max_ms=max_ms,limit=limit,keywords=())
        if any(lineage.get(k)!=v for k,v in parent.items() if k!="recorded_at"):
            raise ValueError("Stored parent does not match current projection")
        raw,digest=build(compatibility,min_ms=min_ms,target_ms=target_ms,max_ms=max_ms,limit=limit)
        recipe=decode(raw,digest)
        _match_parent(recipe,parent)
        _eligible(conn,run,clock)
    _eligible(conn,run,clock)
    return {"schema_version":1,"campaign_id":campaign_id,"run_id":run_id,
        "lineage_sha256":expected_lineage_sha256,"draft_sha256":digest,"recipe":recipe,
        "read_only":True,"advisory_only":True,"parent_manifest_checked":True,
        "exact_compatibility_matched":True,"journal_revalidated":True,
        "local_source_eligibility_checked":True,"runtime_verified":False,"media_duration_verified":False,
        "editing_authorized":False,"caption_export_authorized":False,"candidate_creation_authorized":False,
        "rendering_enabled":False,"publishing_enabled":False}


def prepare_report(data_dir,campaign_id,run_id,**options):
    return _read(data_dir,prepare,campaign_id,run_id,**options)
