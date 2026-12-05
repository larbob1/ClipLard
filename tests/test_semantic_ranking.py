import json
import unittest

from cliplard.highlights import suggest_highlights
from cliplard.local_llm import FixtureScorer
from cliplard.semantic_ranking import RankingWeights, compare_highlights
from cliplard.transcription import Transcript, Segment


class SemanticRankingTests(unittest.TestCase):
    def setUp(self):
        self.transcript = Transcript("en", 65000, (
            Segment(0, 15000, "A clear example."),
            Segment(15000, 30000, "Another sentence."),
            Segment(35000, 50000, "A second topic."),
            Segment(50000, 65000, "A conclusion.")))
        self.baseline = suggest_highlights(self.transcript)
        self.ids = [f"t{h.start_ms}_{h.end_ms}" for h in self.baseline]

    def fixture(self, values):
        return FixtureScorer(json.dumps({"scores": [
            {"id": i, "score": v, "reason": "Unverified model explanation"}
            for i, v in zip(self.ids, values)]}).encode())

    def test_fixture_changes_order_and_preserves_evidence(self):
        self.assertEqual(len(self.ids), 2)
        result = compare_highlights(self.transcript, scorer=self.fixture([0, 100]),
                                    weights=RankingWeights(20, 80))
        self.assertTrue(result.simulated)
        self.assertEqual(result.method, "fixture-blend-v1")
        self.assertEqual([r.id for r in result.candidates], self.ids[::-1])
        for row in result.candidates:
            self.assertEqual(row.combined_score, (row.heuristic_score*20+row.semantic_score*80+50)//100)
            self.assertTrue(row.evidence)
            for e in row.evidence:
                s = self.transcript.segments[e.segment_index]
                self.assertEqual((e.start_ms, e.end_ms), (s.start_ms, s.end_ms))
                self.assertLessEqual(row.start_ms, e.start_ms)
                self.assertLessEqual(e.end_ms, row.end_ms)
        self.assertEqual([r.heuristic_rank for r in result.candidates], [2, 1])
        self.assertEqual([r.final_rank for r in result.candidates], [1, 2])
        self.assertNotIn("Unverified model explanation", repr(result))

    def test_default_and_bad_fixture_fallback_preserve_baseline(self):
        for scorer, reason in ((None, "no_fixture"), (FixtureScorer(b'{}'), "invalid_fixture")):
            result = compare_highlights(self.transcript, scorer=scorer)
            self.assertFalse(result.simulated)
            self.assertEqual(result.fallback_reason, reason)
            self.assertEqual([r.id for r in result.candidates], self.ids)
            self.assertEqual([r.combined_score for r in result.candidates], [h.score for h in self.baseline])
            self.assertTrue(all(r.semantic_score is None for r in result.candidates))

    def test_ties_preserve_order_and_repeatability(self):
        scorer = self.fixture([50, 50])
        a = compare_highlights(self.transcript, scorer=scorer, weights=RankingWeights(0, 100))
        self.assertEqual(a, compare_highlights(self.transcript, scorer=scorer, weights=RankingWeights(0, 100)))
        self.assertEqual([r.id for r in a.candidates], self.ids)

    def test_disabled_semantic_and_empty_transcript(self):
        result = compare_highlights(self.transcript, scorer=FixtureScorer(b'broken'),
                                    weights=RankingWeights(100, 0))
        self.assertEqual(result.fallback_reason, "semantic_disabled")
        self.assertEqual(compare_highlights(Transcript("en", 1000, ())).fallback_reason, "no_candidates")

    def test_oversized_excerpt_falls_back_without_truncation(self):
        t = Transcript("en", 30000, (Segment(0, 30000, "a"*4001),))
        result = compare_highlights(t, scorer=FixtureScorer(b'{}'))
        self.assertEqual(result.fallback_reason, "invalid_or_oversized_excerpt")
        self.assertEqual(len(result.candidates), 1)

    def test_invalid_weights_limit_and_nonfixture_scorer(self):
        for weights in ((True,99), (-1,101), (50,51), (50.0,50)):
            with self.assertRaises(ValueError):
                RankingWeights(*weights)
        for kwargs in ({"limit":21}, {"limit":True}, {"scorer":object()}, {"weights":None}):
            with self.assertRaises(ValueError):
                compare_highlights(self.transcript, **kwargs)
