"""Deterministic, offline highlight suggestions, not a virality predictor."""
from dataclasses import asdict, dataclass
import re
import time

from .transcription import Transcript
from .transcript_reader import load_for_processing


@dataclass(frozen=True)
class Highlight:
    start_ms: int
    end_ms: int
    score: int
    speech_coverage: float
    keyword_matches: int
    sentence_ending: bool

    def to_dict(self):
        return asdict(self)


def suggest_highlights(transcript, *, min_ms=15000, max_ms=60000,
                       target_ms=30000, keywords=(), limit=5):
    """Rank whole-segment windows; return nonoverlapping, bounded suggestions.

    Score: 40% speech coverage, 30% target length, 20% keyword coverage,
    10% terminal punctuation. Without keywords, redistribute their weight
    to speech coverage. This is a transparent heuristic, not semantic AI.
    """
    if not isinstance(transcript,Transcript):
        raise ValueError("Expected validated transcript")
    return _suggest_segments(transcript.segments,min_ms=min_ms,max_ms=max_ms,
                             target_ms=target_ms,keywords=keywords,limit=limit)


def _suggest_segments(segments,*,min_ms=15000,max_ms=60000,target_ms=30000,keywords=(),limit=5):
    # Private shared scorer. Callers must supply validated ordered segments.
    if any(type(n) is not int for n in (min_ms,max_ms,target_ms,limit)) or not (
            1000 <= min_ms <= target_ms <= max_ms <= 120000 and 1 <= limit <= 50):
        raise ValueError("Invalid highlight settings")
    if not isinstance(keywords,tuple) or len(keywords)>20 or any(
        not isinstance(k,str) or not k.strip() or len(k)>100 for k in keywords):
        raise ValueError("Invalid keywords")
    terms = tuple(dict.fromkeys(k.strip().casefold() for k in keywords))
    # Precompute keyword matches once; cap each window at 64 segments.
    masks = [sum(1 << i for i,term in enumerate(terms) if term in s.text.casefold())
             for s in segments]
    candidates = []
    for i, first in enumerate(segments):
        spoken = 0
        mask = 0
        best = None
        for j in range(i,min(len(segments),i+64)):
            segment = segments[j]
            duration = segment.end_ms-first.start_ms
            if duration > max_ms:
                break
            if j>i and segment.start_ms-segments[j-1].end_ms > 5000:
                break
            spoken += segment.end_ms-segment.start_ms
            mask |= masks[j]
            if duration < min_ms:
                continue
            coverage = spoken/duration
            length_fit = max(0,1-abs(duration-target_ms)/target_ms)
            ending = bool(re.search(r'[.!?。！？]["\'”’)]*\s*$',segment.text))
            matches = mask.bit_count()
            score = round((40 if terms else 60)*coverage+30*length_fit+
                          (20*matches/len(terms) if terms else 0)+10*ending)
            candidate = Highlight(first.start_ms,segment.end_ms,score,round(coverage,4),matches,ending)
            if best is None or (candidate.score,-abs(duration-target_ms),-candidate.end_ms) > (
                    best.score,-abs(best.end_ms-best.start_ms-target_ms),-best.end_ms):
                best = candidate
        if best is not None:
            candidates.append(best)
    candidates.sort(key=lambda c:(-c.score,c.start_ms,c.end_ms))
    selected = []
    for candidate in candidates:
        if all(candidate.end_ms <= c.start_ms or candidate.start_ms >= c.end_ms for c in selected):
            selected.append(candidate)
            if len(selected) == limit:
                break
    return tuple(selected)


def preview_highlights(conn,campaign_id,transcript_id,*,clock=time.time,**settings):
    stored = load_for_processing(conn,campaign_id,transcript_id,clock=clock)
    return {"transcript_id":stored.id,"audio_ms":stored.transcript.audio_ms,
            "method":"heuristic-v1","candidates":[c.to_dict() for c in
                suggest_highlights(stored.transcript,**settings)]}


def preview_long_highlights(conn,campaign_id,run_id,*,clock=time.time,
                            min_ms=15000,max_ms=60000,target_ms=30000,keywords=(),limit=5,
                            expected_review_sha256=None):
    """Advisory source-relative suggestions from a complete verified journal.

    Simulation labels stay visible. No conversion to legacy transcripts,
    persisted candidates, approval or permission grant.
    """
    from .long_transcription import merged_run
    if expected_review_sha256 is not None and (not isinstance(expected_review_sha256,str)
            or not re.fullmatch(r"[0-9a-f]{64}",expected_review_sha256)):
        raise ValueError("Invalid highlight review digest")
    result=merged_run(conn,campaign_id,run_id,clock=clock)
    return _review_merged(result,campaign_id,run_id,min_ms=min_ms,max_ms=max_ms,
        target_ms=target_ms,keywords=keywords,limit=limit,expected_review_sha256=expected_review_sha256)


def _review_merged(result,campaign_id,run_id,*,min_ms,max_ms,target_ms,keywords,limit,expected_review_sha256):
    """Private scorer for a single already validated merged journal snapshot."""
    from .long_transcription import _encode,_hash
    if expected_review_sha256 is not None and (not isinstance(expected_review_sha256,str)
            or not re.fullmatch(r"[0-9a-f]{64}",expected_review_sha256)):
        raise ValueError("Invalid highlight review digest")
    merged=result["merged"]
    settings={"min_ms":min_ms,"max_ms":max_ms,"target_ms":target_ms,"keywords":keywords,"limit":limit}
    suggestions=_suggest_segments(merged.segments,**settings)
    candidates=[item.to_dict() for item in suggestions]
    evidence={"version":1,"method":"heuristic-v1","campaign_id":campaign_id,"run_id":run_id,
              "journal_sha256":result["journal_sha256"],"simulated":result["simulated"],
              "settings":settings,"candidates":candidates}
    review_sha256=_hash(_encode(evidence))
    if expected_review_sha256 is not None and expected_review_sha256!=review_sha256:
        raise ValueError("Long highlight review changed")
    # No DB writes or approval: IDs identify proposals within this exact review.
    proposals=[{**candidate,"proposal_sha256":_hash(_encode({
        "version":1,"review_sha256":review_sha256,"candidate":candidate}))}
        for candidate in candidates]
    return {"schema_version":1,"run_id":run_id,"campaign_id":campaign_id,
            "journal_sha256":result["journal_sha256"],"review_sha256":review_sha256,
            "attempt_evidence_sha256":result["attempt_evidence_sha256"],
            "all_completed_windows_have_evidence":result["all_completed_windows_have_evidence"],
            "expected_review_matched":expected_review_sha256 is not None,
            "audio_ms":merged.audio_ms,"simulated":result["simulated"],
            "method":"heuristic-v1","context_segments_discarded":merged.context_segments_discarded,
            "overlapping_segments_discarded":merged.overlapping_segments_discarded,
            "candidates":proposals,"proposal_ids_are_advisory":True,
            "candidate_creation_authorized":False,"runtime_verified":False,
            "publishing_enabled":False}


def long_highlights_report(data_dir,campaign_id,run_id,**settings):
    from contextlib import closing
    from pathlib import Path
    import sqlite3
    import stat
    from .backup import DB_NAME
    from .database_health import MAX_BYTES
    from .migrations import SCHEMA_VERSION
    path=Path(data_dir).expanduser()/DB_NAME
    info=path.lstat()
    if not stat.S_ISREG(info.st_mode) or not 0<info.st_size<=MAX_BYTES:
        raise ValueError("Unsupported database file")
    with closing(sqlite3.connect(path.resolve(strict=True).as_uri()+"?mode=ro",uri=True,timeout=1)) as conn:
        conn.execute("PRAGMA trusted_schema=OFF")
        conn.execute("PRAGMA query_only=ON")
        if conn.execute("PRAGMA user_version").fetchone()[0]!=SCHEMA_VERSION:
            raise ValueError("Incompatible database schema")
        return preview_long_highlights(conn,campaign_id,run_id,**settings)
