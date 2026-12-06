import json
import unittest
from cliplard.transcription import Transcript,Segment,Word
from cliplard.transcript_reader import decode_transcript
from cliplard.transcript_quality import diagnose,normalize_text
from cliplard.segmented_audio import MergedAudio


class TranscriptQualityTests(unittest.TestCase):
    def test_legacy_serialization_and_optional_confidence(self):
        legacy=Transcript("en",1000,())
        self.assertEqual(legacy.to_dict(),{"language":"en","audio_ms":1000,"segments":()})
        self.assertEqual(decode_transcript(json.dumps(legacy.to_dict())),legacy)
        current=Transcript("en",1000,(),0.8)
        self.assertEqual(decode_transcript(json.dumps(current.to_dict())),current)
        for value in (True,-0.1,1.1,float("nan"),float("inf"),"0.8"):
            with self.assertRaises(ValueError):
                Transcript("en",1000,(),value)

    def test_coverage_and_timing_flags(self):
        value=Transcript("en",15000,(
            Segment(5000,8000," Example  text ",(Word(5000,5020,"Example"),Word(5100,7900,"text"))),
            Segment(9000,10000,"Untimed."),
        ),0.5)
        result=diagnose(value)
        self.assertEqual(result["segment_coverage_ms"],4000)
        self.assertEqual(result["word_coverage_ms"],2820)
        self.assertEqual(result["largest_untranscribed_gap_ms"],5000)
        self.assertEqual(result["segments_with_word_timing"],1)
        self.assertEqual(result["review_counts"]["long_gap"],2)
        for code in ("short_word","long_word","missing_word_timing","text_normalization_needed","low_language_confidence"):
            self.assertEqual(result["review_counts"][code],1)
        self.assertNotIn("Example",json.dumps(result))
        self.assertFalse(result["accuracy_verified"])
        self.assertEqual(value.segments[0].text," Example  text ")

    def test_silent_audio_and_unknown_confidence(self):
        result=diagnose(Transcript("en",6000,()))
        self.assertEqual(result["segment_coverage_ratio"],0)
        self.assertIsNone(result["language_confidence"])
        self.assertEqual(result["review_counts"]["no_segments"],1)
        self.assertEqual(result["review_counts"]["low_language_confidence"],0)
        self.assertEqual(result["largest_untranscribed_gap_ms"],6000)

    def test_unicode_normalization_preserves_meaning(self):
        self.assertEqual(normalize_text("  Cafe\u0301\t世界\nDon't!  "),"Café 世界 Don't!")
        self.assertEqual(normalize_text("a\u200db"),"a\u200db")
        for value in ("abc\x00def","a\ud800b","x"*20001):
            with self.assertRaises(ValueError):
                normalize_text(value)
        result=diagnose(Transcript("en",1000,(Segment(0,1000,"a\x00b"),)))
        self.assertEqual(result["review_counts"]["invalid_text"],1)

    def test_bounded_indicators_keep_exact_totals(self):
        segments=tuple(Segment(i*100,(i+1)*100,"x") for i in range(150))
        result=diagnose(Transcript("en",15000,segments))
        self.assertEqual(result["review_counts"]["missing_word_timing"],150)
        self.assertEqual(len(result["review_indicators"]),100)
        self.assertEqual(result["omitted_indicators"],50)

    def test_long_merge_conflicts_not_accuracy_claims(self):
        merged=MergedAudio("en",700000,(Segment(1000,2000,"One."),),2,3)
        result=diagnose(merged)
        self.assertEqual(result["merge_conflicts"],3)
        self.assertEqual(result["context_segments_discarded"],2)
        self.assertEqual(result["review_counts"]["merge_conflict"],1)
        self.assertIsNone(result["language_confidence"])

    def test_desktop_long_quality_projection_no_text_or_inference(self):
        from pathlib import Path
        import tempfile
        from unittest.mock import patch
        from cliplard.storage import database
        from cliplard.desktop_transcript_quality import report
        merged=MergedAudio("en",700000,(Segment(1000,2000,"Private synthetic text."),),2,3)
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            with database(root):
                pass
            request={"mode":"long_run","campaign_id":"a"*32,"record_id":"b"*32}
            with patch("cliplard.desktop_transcript_quality._merged_run_locked",return_value=({},{"merged":merged,"simulated":True,"journal_sha256":"c"*64})) as loader:
                result=report(root,json.dumps(request),clock=lambda:20)
                self.assertEqual(loader.call_count,1)
                self.assertEqual(loader.call_args.args[1:],("a"*32,"b"*32))
            self.assertEqual(result["journal_sha256"],"c"*64)
            self.assertTrue(result["simulated"])
            self.assertEqual(result["quality"]["merge_conflicts"],3)
            self.assertFalse(result["model_inference_performed"])
            self.assertNotIn("Private synthetic text.",json.dumps(result))
