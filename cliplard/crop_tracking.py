"""Simulated shot-aware crop tracking using anonymous, caller-supplied labels.

Labels are scoped to a shot and are not biometric identities. This preview
does not infer associations, process media, or modify stored crop plans.
"""
from dataclasses import dataclass
import math

from .crop_planner import CropPoint, Observation, SubjectBox, plan_crop
from .speaker_scene import SceneBoundary, SpeakerObservation


@dataclass(frozen=True)
class TrackingPolicy:
    confidence: float = .6
    speed: float = 1.0
    hold_ms: int = 1500

    def __post_init__(self):
        if (any(type(v) not in (float, int) or not math.isfinite(v)
                for v in (self.confidence, self.speed))
                or not 0 <= self.confidence <= 1 or not .1 <= self.speed <= 4
                or type(self.hold_ms) is not int or not 0 <= self.hold_ms <= 10000):
            raise ValueError("Invalid tracking policy")


@dataclass(frozen=True)
class TrackingDecision:
    time_ms: int
    shot: int
    label: str | None
    reason: str


@dataclass(frozen=True)
class TrackingPreview:
    points: tuple[CropPoint, ...]
    decisions: tuple[TrackingDecision, ...]
    simulated: bool = True


def preview_tracking(width, height, observations, *, scenes=(), policy=TrackingPolicy()):
    """Maintain a supplied label while visible, briefly hold on missing samples.

    After the hold expires, reacquire the best available observation or move
    toward the center at the normal speed. A shot boundary clears association
    and smoothing state at the first sample in the new shot. Returned points
    are a preview; do not interpolate across different shot IDs.
    """
    if not isinstance(policy, TrackingPolicy):
        raise ValueError("Invalid tracking policy")
    if (not isinstance(observations, tuple) or not 1 <= len(observations) <= 2400
            or any(not isinstance(o, SpeakerObservation) for o in observations)
            or any(a.time_ms >= b.time_ms for a, b in zip(observations, observations[1:]))):
        raise ValueError("Expected ordered tracking observations")
    if (not isinstance(scenes, tuple) or len(scenes) > 2400
            or any(not isinstance(s, SceneBoundary) or not 0 < s.time_ms <= observations[-1].time_ms
                   for s in scenes)
            or any(a.time_ms >= b.time_ms for a, b in zip(scenes, scenes[1:]))):
        raise ValueError("Expected ordered scene boundaries")
    # Validate frame dimensions using the legacy crop implementation.
    plan_crop(width, height, (Observation(0),), confidence=policy.confidence, speed=policy.speed)
    center = SubjectBox(.45, .45, .1, .1, 1)
    points = []
    decisions = []
    batch = []
    shot = 0
    label = None
    seen = None

    def flush():
        if batch:
            points.extend(plan_crop(width, height, tuple(batch),
                                    confidence=policy.confidence, speed=policy.speed))
            batch.clear()

    for o in observations:
        reset = False
        while shot < len(scenes) and scenes[shot].time_ms <= o.time_ms:
            flush()
            shot += 1
            label = None
            seen = None
            reset = True
        available = {s.label: s.box for s in o.subjects if s.box.confidence >= policy.confidence}
        box = None
        if label is not None and label in available:
            box = available[label]
            seen = o.time_ms
            reason = "continued"
        elif label is not None and o.time_ms-seen <= policy.hold_ms:
            reason = "held_missing"
        elif available:
            label = min(available, key=lambda k: (-available[k].confidence,
                                                  -available[k].width*available[k].height, k))
            seen = o.time_ms
            box = available[label]
            reason = "acquired"
        else:
            label = None
            seen = None
            box = center
            reason = "centering"
        if reset:
            reason = "shot_reset_" + reason
        batch.append(Observation(o.time_ms, () if box is None else (box,)))
        decisions.append(TrackingDecision(o.time_ms, shot, label, reason))
    flush()
    return TrackingPreview(tuple(points), tuple(decisions))
