"""Deterministic, offline duplicate-aware selection from bounded clip windows.

Lexical similarity is only a topic proxy. Optional pair scores are synthetic
fixtures, not actual semantic inference. All windows refer to one transcript.
"""
from dataclasses import asdict, dataclass
import re
import time
import unicodedata

from .highlights import suggest_highlights
from .transcription import Transcript
from .transcript_reader import load_for_processing


@dataclass(frozen=True)
class DiversityPolicy:
    limit: int = 5
    min_score: int = 0
    max_overlap_percent: int = 0
    duplicate_percent: int = 80

    def __post_init__(self):
        bounds = ((self.limit, 1, 20), (self.min_score, 0, 100),
                  (self.max_overlap_percent, 0, 99), (self.duplicate_percent, 1, 100))
        if any(type(v) is not int or not lo <= v <= hi for v, lo, hi in bounds):
            raise ValueError("Invalid diversity policy")


@dataclass(frozen=True)
class ClipWindow:
    start_ms: int
    end_ms: int
    score: int

    def __post_init__(self):
        if (any(type(v) is not int for v in (self.start_ms, self.end_ms, self.score))
                or not 0 <= self.start_ms < self.end_ms or not 0 <= self.score <= 100):
            raise ValueError("Invalid clip window")

    @property
    def id(self):
        return f"t{self.start_ms}_{self.end_ms}"


@dataclass(frozen=True)
class PairFixture:
    left_id: str
    right_id: str
    similarity: int

    def __post_init__(self):
        if (not isinstance(self.left_id, str) or not isinstance(self.right_id, str)
                or self.left_id == self.right_id or type(self.similarity) is not int
                or not 0 <= self.similarity <= 100):
            raise ValueError("Invalid fixture pair")


@dataclass(frozen=True)
class RejectedWindow:
    id: str
    reason: str
    compared_with: str | None = None


@dataclass(frozen=True)
class DiversityResult:
    selected: tuple[ClipWindow, ...]
    rejected: tuple[RejectedWindow, ...]
    policy: DiversityPolicy
    simulated: bool


def _terms(transcript, window, starts):
    first = starts.get(window.start_ms)
    if first is None:
        raise ValueError("Expected whole-segment start")
    parts = []
    size = 0
    for s in transcript.segments[first:first+64]:
        size += len(s.text)
        if size > 32000 or s.end_ms > window.end_ms:
            raise ValueError("Invalid or oversized clip excerpt")
        parts.append(s.text)
        if s.end_ms == window.end_ms:
            normalized = unicodedata.normalize("NFKC", " ".join(parts)).casefold()
            return set(re.findall(r"[^\W_]+", normalized))
    raise ValueError("Expected bounded whole-segment end")


def select_diverse(transcript, windows, *, policy=DiversityPolicy(), fixtures=()):
    """Greedy selection by score, then earliest start/end.

    Reject overlap above the allowed fraction of the shorter clip. Reject
    lexical Jaccard or fixture similarity at or above the duplicate threshold.
    A fixture can strengthen but never override lexical duplicate detection.
    No candidate windows or permissions are persisted or changed.
    """
    if (not isinstance(transcript, Transcript) or not isinstance(policy, DiversityPolicy)
            or not isinstance(windows, tuple) or len(windows) > 50
            or any(not isinstance(w, ClipWindow) for w in windows)):
        raise ValueError("Invalid diversity inputs")
    ids = {w.id for w in windows}
    if len(ids) != len(windows):
        raise ValueError("Duplicate window identity")
    if not isinstance(fixtures, tuple) or len(fixtures) > 1225:
        raise ValueError("Invalid fixture collection")
    pairs = {}
    for fixture in fixtures:
        if (not isinstance(fixture, PairFixture) or fixture.left_id not in ids
                or fixture.right_id not in ids):
            raise ValueError("Unknown fixture candidate")
        key = tuple(sorted((fixture.left_id, fixture.right_id)))
        if key in pairs:
            raise ValueError("Duplicate fixture pair")
        pairs[key] = fixture.similarity
    starts = {s.start_ms: i for i, s in enumerate(transcript.segments)}
    terms = {w.id: _terms(transcript, w, starts) for w in windows}
    selected = []
    rejected = []
    for w in sorted(windows, key=lambda w: (-w.score, w.start_ms, w.end_ms)):
        reason = None
        against = None
        if w.score < policy.min_score:
            reason = "below_min_score"
        else:
            for prior in selected:
                overlap = max(0, min(w.end_ms, prior.end_ms)-max(w.start_ms, prior.start_ms))
                shorter = min(w.end_ms-w.start_ms, prior.end_ms-prior.start_ms)
                if overlap*100 > shorter*policy.max_overlap_percent:
                    reason = "overlap"
                else:
                    left, right = terms[w.id], terms[prior.id]
                    union = left | right
                    if union and len(left & right)*100 >= len(union)*policy.duplicate_percent:
                        reason = "lexical_duplicate"
                    elif pairs.get(tuple(sorted((w.id, prior.id))), 0) >= policy.duplicate_percent:
                        reason = "fixture_duplicate"
                if reason:
                    against = prior.id
                    break
        if reason is None and len(selected) >= policy.limit:
            reason = "selection_limit"
        if reason:
            rejected.append(RejectedWindow(w.id, reason, against))
        else:
            selected.append(w)
    return DiversityResult(tuple(selected), tuple(rejected), policy, bool(fixtures))


def preview_diversity(conn, campaign_id, transcript_id, *, policy=DiversityPolicy(),
                      pool_limit=20, clock=time.time, **settings):
    """Permission-gated lexical review of existing nonoverlapping suggestions."""
    stored = load_for_processing(conn, campaign_id, transcript_id, clock=clock)
    windows = tuple(ClipWindow(h.start_ms, h.end_ms, h.score) for h in
                    suggest_highlights(stored.transcript, limit=pool_limit, **settings))
    return {"transcript_id": stored.id, "method": "diversity-lexical-v1",
            **asdict(select_diverse(stored.transcript, windows, policy=policy))}
