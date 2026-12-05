"""Fixture-only anonymous speaker and scene analysis for crop previews.

Labels are local synthetic associations, not names, biometric identities,
or inferred audio-to-face matches. No provider, media or network is accessed.
"""
from dataclasses import dataclass
import re
from typing import Protocol

from .crop_planner import SubjectBox, Observation, plan_crop


def _label(value):
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,32}", value):
        raise ValueError("Invalid anonymous speaker label")


def _time(value):
    if type(value) is not int or not 0 <= value <= 120000:
        raise ValueError("Invalid clip-relative time")


@dataclass(frozen=True)
class SpeakerTurn:
    start_ms: int
    end_ms: int
    label: str

    def __post_init__(self):
        _time(self.start_ms)
        _time(self.end_ms)
        _label(self.label)
        if self.end_ms <= self.start_ms:
            raise ValueError("Invalid speaker interval")


@dataclass(frozen=True)
class SceneBoundary:
    time_ms: int

    def __post_init__(self):
        _time(self.time_ms)


@dataclass(frozen=True)
class SpeakerTimeline:
    duration_ms: int
    turns: tuple[SpeakerTurn, ...]
    scenes: tuple[SceneBoundary, ...] = ()
    simulated: bool = True

    def __post_init__(self):
        _time(self.duration_ms)
        if self.duration_ms == 0 or self.simulated is not True:
            raise ValueError("Expected nonempty simulated timeline")
        if (not isinstance(self.turns, tuple) or len(self.turns) > 2400
                or any(not isinstance(t, SpeakerTurn) or t.end_ms > self.duration_ms for t in self.turns)
                or tuple(sorted(self.turns, key=lambda t: (t.start_ms, t.end_ms, t.label))) != self.turns
                or len(set(self.turns)) != len(self.turns)):
            raise ValueError("Invalid ordered speaker turns")
        if (not isinstance(self.scenes, tuple) or len(self.scenes) > 2400
                or any(not isinstance(s, SceneBoundary) or not 0 < s.time_ms < self.duration_ms for s in self.scenes)
                or any(a.time_ms >= b.time_ms for a, b in zip(self.scenes, self.scenes[1:]))):
            raise ValueError("Invalid ordered scene boundaries")


class LocalDiarizer(Protocol):
    def analyze(self, duration_ms: int) -> SpeakerTimeline: ...


@dataclass(frozen=True)
class FixtureDiarizer:
    timeline: SpeakerTimeline

    def analyze(self, duration_ms):
        _time(duration_ms)
        if not isinstance(self.timeline, SpeakerTimeline) or duration_ms != self.timeline.duration_ms:
            raise ValueError("Fixture duration mismatch")
        return self.timeline


@dataclass(frozen=True)
class TurnQuality:
    speech_ms: int
    overlap_ms: int
    silence_ms: int
    short_turns: int
    distinct_labels: int


def review_turns(timeline):
    """Measure union coverage and simultaneous distinct-speaker coverage."""
    if not isinstance(timeline, SpeakerTimeline):
        raise ValueError("Expected speaker timeline")
    events = {}
    for t in timeline.turns:
        events.setdefault(t.start_ms, []).append((t.label, 1))
        events.setdefault(t.end_ms, []).append((t.label, -1))
    active = {}
    speech = overlap = previous = 0
    for timestamp, changes in sorted(events.items()):
        span = timestamp-previous
        if active:
            speech += span
        if len(active) > 1:
            overlap += span
        for label, delta in changes:
            count = active.get(label, 0)+delta
            if count:
                active[label] = count
            else:
                active.pop(label, None)
        previous = timestamp
    return TurnQuality(speech, overlap, timeline.duration_ms-speech,
                       sum(t.end_ms-t.start_ms < 500 for t in timeline.turns),
                       len({t.label for t in timeline.turns}))


@dataclass(frozen=True)
class AssociatedSubject:
    label: str
    box: SubjectBox

    def __post_init__(self):
        _label(self.label)
        if not isinstance(self.box, SubjectBox):
            raise ValueError("Invalid subject box")


@dataclass(frozen=True)
class SpeakerObservation:
    time_ms: int
    subjects: tuple[AssociatedSubject, ...] = ()

    def __post_init__(self):
        _time(self.time_ms)
        if (not isinstance(self.subjects, tuple) or len(self.subjects) > 64
                or any(not isinstance(s, AssociatedSubject) for s in self.subjects)
                or len({s.label for s in self.subjects}) != len(self.subjects)):
            raise ValueError("Invalid associated subjects")


@dataclass(frozen=True)
class SpeakerCropPreview:
    points: tuple
    decisions: tuple[str, ...]
    simulated: bool = True


def plan_speaker_crop(width, height, timeline, observations, *, confidence=.6, speed=1.0):
    """Favor the sole active associated speaker; hold on ambiguous/missing speech.

    Existing planner clamps and smooths crop positions. Scene boundaries are
    validated metadata only; shot-change reset behavior is reserved for W019.
    """
    if (not isinstance(timeline, SpeakerTimeline) or not isinstance(observations, tuple)
            or not 1 <= len(observations) <= 2400
            or any(not isinstance(o, SpeakerObservation) or o.time_ms >= timeline.duration_ms
                   for o in observations)
            or any(a.time_ms >= b.time_ms for a, b in zip(observations, observations[1:]))):
        raise ValueError("Invalid speaker crop observations")
    # Validate thresholds via the existing planner before using confidence.
    plan_crop(width, height, (Observation(0),), confidence=confidence, speed=speed)
    observations_for_crop = []
    decisions = []
    for o in observations:
        active = {t.label for t in timeline.turns if t.start_ms <= o.time_ms < t.end_ms}
        boxes = ()
        if len(active) > 1:
            decision = "overlapping_speakers"
        elif not active:
            decision = "no_active_speaker"
        else:
            matched = tuple(s.box for s in o.subjects if s.label in active and s.box.confidence >= confidence)
            if matched:
                boxes = matched
                decision = "active_speaker"
            else:
                decision = "speaker_not_visible"
        observations_for_crop.append(Observation(o.time_ms, boxes))
        decisions.append(decision)
    return SpeakerCropPreview(plan_crop(width, height, tuple(observations_for_crop),
                                        confidence=confidence, speed=speed), tuple(decisions))
