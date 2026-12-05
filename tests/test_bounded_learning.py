import unittest

from cliplard.bounded_learning import FixtureObservation, propose
from cliplard.semantic_ranking import RankingWeights


def batch(prefix, count=10, completed=90, heuristic=10, semantic=90):
    return [FixtureObservation(f"{prefix}c{i}", f"{prefix}s{i}",
                               heuristic, semantic, 100, completed)
            for i in range(count)]


class BoundedLearningTests(unittest.TestCase):
    def test_positive_proposal_is_bounded_and_read_only(self):
        baseline = RankingWeights()
        result = propose(batch("a"), batch("b"), baseline=baseline, simulated=True)
        self.assertEqual(result["status"], "review_proposal")
        self.assertEqual(result["proposed_semantic"], 45)
        self.assertEqual(baseline.semantic, 40)
        self.assertFalse(result["automatic_apply"])
        self.assertFalse(result["publishing_enabled"])
        self.assertTrue(result["simulated"])
        self.assertLess(result["holdout_loss"]["candidate_sum"],
                        result["holdout_loss"]["baseline_sum"])

    def test_holdout_can_reject_but_cannot_choose_direction(self):
        result = propose(batch("a"), batch("b", completed=10), simulated=True)
        self.assertEqual(result["evaluated_semantic"], 45)
        self.assertEqual(result["status"], "holdout_rejected")
        self.assertIsNone(result["proposed_semantic"])

    def test_training_gain_required_even_when_holdout_improves(self):
        result = propose(batch("a", completed=42), batch("b"), simulated=True)
        self.assertEqual(result["status"], "no_training_gain")
        self.assertIsNone(result["holdout_loss"])

    def test_minimum_independent_samples(self):
        for training, holdout in ((batch("a", 9), batch("b")),
                                  (batch("a"), batch("b", 9))):
            result = propose(training, holdout, simulated=True)
            self.assertEqual(result["status"], "insufficient_samples")
            self.assertIsNone(result["proposed_semantic"])

    def test_clip_and_source_overlap(self):
        training = batch("a")
        holdout = batch("b")
        for row in (FixtureObservation("ac0", "new", 10, 90, 100, 90),
                    FixtureObservation("new", "as0", 10, 90, 100, 90)):
            with self.assertRaises(ValueError):
                propose(training, [row, *holdout[1:]], simulated=True)

    def test_duplicate_source_within_partition(self):
        training = batch("a")
        training[1] = FixtureObservation("unique", "as0", 10, 90, 100, 90)
        with self.assertRaises(ValueError):
            propose(training, batch("b"), simulated=True)

    def test_invalid_metrics_and_explicit_simulation(self):
        for values in ((10,90,99,90), (10,90,100,101), (True,90,100,90),
                       (10,90,True,0), (10,101,100,90)):
            with self.assertRaises(ValueError):
                FixtureObservation("c", "s", *values)
        with self.assertRaises(ValueError):
            propose(batch("a"), batch("b"))
        with self.assertRaises(ValueError):
            propose(batch("a", 201), batch("b"), simulated=True)

    def test_boundary_and_negative_direction(self):
        result = propose(batch("a", completed=10), batch("b", completed=10),
                         baseline=RankingWeights(0,100), simulated=True)
        self.assertEqual(result["proposed_semantic"], 95)
        result = propose(batch("a"), batch("b"),
                         baseline=RankingWeights(0,100), simulated=True)
        self.assertEqual(result["status"], "no_training_gain")
