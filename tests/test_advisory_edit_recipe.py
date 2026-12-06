"""Canonical advisory recipe contract tests, no database writes."""
import unittest

from cliplard.advisory_edit_recipe import build,decode,encode,match_report,replay_options
from cliplard.long_transcription import _encode,_hash


class AdvisoryEditRecipeTests(unittest.TestCase):
    def setUp(self):
        self.report={"schema_version":1,"kind":"advisory-caption-trim-v1",
            "campaign_id":"a"*32,"run_id":"b"*32,"review_sha256":"c"*64,
            "proposal_sha256":"d"*64,"lineage_sha256":"e"*64,"compatibility_sha256":"f"*64,
            "source_audio_ms":603000,"proposal_source_start_ms":600000,"proposal_source_end_ms":603000,
            "trim_start_ms":1000,"trim_end_ms":3000,"mode":"emphasis",
            "read_only":True,"advisory_only":True,"caption_timing_checked":True,
            **{key:False for key in ("runtime_verified","media_duration_verified","editing_authorized",
                "caption_export_authorized","candidate_creation_authorized","rendering_enabled","publishing_enabled")}}
        self.settings={"min_ms":1000,"target_ms":3000,"max_ms":4000,"limit":5}
        self.payload,self.digest=build(self.report,**self.settings)
        self.recipe=decode(self.payload,self.digest)

    def test_canonical_roundtrip_and_replay(self):
        self.assertEqual(encode(self.recipe),(self.payload,self.digest))
        self.assertEqual(replay_options(self.recipe),{
            "expected_review_sha256":"c"*64,"proposal_sha256":"d"*64,"expected_lineage_sha256":"e"*64,
            "expected_compatibility_sha256":"f"*64,**self.settings,"trim_start_ms":1000,
            "trim_end_ms":3000,"mode":"emphasis","keywords":()})
        self.assertFalse(match_report(self.recipe,self.report))
        exact={**self.report,"expected_compatibility_matched":True}
        self.assertTrue(match_report(self.recipe,exact))
        for k in ("campaign_id","run_id","review_sha256","proposal_sha256","lineage_sha256","compatibility_sha256",
                  "source_audio_ms","proposal_source_start_ms","proposal_source_end_ms","trim_start_ms","trim_end_ms","mode"):
            with self.subTest(key=k):
                self.assertFalse(match_report(self.recipe,{**exact,k:None}))
        self.assertNotIn("keywords",self.payload)
        self.assertNotIn("text",self.payload)

    def test_reject_invalid_and_noncanonical(self):
        for change in ({"schema_version":True},{"kind":"production"},{"campaign_id":"bad"},{"lineage_sha256":"A"*64},
                       {"limit":0},{"min_ms":True},{"target_ms":900},{"max_ms":2000},{"source_audio_ms":7200001},
                       {"proposal_source_start_ms":0},{"trim_start_ms":True},{"trim_end_ms":3001},{"mode":"bad"},
                       {"keywords":["private"]},{"text":"private"}):
            with self.subTest(change=change),self.assertRaises(ValueError):
                encode({**self.recipe,**change})
        for raw in (" "+self.payload,self.payload[:-1]+',"schema_version":1}',"[]" ,"x"*4097):
            with self.subTest(raw=raw[:20]),self.assertRaises(ValueError):
                decode(raw,_hash(raw))
        with self.assertRaises(ValueError):
            decode(self.payload,"0"*64)
        for keywords in (("private",),[],None):
            with self.assertRaises(ValueError):
                build(self.report,**self.settings,keywords=keywords)
        with self.assertRaises(ValueError):
            build({**self.report,"rendering_enabled":True},**self.settings)
