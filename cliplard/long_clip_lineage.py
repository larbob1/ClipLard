"""Advisory clip-local projection with source-relative lineage; no production writes."""
import re
import time

from .highlights import _review_merged
from .long_transcription import merged_run,_merged_run_locked,_eligible,_encode,_hash
from .long_attempt_evidence import _read_report
from .transcription import Transcript,Segment,Word
from .clip_time_map import ClipTimeMap


def _project(merged,start,end):
    mapping=ClipTimeMap(merged.audio_ms,start,end)
    segments=[]
    for item in merged.segments:
        if item.end_ms<=start or item.start_ms>=end:
            continue
        if item.start_ms<start or item.end_ms>end:
            raise ValueError("Projection cuts a recorded segment")
        segments.append(Segment(*mapping.to_local(item.start_ms,item.end_ms),item.text,
            tuple(Word(*mapping.to_local(w.start_ms,w.end_ms),w.text) for w in item.words)))
    if not segments or segments[0].start_ms!=0 or segments[-1].end_ms!=mapping.duration_ms:
        raise ValueError("Projection boundaries do not match recorded segments")
    clip=Transcript(merged.language,mapping.duration_ms,tuple(segments))
    payload=_encode(clip.to_dict())
    if len(payload.encode("utf-8"))>4*1024**2:
        raise ValueError("Projection exceeds legacy payload bound")
    return clip,_hash(payload)


def preview(conn,campaign_id,run_id,*,expected_review_sha256,proposal_sha256,
            min_ms=15000,target_ms=30000,max_ms=60000,keywords=(),limit=5,
            expected_lineage_sha256=None,clock=time.time):
    _validate_selection(campaign_id,run_id,expected_review_sha256,proposal_sha256,expected_lineage_sha256)
    snapshot=merged_run(conn,campaign_id,run_id,clock=clock,include_lineage=True)
    return _preview_snapshot(snapshot,campaign_id,run_id,expected_review_sha256=expected_review_sha256,
        proposal_sha256=proposal_sha256,expected_lineage_sha256=expected_lineage_sha256,
        min_ms=min_ms,target_ms=target_ms,max_ms=max_ms,keywords=keywords,limit=limit)


def _validate_selection(campaign_id,run_id,expected_review_sha256,proposal_sha256,expected_lineage_sha256):
    for value,size in ((campaign_id,32),(run_id,32),(expected_review_sha256,64),(proposal_sha256,64)):
        if not isinstance(value,str) or re.fullmatch(r"[0-9a-f]{%d}"%size,value) is None:
            raise ValueError("Invalid lineage selection")
    if expected_lineage_sha256 is not None and (not isinstance(expected_lineage_sha256,str)
            or re.fullmatch(r"[0-9a-f]{64}",expected_lineage_sha256) is None):
        raise ValueError("Invalid lineage digest")



def _preview_snapshot(snapshot,campaign_id,run_id,**options):
    result,_=_projection_snapshot(snapshot,campaign_id,run_id,**options)
    return result


def _projection_snapshot(snapshot,campaign_id,run_id,*,expected_review_sha256,proposal_sha256,
                         expected_lineage_sha256,min_ms,target_ms,max_ms,keywords,limit):
    """Internal manifest and clip-local payload from one reconstructed snapshot."""
    review=_review_merged(snapshot,campaign_id,run_id,min_ms=min_ms,max_ms=max_ms,
        target_ms=target_ms,keywords=keywords,limit=limit,expected_review_sha256=expected_review_sha256)
    proposal=next((p for p in review["candidates"] if p["proposal_sha256"]==proposal_sha256),None)
    if proposal is None:
        raise ValueError("Proposal not present in exact review")
    start,end=proposal["start_ms"],proposal["end_ms"]
    clip,digest=_project(snapshot["merged"],start,end)
    identity=snapshot["lineage"]
    manifest={"schema_version":1,"kind":"advisory-clip-projection-v1",
        "campaign_id":campaign_id,"run_id":run_id,"journal_sha256":review["journal_sha256"],
        "review_sha256":review["review_sha256"],"proposal_sha256":proposal_sha256,
        "attempt_evidence_sha256":review["attempt_evidence_sha256"],
        "config_sha256":identity["config_sha256"],"permission_sha256":identity["permission_sha256"],
        "simulated":review["simulated"],"all_completed_windows_have_evidence":review["all_completed_windows_have_evidence"],
        "source_audio_ms":review["audio_ms"],"source_start_ms":start,"source_end_ms":end,
        "clip_audio_ms":clip.audio_ms,"clip_transcript_sha256":digest,
        "segment_count":len(clip.segments),"word_count":sum(len(s.words) for s in clip.segments)}
    # Clip-relative payload is intentionally not returned or stored. Legacy
    # transcript rows describe a source prefix, not a clipped time origin.
    lineage_sha256=_hash(_encode(manifest))
    if expected_lineage_sha256 is not None and expected_lineage_sha256!=lineage_sha256:
        raise ValueError("Clip lineage changed")
    return {**manifest,"lineage_sha256":lineage_sha256,
        "expected_lineage_matched":expected_lineage_sha256 is not None,
        "read_only":True,"runtime_verified":False,"media_duration_verified":False,
        "production_lineage_verified":False,"legacy_insert_authorized":False,
        "candidate_creation_authorized":False,"publishing_enabled":False},clip


def report(data_dir,campaign_id,run_id,**options):
    return _read_report(data_dir,campaign_id,run_id,preview,**options)


# Fixed column order; only metadata and fingerprints are persisted.
_STORAGE_FIELDS=("lineage_sha256","campaign_id","run_id","journal_sha256","review_sha256",
    "proposal_sha256","attempt_evidence_sha256","config_sha256","permission_sha256",
    "clip_transcript_sha256","simulated","complete_evidence","source_audio_ms","source_start_ms",
    "source_end_ms","clip_audio_ms","segment_count","word_count")


def save(conn,campaign_id,run_id,*,confirmed=False,expected_review_sha256,proposal_sha256,
         expected_lineage_sha256,min_ms=15000,target_ms=30000,max_ms=60000,keywords=(),limit=5,
         clock=time.time):
    """Explicit advisory metadata save; not candidate creation or production permission.

    Owns its transaction. Rebuild the exact projection under a writer lock,
    without committing an intermediate read snapshot. Hashing under the lock
    is intentionally conservative; native execution is not performed.
    """
    if confirmed is not True or conn.in_transaction:
        raise ValueError("Explicit advisory save requires idle connection")
    if expected_lineage_sha256 is None:
        raise ValueError("Exact lineage fingerprint required")
    _validate_selection(campaign_id,run_id,expected_review_sha256,proposal_sha256,expected_lineage_sha256)
    if conn.execute("PRAGMA foreign_keys").fetchone()!=(1,):
        raise ValueError("Advisory save requires foreign key enforcement")
    with conn:
        conn.execute("BEGIN IMMEDIATE")
        run,snapshot=_merged_run_locked(conn,campaign_id,run_id,clock=clock,include_lineage=True)
        result=_preview_snapshot(snapshot,campaign_id,run_id,expected_review_sha256=expected_review_sha256,
            proposal_sha256=proposal_sha256,expected_lineage_sha256=expected_lineage_sha256,
            min_ms=min_ms,target_ms=target_ms,max_ms=max_ms,keywords=keywords,limit=limit)
        fields={**result,"simulated":int(result["simulated"]),
                "complete_evidence":int(result["all_completed_windows_have_evidence"])}
        values=tuple(fields[k] for k in _STORAGE_FIELDS)
        columns=",".join(_STORAGE_FIELDS)
        rows=conn.execute("SELECT "+columns+",recorded_at FROM advisory_clip_lineage "
            "WHERE lineage_sha256=? OR (campaign_id=? AND run_id=? AND proposal_sha256=?)",
            (expected_lineage_sha256,campaign_id,run_id,proposal_sha256)).fetchall()
        # Recheck source/permission eligibility immediately before any write
        # (and on an idempotent save); external files are not locked by SQLite.
        _eligible(conn,run,clock)
        if rows:
            if len(rows)!=1 or rows[0][:-1]!=values:
                raise ValueError("Conflicting advisory lineage record")
            recorded_at=rows[0][-1]
            created=False
        else:
            recorded_at=int(clock())
            if not 0<=recorded_at<=4102444800 or recorded_at<run["created_at"]:
                raise ValueError("Invalid lineage recording time")
            conn.execute("INSERT INTO advisory_clip_lineage ("+columns+",recorded_at) VALUES ("+
                ",".join("?" for _ in range(len(values)+1))+")",(*values,recorded_at))
            created=True
    # Deliberately separate from the read-only preview contract.
    return {"schema_version":1,"campaign_id":campaign_id,"run_id":run_id,
            "proposal_sha256":proposal_sha256,"lineage_sha256":expected_lineage_sha256,
            "recorded_at":recorded_at,"created":created,"advisory_only":True,
            "runtime_verified":False,"media_duration_verified":False,
            "production_lineage_verified":False,"legacy_insert_authorized":False,
            "candidate_creation_authorized":False,"publishing_enabled":False}
