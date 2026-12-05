import unittest
from types import SimpleNamespace
from unittest.mock import patch

from cliplard.highlight_context import review_context, preview_context
from cliplard.transcription import Transcript, Segment


def transcript(*texts, language="en"):
    return Transcript(language, len(texts)*10000, tuple(
        Segment(i*10000, (i+1)*10000, text) for i, text in enumerate(texts)))


class HighlightContextTests(unittest.TestCase):
    def test_continuation_and_incomplete_end_have_grounded_evidence(self):
        t = transcript("We started the project", "and continued working", "on another idea.")
        review = review_context(t, 10000, 20000)
        self.assertEqual(review.context_score, 20)
        self.assertEqual([s.code for s in review.signals],
                         ["possible_mid_sentence_start", "opening_continuation_word",
                          "possible_unfinished_ending"])
        for signal in review.signals:
            for evidence in signal.evidence:
                segment = t.segments[evidence.segment_index]
                self.assertEqual((evidence.start_ms, evidence.end_ms),
                                 (segment.start_ms, segment.end_ms))

    def test_question_hook_and_stable_review(self):
        t = transcript("Why does this work?", "Here is the answer.")
        review = review_context(t, 0, 20000)
        self.assertEqual(review.context_score, 100)
        self.assertEqual(review.hook_score, 60)
        self.assertEqual(review, review_context(t, 0, 20000))

    def test_reference_and_ellipsis(self):
        t = transcript("A prior point.", "That is relevant...")
        review = review_context(t, 10000, 20000)
        self.assertEqual(review.context_score, 55)
        self.assertEqual({s.code for s in review.signals},
                         {"opening_context_reference", "possible_unfinished_ending"})

    def test_non_english_lexical_cues_disabled(self):
        t = transcript("And an example。", language="ja")
        review = review_context(t, 0, 10000)
        self.assertEqual(review.context_score, 100)
        self.assertEqual(review.signals, ())

    def test_large_gap_does_not_imply_continuation(self):
        t = Transcript("en", 30000, (Segment(0, 5000, "Prior fragment"),
                       Segment(15000, 30000, "A new topic.")))
        self.assertEqual(review_context(t, 15000, 30000).context_score, 100)
        self.assertIn("internal_speech_gap", [s.code for s in review_context(t, 0, 30000).signals])

    def test_invalid_and_oversized_windows(self):
        t = transcript("A sentence.", "A second sentence.")
        for a, b in ((1,10000), (0,9999), (True,10000), (10000,10000), (0,30000)):
            with self.assertRaises(ValueError):
                review_context(t, a, b)
        long = Transcript("en", 65000, tuple(
            Segment(i*1000, (i+1)*1000, "Text.") for i in range(65)))
        with self.assertRaises(ValueError):
            review_context(long, 0, 65000)

    def test_preview_uses_permission_gate_and_does_not_change_suggestions(self):
        t = transcript("Why is this useful?", "A short example.", "A conclusion.")
        clock = lambda: 42
        with patch("cliplard.highlight_context.load_for_processing",
                   return_value=SimpleNamespace(id="fixture", transcript=t)) as load:
            report = preview_context(None, "campaign", "transcript", clock=clock)
            load.assert_called_once_with(None, "campaign", "transcript", clock=clock)
            self.assertEqual(report["method"], "context-heuristic-v1")
            self.assertTrue(report["candidates"])
            for row in report["candidates"]:
                self.assertEqual(row["highlight"]["start_ms"], row["context"]["start_ms"])
        with patch("cliplard.highlight_context.load_for_processing", side_effect=ValueError("Denied")):
            with self.assertRaisesRegex(ValueError, "Denied"):
                preview_context(None, "campaign", "transcript", clock=clock)
