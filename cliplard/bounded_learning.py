"""Bounded, offline synthetic weight proposals; never mutate ranking or publish.

Scores are treated as fixture predictions of completion, not calibrated
probabilities. Evaluation is clip-weighted, not view-weighted. Holdout data
cannot select the direction or magnitude of an adjustment.
"""
from dataclasses import dataclass
import re

from .semantic_ranking import RankingWeights

MIN_GROUPS = 10
MIN_VIEWS = 100
MAX_ROWS = 200
STEP = 5
# Mean squared error in basis-point units, not a significance test.
MIN_GAIN = 10000


@dataclass(frozen=True)
class FixtureObservation:
    clip_id: str
    source_group: str
    heuristic: int
    semantic: int
    views: int
    completed_views: int

    def __post_init__(self):
        for value in (self.clip_id, self.source_group):
            if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z0-9_-]{1,64}", value):
                raise ValueError("Invalid synthetic identifier")
        for value in (self.heuristic, self.semantic):
            if type(value) is not int or not 0 <= value <= 100:
                raise ValueError("Invalid fixture score")
        if (type(self.views) is not int or not MIN_VIEWS <= self.views <= 1000000000
                or type(self.completed_views) is not int
                or not 0 <= self.completed_views <= self.views):
            raise ValueError("Invalid or insufficient paired fixture metrics")


def _validate(rows):
    if not isinstance(rows, (tuple, list)) or not 1 <= len(rows) <= MAX_ROWS:
        raise ValueError("Invalid fixture batch size")
    if any(type(row) is not FixtureObservation for row in rows):
        raise ValueError("Expected fixture observations")
    clips = {row.clip_id for row in rows}
    groups = {row.source_group for row in rows}
    if len(clips) != len(rows):
        raise ValueError("Duplicate clip observation")
    if len(groups) != len(rows):
        raise ValueError("Only one observation per source group is permitted")
    return clips, groups


def _loss(rows, semantic):
    # Exact integer arithmetic; targets rounded half-up to basis points.
    return sum((row.heuristic * (100-semantic) + row.semantic * semantic
                - (10000 * row.completed_views + row.views // 2) // row.views) ** 2
               for row in rows)


def propose(training, holdout, *, baseline=RankingWeights(), simulated=False):
    """Return a review-only suggestion with auditable train and holdout losses.

    Caller must supply isolated synthetic fixtures with source-group identifiers.
    No database reads, network, actual analytics, or automatic weight changes.
    The caller is responsible for truthful fixture labels and temporal separation.
    """
    if simulated is not True or type(baseline) is not RankingWeights:
        raise ValueError("Explicit synthetic evaluation required")
    train_clips, train_groups = _validate(training)
    test_clips, test_groups = _validate(holdout)
    if train_clips & test_clips or train_groups & test_groups:
        raise ValueError("Training and holdout overlap")
    result = {"schema_version": 1, "simulated": True, "publishing_enabled": False,
              "automatic_apply": False, "training_count": len(training),
              "holdout_count": len(holdout), "baseline_semantic": baseline.semantic,
              "proposed_semantic": None, "evaluated_semantic": None,
              "training_loss": None, "holdout_loss": None,
              "minimum_mean_squared_gain": MIN_GAIN}
    if min(len(train_groups), len(test_groups)) < MIN_GROUPS:
        return {**result, "status": "insufficient_samples"}
    base = baseline.semantic
    choices = [v for v in (base-STEP, base+STEP) if 0 <= v <= 100]
    before = _loss(training, base)
    # Stable tie break; holdout has no influence on candidate selection.
    candidate = min(choices, key=lambda v: (_loss(training, v), v))
    after = _loss(training, candidate)
    result["training_loss"] = {"baseline_sum": before, "candidate_sum": after}
    result["evaluated_semantic"] = candidate
    if before-after < MIN_GAIN * len(training):
        return {**result, "status": "no_training_gain"}
    before_test = _loss(holdout, base)
    after_test = _loss(holdout, candidate)
    result["holdout_loss"] = {"baseline_sum": before_test, "candidate_sum": after_test}
    if before_test-after_test < MIN_GAIN * len(holdout):
        return {**result, "status": "holdout_rejected"}
    return {**result, "status": "review_proposal", "proposed_semantic": candidate}
