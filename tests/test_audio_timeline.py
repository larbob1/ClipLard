import unittest
from unittest.mock import patch

from cliplard.audio_timeline import review_frames


class AudioTimelineTests(unittest.TestCase):
    def frame(self,pts,count=8000,**changes):
        return {"stream_index":2,"pts":pts,"nb_samples":count,
                "sample_rate":16000,"channels":1,**changes}

    def review(self,frames,**options):
        return review_frames(iter(frames),**{"stream_index":2,"sample_rate":16000,
            "channels":1,"time_base_num":1,"time_base_den":16000,
            "origin_ms":0,"duration_ms":1000,**options})

    def test_exact_coverage_and_fingerprint(self):
        frames=[self.frame(0),self.frame(8000)]
        report=self.review(frames)
        self.assertEqual(report["status"],"matched")
        self.assertEqual(report["covered_samples"],16000)
        self.assertEqual(report["checked_frames"],2)
        self.assertTrue(report["metadata_continuity_checked"])
        self.assertTrue(self.review(frames,expected_timeline_sha256=report["timeline_sha256"])["expected_timeline_matched"])
        changed=self.review([self.frame(0,4000),self.frame(4000,12000)],
                            expected_timeline_sha256=report["timeline_sha256"])
        self.assertEqual(changed["reason"],"timeline_fingerprint_changed")
        self.assertFalse(changed["expected_timeline_matched"])
        for flag in ("native_continuity_verified","av_sync_verified","runtime_verified",
                     "trusted_producer_verified","admission_allowed","cache_authorized",
                     "rendering_enabled","publishing_enabled"):
            self.assertIs(report[flag],False)

    def test_single_sample_gap_overlap_and_origin(self):
        for pts,reason in ((8001,"timestamp_gap"),(7999,"timestamp_overlap")):
            result=self.review([self.frame(0),self.frame(pts)])
            self.assertEqual(result["reason"],reason)
            self.assertEqual(result["covered_samples"],8000)
            self.assertIsNone(result["timeline_sha256"])
        self.assertEqual(self.review([self.frame(1),self.frame(8001)])["reason"],"origin_mismatch")
        result=self.review([self.frame(4000),self.frame(12000)],origin_ms=250)
        self.assertEqual(result["status"],"matched")
        self.assertFalse(result["av_sync_verified"])

    def test_short_excess_and_trailing_frames(self):
        for frames,reason in (([],"incomplete_sample_coverage"),
                ([self.frame(0)],"incomplete_sample_coverage"),
                ([self.frame(0),self.frame(8000,8001)],"excess_samples"),
                ([self.frame(0),self.frame(8000),self.frame(16000,1)],"excess_samples")):
            self.assertEqual(self.review(frames)["reason"],reason)

    def test_missing_and_invalid_frame_fields(self):
        for frame,reason in ((self.frame(None),"missing_timestamp"),
                (self.frame(True),"invalid_timestamp_or_sample_count"),
                (self.frame(0,False),"invalid_timestamp_or_sample_count"),
                (self.frame(0,0),"invalid_timestamp_or_sample_count"),
                (self.frame(0,sample_rate=48000),"frame_format_changed"),
                (self.frame(0,channels=True),"frame_format_changed"),
                (self.frame(0,stream_index=1),"frame_format_changed"),
                (self.frame(0,side_data="unreviewed"),"malformed_frame"),({},"malformed_frame")):
            with self.subTest(reason=reason):
                self.assertEqual(self.review([frame])["reason"],reason)

    def test_unsupported_grid_and_fractional_boundary_do_not_consume(self):
        def forbidden():
            raise AssertionError("must not consume frames")
            yield {}
        for options,reason in (({"time_base_den":1000},"coarse_or_incompatible_time_base"),
                ({"sample_rate":44100,"duration_ms":1},"fractional_sample_boundary"),
                ({"channels":2},"sample_format_unsupported"),
                ({"sample_rate":32000},"sample_format_unsupported")):
            result=self.review(forbidden(),**options)
            self.assertEqual((result["status"],result["reason"]),("unsupported",reason))

    def test_rational_grid_and_frame_budget(self):
        result=self.review([self.frame(0),self.frame(16000)],time_base_num=3,time_base_den=96000)
        self.assertEqual(result["status"],"matched")
        with patch("cliplard.audio_timeline.MAX_FRAMES",1):
            result=self.review([self.frame(0),self.frame(8000)])
        self.assertEqual((result["status"],result["reason"]),("incomplete","frame_budget_exceeded"))
        self.assertFalse(result["metadata_continuity_checked"])

    def test_invalid_selection(self):
        for options in ({"duration_ms":True},{"duration_ms":7200001},{"origin_ms":-1},
                        {"time_base_den":0},{"stream_index":32},{"expected_timeline_sha256":"bad"}):
            with self.subTest(options=options),self.assertRaises(ValueError):
                self.review([],**options)
