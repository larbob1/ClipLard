import unittest
from types import SimpleNamespace
from unittest.mock import patch

from cliplard.highlight_diversity import (
    ClipWindow, DiversityPolicy, PairFixture, select_diverse, preview_diversity)
from cliplard.transcription import Transcript, Segment


class DiversityTests(unittest.TestCase):
    def setUp(self):
        self.t = Transcript("en", 60000, (
            Segment(0, 15000, "A useful garden idea."),
            Segment(15000, 30000, "A useful garden idea!"),
            Segment(30000, 45000, "Different computer hardware."),
            Segment(45000, 60000, "New astronomy research.")))
        self.a = ClipWindow(0, 15000, 90)
        self.b = ClipWindow(15000, 30000, 80)
        self.c = ClipWindow(30000, 45000, 70)
        self.d = ClipWindow(45000, 60000, 60)

    def test_lexical_duplicate_and_stable_order(self):
        result = select_diverse(self.t, (self.c, self.b, self.a))
        self.assertEqual(result.selected, (self.a, self.c))
        self.assertEqual(result.rejected[0].reason, "lexical_duplicate")
        self.assertEqual(result.rejected[0].compared_with, self.a.id)
        self.assertEqual(result, select_diverse(self.t, (self.a, self.c, self.b)))
        self.assertFalse(result.simulated)

    def test_overlap_policy_and_exact_threshold(self):
        x = ClipWindow(0, 30000, 100)
        y = ClipWindow(15000, 45000, 80)
        strict = select_diverse(self.t, (x, y))
        self.assertEqual(strict.rejected[0].reason, "overlap")
        allowed = select_diverse(self.t, (x, y), policy=DiversityPolicy(max_overlap_percent=50))
        self.assertEqual(allowed.selected, (x, y))

    def test_fixture_pair_is_synthetic_and_does_not_override_lexical(self):
        fixtures = (PairFixture(self.c.id, self.a.id, 90), PairFixture(self.a.id, self.b.id, 0))
        result = select_diverse(self.t, (self.a, self.b, self.c), fixtures=fixtures)
        self.assertTrue(result.simulated)
        self.assertEqual(result.selected, (self.a,))
        self.assertEqual([r.reason for r in result.rejected], ["lexical_duplicate", "fixture_duplicate"])

    def test_policy_min_score_limit_and_ties(self):
        a = ClipWindow(0, 15000, 70)
        c = ClipWindow(30000, 45000, 70)
        result = select_diverse(self.t, (c, self.d, a), policy=DiversityPolicy(limit=1, min_score=65))
        self.assertEqual(result.selected, (a,))
        self.assertEqual([r.reason for r in result.rejected], ["selection_limit", "below_min_score"])

    def test_invalid_policies_and_windows(self):
        for kwargs in ({"limit":True}, {"duplicate_percent":0}, {"max_overlap_percent":100}, {"min_score":101}):
            with self.assertRaises(ValueError):
                DiversityPolicy(**kwargs)
        for windows in ((self.a, self.a), (ClipWindow(1, 15000, 90),),
                        (ClipWindow(0, 15001, 90),), (ClipWindow(0, 61000, 90),)):
            with self.assertRaises(ValueError):
                select_diverse(self.t, windows)

    def test_unknown_and_reversed_duplicate_fixture_pairs(self):
        p = PairFixture(self.a.id, self.b.id, 80)
        for fixtures in ((PairFixture(self.a.id, "unknown", 80),),
                         (p, PairFixture(self.b.id, self.a.id, 80))):
            with self.assertRaises(ValueError):
                select_diverse(self.t, (self.a, self.b), fixtures=fixtures)

    def test_empty_and_permission_gate(self):
        self.assertEqual(select_diverse(self.t, ()).selected, ())
        clock = lambda: 10
        with patch("cliplard.highlight_diversity.load_for_processing",
                   return_value=SimpleNamespace(id="test", transcript=self.t)) as load:
            result = preview_diversity(None, "c", "t", clock=clock)
            load.assert_called_once_with(None, "c", "t", clock=clock)
            self.assertFalse(result["simulated"])
            self.assertTrue(result["selected"])
        with patch("cliplard.highlight_diversity.load_for_processing", side_effect=ValueError("Denied")):
            with self.assertRaisesRegex(ValueError, "Denied"):
                preview_diversity(None, "c", "t")
