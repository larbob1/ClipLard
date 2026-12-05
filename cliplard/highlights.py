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
    if any(type(n) is not int for n in (min_ms,max_ms,target_ms,limit)) or not (
            1000 <= min_ms <= target_ms <= max_ms <= 120000 and 1 <= limit <= 50):
        raise ValueError("Invalid highlight settings")
    if not isinstance(keywords,tuple) or len(keywords)>20 or any(
        not isinstance(k,str) or not k.strip() or len(k)>100 for k in keywords):
        raise ValueError("Invalid keywords")
    terms = tuple(dict.fromkeys(k.strip().casefold() for k in keywords))
    segments = transcript.segments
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
