"""Confirmed private advisory caption revision storage, separate from production."""
from contextlib import closing
import time

from .advisory_caption_generation import read_locked,require_locked
from .advisory_caption_revision import _patches,build,decode
from .advisory_caption_schema import MAX_REVISIONS_PER_DRAFT,MAX_REVISIONS_PER_LINEAGE
from .advisory_edit_drafts import _selection,_reconstruct_saved_locked,_read
from .advisory_edit_recipe import _hex
from .long_lineage_history import _open,_check_schema
from .long_transcription import _eligible
from .migrations import SCHEMA_VERSION


def _request(campaign_id,lineage_sha256,draft_sha256,base,revision,replacements):
    if (not _hex(campaign_id,32) or any(not _hex(v,64) for v in
            (lineage_sha256,draft_sha256,base,revision)) or type(replacements) is not list):
        raise ValueError("Exact caption revision selection required")
    try:
        return _patches(base,replacements)
    except (ValueError,TypeError,UnicodeError,RecursionError):
        raise ValueError("Invalid caption revision selection") from None


def _locked(conn,campaign_id,lineage_sha256,draft_sha256,base,revision,patches,clock):
    run,parent,item,compatibility,cues=_reconstruct_saved_locked(
        conn,campaign_id,lineage_sha256,draft_sha256,clock=clock)
    raw,digest=build(item["recipe"],draft_sha256,compatibility,cues,
        expected_base_sha256=base,expected_revision_sha256=revision,replacements=patches)
    return run,parent,item,raw,digest,decode(raw,digest)


def _metadata(record,digest):
    return {"schema_version":1,"record_sha256":digest,
        **{k:record[k] for k in ("campaign_id","lineage_sha256","draft_sha256","compatibility_sha256",
            "base_sha256","revision_sha256","cue_count","duration_ms","srt_sha256","srt_bytes")},
        "changed_count":len(record["replacements"]),"advisory_only":True,"timing_unchanged":True,
        "transcript_modified":False,"runtime_verified":False,"media_duration_verified":False,
        "editing_authorized":False,"caption_export_authorized":False,
        "candidate_creation_authorized":False,"rendering_enabled":False,"publishing_enabled":False}


def prepare(conn,campaign_id,lineage_sha256,draft_sha256,*,expected_base_sha256,
            expected_revision_sha256,replacements,clock=time.time):
    """Text-free receipt for an exact reviewed preview, without writes."""
    _selection(conn,campaign_id,lineage_sha256,draft_sha256)
    patches=_request(campaign_id,lineage_sha256,draft_sha256,expected_base_sha256,
                     expected_revision_sha256,replacements)
    if conn.execute("PRAGMA user_version").fetchone()!=(SCHEMA_VERSION,):
        raise ValueError("Incompatible database schema")
    with conn:
        conn.execute("BEGIN")
        generation,_,_=read_locked(conn)
        run,_,_,_,digest,record=_locked(conn,campaign_id,lineage_sha256,draft_sha256,
            expected_base_sha256,expected_revision_sha256,patches,clock)
        _eligible(conn,run,clock)
    _eligible(conn,run,clock)
    return {**_metadata(record,digest),"generation":generation,"read_only":True,"persisted":False,
            "current_eligibility_checked":True}


def prepare_report(data_dir,campaign_id,lineage_sha256,draft_sha256,**options):
    return _read(data_dir,prepare,campaign_id,lineage_sha256,draft_sha256,**options)


def save(conn,campaign_id,lineage_sha256,draft_sha256,*,expected_base_sha256,
         expected_revision_sha256,replacements,expected_record_sha256,expected_generation=None,confirmed=False,clock=time.time):
    """Reconstruct and insert only the exact confirmed record under a writer lock.

    The caller must obtain explicit confirmation after disclosing local text
    storage. Identical saves retain their timestamp, including at quota.
    """
    if confirmed is not True or not _hex(expected_record_sha256,64) or not _hex(expected_generation,64):
        raise ValueError("Explicit caption revision save confirmation required")
    _selection(conn,campaign_id,lineage_sha256,draft_sha256)
    patches=_request(campaign_id,lineage_sha256,draft_sha256,expected_base_sha256,
                     expected_revision_sha256,replacements)
    if (conn.execute("PRAGMA user_version").fetchone()!=(SCHEMA_VERSION,)
            or conn.execute("PRAGMA foreign_keys").fetchone()!=(1,)):
        raise ValueError("Caption revision save requires current schema and foreign keys")
    with conn:
        conn.execute("BEGIN IMMEDIATE")
        require_locked(conn,expected_generation)
        run,parent,item,raw,digest,record=_locked(conn,campaign_id,lineage_sha256,draft_sha256,
            expected_base_sha256,expected_revision_sha256,patches,clock)
        if digest!=expected_record_sha256:
            raise ValueError("Confirmed caption revision fingerprint differs")
        lower=max(parent["recorded_at"],item["recorded_at"],run["created_at"])
        now=int(clock())
        if not lower<=now<=4102444800:
            raise ValueError("Invalid caption revision recording time")
        rows=conn.execute("SELECT record_sha256,campaign_id,lineage_sha256,draft_sha256,revision_sha256,"
            "record_json,recorded_at FROM advisory_caption_revisions WHERE record_sha256=? OR "
            "(draft_sha256=? AND revision_sha256=?) LIMIT 2",
            (digest,draft_sha256,expected_revision_sha256)).fetchall()
        identity=(digest,campaign_id,lineage_sha256,draft_sha256,expected_revision_sha256,raw)
        if rows:
            if (len(rows)!=1 or rows[0][:6]!=identity or type(rows[0][6]) is not int
                    or not lower<=rows[0][6]<=now):
                raise ValueError("Conflicting caption revision record")
            recorded_at=rows[0][6]
            created=False
        else:
            draft_count=conn.execute("SELECT COUNT(*) FROM (SELECT 1 FROM advisory_caption_revisions "
                "WHERE campaign_id=? AND lineage_sha256=? AND draft_sha256=? LIMIT ?)",
                (campaign_id,lineage_sha256,draft_sha256,MAX_REVISIONS_PER_DRAFT)).fetchone()[0]
            lineage_count=conn.execute("SELECT COUNT(*) FROM (SELECT 1 FROM advisory_caption_revisions "
                "WHERE campaign_id=? AND lineage_sha256=? LIMIT ?)",
                (campaign_id,lineage_sha256,MAX_REVISIONS_PER_LINEAGE)).fetchone()[0]
            if draft_count>=MAX_REVISIONS_PER_DRAFT or lineage_count>=MAX_REVISIONS_PER_LINEAGE:
                raise ValueError("Caption revision storage limit reached")
            recorded_at=now
            _eligible(conn,run,clock)
            conn.execute("INSERT INTO advisory_caption_revisions (record_sha256,campaign_id,lineage_sha256,"
                "draft_sha256,revision_sha256,record_json,recorded_at) VALUES (?,?,?,?,?,?,?)",
                (*identity,recorded_at))
            created=True
        # A detected change rolls back the insert; SQLite cannot lock media bytes.
        _eligible(conn,run,clock)
        require_locked(conn,expected_generation)
    return {**_metadata(record,digest),"generation":expected_generation,"recorded_at":recorded_at,"created":created,
            "persisted":True,"current_eligibility_checked":True}


def save_report(data_dir,campaign_id,lineage_sha256,draft_sha256,*,expected_base_sha256,
                expected_revision_sha256,replacements,expected_record_sha256,expected_generation=None,confirmed=False,clock=time.time):
    """Existing exact-schema database only; no creation or implicit migration."""
    if confirmed is not True or not _hex(expected_record_sha256,64) or not _hex(expected_generation,64):
        raise ValueError("Explicit caption revision save confirmation required")
    patches=_request(campaign_id,lineage_sha256,draft_sha256,expected_base_sha256,
                     expected_revision_sha256,replacements)
    with closing(_open(data_dir,"rw")) as conn:
        _check_schema(conn)
        conn.execute("PRAGMA foreign_keys=ON")
        return save(conn,campaign_id,lineage_sha256,draft_sha256,
            expected_base_sha256=expected_base_sha256,expected_revision_sha256=expected_revision_sha256,
            replacements=patches,expected_record_sha256=expected_record_sha256,
            expected_generation=expected_generation,confirmed=True,clock=clock)
