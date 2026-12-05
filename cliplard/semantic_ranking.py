"""Offline semantic ranking comparison; no production inference or persistence.

Evidence is generated from validated transcript boundaries, never model reasons.
The fixture adapter is deliberately the only inference path until D014 resolves.
"""
from dataclasses import dataclass

from .highlights import suggest_highlights
from .local_llm import FixtureScorer, LocalInferenceError, ScoringCandidate
from .transcription import Transcript


@dataclass(frozen=True)
class RankingWeights:
    heuristic: int = 60
    semantic: int = 40

    def __post_init__(self):
        if (type(self.heuristic) is not int or type(self.semantic) is not int
                or min(self.heuristic, self.semantic) < 0
                or self.heuristic + self.semantic != 100):
            raise ValueError("Weights must be nonnegative integers totaling 100")


@dataclass(frozen=True)
class Evidence:
    segment_index: int
    start_ms: int
    end_ms: int


@dataclass(frozen=True)
class RankedHighlight:
    id: str
    start_ms: int
    end_ms: int
    evidence: tuple[Evidence, ...]
    heuristic_score: int
    semantic_score: int | None
    combined_score: int
    heuristic_rank: int
    final_rank: int


@dataclass(frozen=True)
class RankingComparison:
    candidates: tuple[RankedHighlight, ...]
    method: str
    weights: RankingWeights
    simulated: bool
    fallback_reason: str | None


def compare_highlights(transcript, *, scorer=None, weights=RankingWeights(), limit=5, **settings):
    """Rerank existing nonoverlapping suggestions, not all possible windows.

    Only a fixture scorer may be called. Evidence contains complete source
    segment references; no model-generated explanation is treated as fact.
    Invalid or oversized fixture inputs fall back for the entire batch.
    Scores use integer half-up rounding and ties preserve heuristic order.
    """
    if not isinstance(transcript, Transcript) or not isinstance(weights, RankingWeights):
        raise ValueError("Invalid ranking inputs")
    if scorer is not None and type(scorer) is not FixtureScorer:
        raise ValueError("Only offline fixture scoring is enabled")
    if type(limit) is not int or not 1 <= limit <= 20:
        raise ValueError("Comparison limit must be between 1 and 20")
    highlights = suggest_highlights(transcript, limit=limit, **settings)
    rows = []
    for rank, h in enumerate(highlights, 1):
        evidence = tuple(Evidence(i, s.start_ms, s.end_ms)
                         for i, s in enumerate(transcript.segments)
                         if h.start_ms <= s.start_ms and s.end_ms <= h.end_ms)
        rows.append((f"t{h.start_ms}_{h.end_ms}", h, evidence, rank))

    scores = {}
    fallback = None
    if not rows:
        fallback = "no_candidates"
    elif weights.semantic == 0:
        fallback = "semantic_disabled"
    elif scorer is None:
        fallback = "no_fixture"
    else:
        try:
            inputs = tuple(ScoringCandidate(identifier, "\n".join(
                transcript.segments[e.segment_index].text for e in evidence))
                for identifier, _, evidence, _ in rows)
            if sum(len(c.text.encode("utf-8")) for c in inputs) > 32000:
                raise ValueError("Excerpt budget exceeded")
        except (ValueError, UnicodeError):
            fallback = "invalid_or_oversized_excerpt"
        else:
            try:
                result = scorer.score(inputs)
                scores = {s.id: s.score for s in result.scores}
            except LocalInferenceError:
                fallback = "invalid_fixture"

    def combined(row):
        identifier, h, _, _ = row
        if fallback is not None:
            return h.score
        return (h.score * weights.heuristic + scores[identifier] * weights.semantic + 50) // 100

    ordered = sorted(rows, key=lambda row: (-combined(row), row[3]))
    ranked = tuple(RankedHighlight(identifier, h.start_ms, h.end_ms, evidence,
                                   h.score, scores.get(identifier), combined(row), old_rank, new_rank)
                   for new_rank, row in enumerate(ordered, 1)
                   for identifier, h, evidence, old_rank in (row,))
    return RankingComparison(ranked, "fixture-blend-v1" if fallback is None else "heuristic-v1",
                             weights, fallback is None, fallback)
