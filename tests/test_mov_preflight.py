from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from cliplard.mov_edit_review import preflight_mov,inspect_mov_edits
from test_mov_direct_layout import fixture
from test_mov_sample_tables import EXPECTATIONS
from test_mov_local_references import EXTERNAL


class MovPreflightTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path=Path(tmp.name).resolve()/"fixture.mov"

    def review(self,data):
        self.path.write_bytes(data)
        return preflight_mov(self.path,duration_ms=1000,confirmed=True)

    def test_derived_and_independent_expectation_digests_agree(self):
        report=self.review(fixture())
        self.assertEqual(report["status"],"matched",report["reason"])
        self.assertTrue(report["container_preflight_checked"])
        self.assertEqual(report["derived_sample_expectations"],EXPECTATIONS)
        final=inspect_mov_edits(self.path,duration_ms=1000,confirmed=True,
            sample_expectations=EXPECTATIONS,check_local_references=True,check_chunk_layout=True,
            expected_edit_sha256=report["edit_sha256"],
            expected_sample_sha256=report["sample_timing_sha256"],
            expected_layout_sha256=report["chunk_layout_sha256"])
        self.assertEqual(final["status"],"matched")
        self.assertTrue(final["expected_layout_matched"])
        self.assertFalse(final["container_preflight_checked"])
        for flag in ("native_continuity_verified","media_bytes_verified",
                     "data_references_verified","admission_allowed"):
            self.assertIs(report[flag],False)

    def test_invalid_references_layout_and_timing_fail_closed(self):
        for data,reason in ((fixture(dref=EXTERNAL),"local_reference_external_or_unreviewed_data_reference"),
                (fixture(audio_offset=57),"chunk_layout_cross_track_chunk_overlap"),
                (fixture(video_runs=((24,512),)),"stts_incomplete_sample_coverage"),
                (fixture(video_runs=((1,511),(24,512))),"preflight_sample_grid_unsupported"),
                (fixture(video_runs=((25,0),)),"preflight_sample_grid_unsupported"),
                (fixture(video_runs=((25,1),)),"preflight_video_rate_unsupported"),
                (fixture(video_runs=((1,512),(24,511))),"stts_sample_duration_differs")):
            with self.subTest(reason=reason):
                report=self.review(data)
                self.assertEqual(report["reason"],reason)
                self.assertFalse(report["container_preflight_checked"])
                self.assertIsNone(report["derived_sample_expectations"])

    def test_preflight_requires_full_checks_and_explicit_confirmation(self):
        self.path.write_bytes(fixture())
        with self.assertRaises(ValueError):
            preflight_mov(self.path,duration_ms=1000)
        with self.assertRaises(ValueError):
            inspect_mov_edits(self.path,duration_ms=1000,confirmed=True,derive_sample_expectations=True)
        with self.assertRaises(ValueError):
            inspect_mov_edits(self.path,duration_ms=1000,confirmed=True,
                derive_sample_expectations=True,sample_expectations=EXPECTATIONS,
                check_local_references=True,check_chunk_layout=True)

    def test_video_count_budget_before_layout(self):
        with patch("cliplard.mov_edit_review.MAX_VIDEO_FRAMES",24):
            result=self.review(fixture())
        self.assertEqual(result["reason"],"preflight_sample_count_budget")
        self.assertFalse(result["container_preflight_checked"])
