"""Read-only, deterministic highlight context diagnostics.

Punctuation and English lexical cues are imperfect review signals, not
proof of complete sentences, semantic independence, or audience engagement.
"""
from dataclasses import asdict, dataclass
import re
import time

from .highlights import suggest_highlights
from .semantic_ranking import Evidence
from .transcription import Transcript
from .transcript_reader import load_for_processing

_END = re.compile(r'[.!?。！？]["\'”’»)]*\s*$')
_ELLIPSIS = re.compile(r'(?:\.{2,}|…)["\'”’»)]*\s*$')
_CONTINUATION = re.compile(r"^(?:and|but|because|which|then|so|also|however)\b", re.I)
_REFERENCE = re.compile(r"^(?:this|that|these|those|it|they|he|she|as i said)\b", re.I)
_QUESTION = re.compile(r"^(?:what|why|how|when|where|who|can|could|would|did|do|does|is|are)\b", re.I)
_DIRECT = re.compile(r"^(?:here(?:'s| is)|imagine|consider|the reason|the problem)\b", re.I)


@dataclass(frozen=True)
class ContextSignal:
    code: str
    evidence: tuple[Evidence, ...]


@dataclass(frozen=True)
class ContextReview:
    start_ms: int
    end_ms: int
    context_score: int
    hook_score: int
    signals: tuple[ContextSignal, ...]
    method: str = "context-heuristic-v1"


def _ref(segments, index):
    s = segments[index]
    return Evidence(index, s.start_ms, s.end_ms)


def _ended(text):
    return bool(_END.search(text)) and not _ELLIPSIS.search(text)


def review_context(transcript, start_ms, end_ms):
    """Review an exact whole-segment window of at most 64 segments.

    The score is a review aid only. No text is rewritten and boundaries are
    not shifted. A large gap weakens evidence of a preceding continuation.
    English-specific lexical cues are disabled for other languages.
    """
    if (not isinstance(transcript, Transcript) or type(start_ms) is not int
            or type(end_ms) is not int or not 0 <= start_ms < end_ms <= transcript.audio_ms):
        raise ValueError("Invalid context review window")
    segments = transcript.segments
    first = next((i for i, s in enumerate(segments) if s.start_ms == start_ms), None)
    if first is None:
        raise ValueError("Expected whole-segment start")
    last = next((i for i in range(first, min(len(segments), first+64))
                 if segments[i].end_ms == end_ms), None)
    if last is None:
        raise ValueError("Expected bounded whole-segment end")

    signals = []
    def mark(code, *indexes):
        signals.append(ContextSignal(code, tuple(_ref(segments, i) for i in indexes)))

    opening = segments[first].text.strip()
    closing = segments[last].text.strip()
    english = transcript.language.casefold().replace("_", "-").split("-")[0] == "en"
    previous = segments[first-1] if first else None
    context = 100
    if previous is not None and start_ms-previous.end_ms <= 2000 and not _ended(previous.text):
        mark("possible_mid_sentence_start", first-1, first)
        context -= 35
    if english and _CONTINUATION.match(opening):
        mark("opening_continuation_word", first)
        context -= 15
    if english and _REFERENCE.match(opening):
        mark("opening_context_reference", first)
        context -= 15
    if not _ended(closing):
        mark("possible_unfinished_ending", last)
        context -= 30
    for i in range(first+1, last+1):
        if segments[i].start_ms-segments[i-1].end_ms > 5000:
            mark("internal_speech_gap", i-1, i)
            context -= 15
            break

    hook = 0
    # Restrict cues to opening text; a question later in the clip is not a hook.
    prefix = opening[:160]
    if "?" in prefix or "？" in prefix:
        mark("opening_question_punctuation", first)
        hook += 40
    if english and _QUESTION.match(prefix):
        mark("opening_question_word", first)
        hook += 20
    if english and _DIRECT.match(prefix):
        mark("opening_direct_framing", first)
        hook += 30
    if context < 70:
        hook = max(0, hook-20)
    return ContextReview(start_ms, end_ms, max(0, context), min(100, hook), tuple(signals))


def preview_context(conn, campaign_id, transcript_id, *, clock=time.time, **settings):
    """Permission-gated report using existing highlight suggestions."""
    stored = load_for_processing(conn, campaign_id, transcript_id, clock=clock)
    return {"transcript_id": stored.id, "method": "context-heuristic-v1",
            "candidates": [
                {"highlight": h.to_dict(), "context": asdict(review_context(
                    stored.transcript, h.start_ms, h.end_ms))}
                for h in suggest_highlights(stored.transcript, **settings)]}
