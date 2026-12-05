"""Validated local transcription contracts and a clearly labelled fixture provider."""
from dataclasses import asdict, dataclass
from pathlib import Path
import math
from typing import Protocol


def _span(start, end):
    if type(start) is not int or type(end) is not int or not 0 <= start < end:
        raise ValueError("Invalid timestamp range")


def _text(value, limit):
    if not isinstance(value, str) or not value.strip() or len(value) > limit:
        raise ValueError("Invalid transcript text")


@dataclass(frozen=True)
class Word:
    start_ms: int
    end_ms: int
    text: str

    def __post_init__(self):
        _span(self.start_ms, self.end_ms)
        _text(self.text, 500)


@dataclass(frozen=True)
class Segment:
    start_ms: int
    end_ms: int
    text: str
    words: tuple[Word, ...] = ()

    def __post_init__(self):
        _span(self.start_ms, self.end_ms)
        _text(self.text, 20000)
        if not isinstance(self.words, tuple) or len(self.words) > 2000:
            raise ValueError("Invalid word collection")
        previous = self.start_ms
        for word in self.words:
            if (not isinstance(word, Word) or word.start_ms < previous or
                    word.end_ms > self.end_ms):
                raise ValueError("Word outside ordered segment")
            previous = word.end_ms


@dataclass(frozen=True)
class Transcript:
    language: str
    audio_ms: int
    segments: tuple[Segment, ...]
    language_confidence: float | None = None

    def __post_init__(self):
        _text(self.language, 35)
        confidence = self.language_confidence
        if confidence is not None and (type(confidence) not in (int,float) or not math.isfinite(confidence) or not 0 <= confidence <= 1):
            raise ValueError("Invalid language confidence")
        if type(self.audio_ms) is not int or not 1 <= self.audio_ms <= 600000:
            raise ValueError("Invalid audio coverage")
        if not isinstance(self.segments, tuple) or len(self.segments) > 10000:
            raise ValueError("Invalid segment collection")
        previous = 0
        for segment in self.segments:
            if (not isinstance(segment, Segment) or segment.start_ms < previous or
                    segment.end_ms > self.audio_ms):
                raise ValueError("Segment outside ordered audio coverage")
            previous = segment.end_ms

    def to_dict(self):
        value = asdict(self)
        # Preserve old canonical payload hashes when confidence was not recorded.
        if self.language_confidence is None:
            del value['language_confidence']
        return value


class TranscriptionProvider(Protocol):
    name: str
    model: str
    simulated: bool

    def transcribe(self, audio: Path) -> Transcript: ...


@dataclass(frozen=True)
class FixtureTranscriber:
    transcript: Transcript
    name: str = "fixture"
    model: str = "synthetic"
    simulated: bool = True

    def __post_init__(self):
        if (self.name, self.model, self.simulated) != ("fixture", "synthetic", True) or self.simulated is not True:
            raise ValueError("Fixture identity cannot represent real inference")

    def transcribe(self, audio: Path) -> Transcript:
        if not audio.is_file():
            raise ValueError("Missing prepared audio")
        return self.transcript
