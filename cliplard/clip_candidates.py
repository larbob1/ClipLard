"""Persistent reviewable local clip suggestions; approval is not publication permission."""
import hashlib
import json
import time
from uuid import uuid4

from .campaigns import get_campaign
from .highlights import suggest_highlights
from .transcript_reader import load_for_processing, _load_checked

METHOD = "heuristic-v1"
_COLUMNS = ("id","transcript_id","transcript_sha256","source_sha256","start_ms","end_ms",
            "score","method","settings_json","state","created_at","reviewed_at")


def _digest(stored):
    payload = json.dumps(stored.transcript.to_dict(),ensure_ascii=False,sort_keys=True,
                         separators=(",",":"),allow_nan=False)
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()


def _row(conn,campaign_id,candidate_id):
    row=conn.execute("""SELECT c.* FROM clip_candidates c JOIN transcripts t ON t.id=c.transcript_id
        WHERE c.id=? AND t.campaign_id=?""",(candidate_id,campaign_id)).fetchone()
    if row is None:
        raise ValueError("Unknown clip candidate")
    return dict(zip(_COLUMNS,row))


def _public(row):
    return {k:v for k,v in row.items() if k not in ("transcript_sha256","source_sha256","settings_json")}


def list_candidates(conn,campaign_id,*,limit=100):
    get_campaign(conn,campaign_id)
    if type(limit) is not int or not 1<=limit<=500:
        raise ValueError("Invalid candidate limit")
    rows=conn.execute("""SELECT c.* FROM clip_candidates c JOIN transcripts t ON t.id=c.transcript_id
        WHERE t.campaign_id=? ORDER BY c.created_at DESC,c.score DESC,c.id LIMIT ?""",
        (campaign_id,limit))
    # Historical review state only; not a current eligibility decision.
    return [_public(dict(zip(_COLUMNS,row))) for row in rows]


def generate_candidates(conn,campaign_id,transcript_id,*,clock=time.time,
                        min_ms=15000,max_ms=60000,target_ms=30000,keywords=(),limit=5):
    stored=load_for_processing(conn,campaign_id,transcript_id,clock=clock)
    settings=dict(min_ms=min_ms,max_ms=max_ms,target_ms=target_ms,keywords=keywords,limit=limit)
    suggestions=suggest_highlights(stored.transcript,**settings)
    digest=_digest(stored)
    # Revalidate under a writer lock; no concurrent permission update may
    # interleave with the insert. Hashing under lock is a known performance cost.
    conn.execute("BEGIN IMMEDIATE")
    current=_load_checked(conn,campaign_id,transcript_id,clock=clock)
    if current != stored:
        raise ValueError("Transcript changed during selection")
    now=int(clock())
    results=[]
    for candidate in suggestions:
        conn.execute("""INSERT INTO clip_candidates
            (id,transcript_id,transcript_sha256,source_sha256,start_ms,end_ms,score,
             method,settings_json,state,created_at)
            VALUES (?,?,?,?,?,?,?,?,?,'pending',?)
            ON CONFLICT(transcript_id,start_ms,end_ms,method) DO NOTHING""",
            (uuid4().hex,transcript_id,digest,stored.source_sha256,candidate.start_ms,
             candidate.end_ms,candidate.score,METHOD,json.dumps(settings,sort_keys=True),now))
        identifier=conn.execute("""SELECT id FROM clip_candidates
            WHERE transcript_id=? AND start_ms=? AND end_ms=? AND method=?""",
            (transcript_id,candidate.start_ms,candidate.end_ms,METHOD)).fetchone()[0]
        row=_row(conn,campaign_id,identifier)
        if row["transcript_sha256"]!=digest or row["source_sha256"]!=stored.source_sha256:
            raise ValueError("Existing candidate has stale provenance")
        results.append(_public(row))
    return results


def _check_candidate(conn,campaign_id,row,*,clock):
    stored=_load_checked(conn,campaign_id,row["transcript_id"],clock=clock)
    starts={s.start_ms for s in stored.transcript.segments}
    ends={s.end_ms for s in stored.transcript.segments}
    if (row["method"]!=METHOD or row["transcript_sha256"]!=_digest(stored) or
            row["source_sha256"]!=stored.source_sha256 or
            not 1000<=row["end_ms"]-row["start_ms"]<=120000 or
            row["start_ms"] not in starts or row["end_ms"] not in ends or
            row["end_ms"]>stored.transcript.audio_ms):
        raise ValueError("Candidate provenance or range changed")
    return stored


def review_candidate(conn,campaign_id,candidate_id,decision,*,clock=time.time,expected_row=None):
    if decision not in ("approved","rejected"):
        raise ValueError("Invalid review decision")
    if conn.in_transaction:
        raise ValueError("Review requires idle connection")
    conn.execute("BEGIN IMMEDIATE")
    row=_row(conn,campaign_id,candidate_id)
    if expected_row is not None and row!=expected_row:
        raise ValueError("Candidate review changed")
    # Rejection remains possible when permission expires or a campaign pauses.
    if decision=="approved":
        _check_candidate(conn,campaign_id,row,clock=clock)
    now=int(clock())
    if now<row["created_at"] or (row["reviewed_at"] is not None and now<row["reviewed_at"]):
        raise ValueError("Invalid review time")
    conn.execute("UPDATE clip_candidates SET state=?,reviewed_at=? WHERE id=?",
                 (decision,now,candidate_id))
    return _public(_row(conn,campaign_id,candidate_id))


def load_approved_candidate(conn,campaign_id,candidate_id,*,clock=time.time):
    """Point-in-time local render eligibility; no renderer or publication grant."""
    if conn.in_transaction:
        raise ValueError("Candidate retrieval requires idle connection")
    row=_row(conn,campaign_id,candidate_id)
    if row["state"]!="approved":
        raise ValueError("Candidate not approved")
    _check_candidate(conn,campaign_id,row,clock=clock)
    if _row(conn,campaign_id,candidate_id)!=row:
        raise ValueError("Candidate changed during validation")
    return row
