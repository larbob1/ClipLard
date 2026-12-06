import unittest
from unittest.mock import patch

from cliplard.video_timeline import review_video_frames


class VideoTimelineTests(unittest.TestCase):
    def frame(self,pts,duration=512,**changes):
        return {"stream_index":0,"pts":pts,"duration":duration,"pict_type":"I" if pts==0 else "P",
                "interlaced_frame":0,"repeat_pict":0,**changes}

    def frames(self):
        return [self.frame(i*512) for i in range(25)]

    def review(self,frames,**options):
        return review_video_frames(iter(frames),**{"stream_index":0,"time_base_num":1,
            "time_base_den":12800,"rate_num":25,"rate_den":1,"duration_ms":1000,**options})

    def test_exact_cadence_and_digest(self):
        report=self.review(self.frames())
        self.assertEqual(report["status"],"matched")
        self.assertEqual((report["checked_frames"],report["expected_frames"]), (25,25))
        self.assertEqual(report["covered_ticks"],12800)
        self.assertEqual(report["frame_period_ticks"],512)
        self.assertTrue(report["metadata_continuity_checked"])
        digest=report["timeline_sha256"]
        self.assertTrue(self.review(self.frames(),expected_timeline_sha256=digest)["expected_timeline_matched"])
        frames=self.frames()
        frames[4]["pict_type"]="I"
        self.assertEqual(self.review(frames,expected_timeline_sha256=digest)["reason"],"timeline_fingerprint_changed")
        for flag in ("native_continuity_verified","av_sync_verified","runtime_verified",
                     "trusted_producer_verified","admission_allowed","cache_authorized",
                     "rendering_enabled","publishing_enabled"):
            self.assertIs(report[flag],False)

    def test_gap_overlap_duplicate_and_out_of_order(self):
        for pts,reason in ((1025,"timestamp_gap"),(1023,"timestamp_overlap"),
                           (512,"duplicate_timestamp"),(511,"out_of_order_timestamp")):
            frames=self.frames()
            frames[2]["pts"]=pts
            result=self.review(frames)
            self.assertEqual(result["reason"],reason)
            self.assertEqual(result["checked_frames"],2)
            self.assertIsNone(result["timeline_sha256"])
        self.assertEqual(self.review([self.frame(1)])["reason"],"origin_mismatch")

    def test_missing_frame_short_excess_and_duration(self):
        frames=self.frames()
        self.assertEqual(self.review(frames[:4]+frames[5:])["reason"],"timestamp_gap")
        self.assertEqual(self.review(frames[:-1])["reason"],"incomplete_frame_coverage")
        self.assertEqual(self.review([])["reason"],"incomplete_frame_coverage")
        self.assertEqual(self.review(frames+[self.frame(12800)])["reason"],"excess_frame_coverage")
        for duration in (511,513):
            frames=self.frames()
            frames[0]["duration"]=duration
            self.assertEqual(self.review(frames)["reason"],"frame_duration_differs")

    def test_malformed_and_unsupported_presentation(self):
        for changes,reason in (({"pts":None},"missing_timestamp_or_duration"),
                ({"duration":None},"missing_timestamp_or_duration"),
                ({"pts":True},"invalid_timestamp_or_duration"),
                ({"duration":0},"invalid_timestamp_or_duration"),
                ({"stream_index":True},"selected_stream_changed"),
                ({"pict_type":"B"},"frame_presentation_unsupported"),
                ({"interlaced_frame":1},"frame_presentation_unsupported"),
                ({"repeat_pict":1},"frame_presentation_unsupported"),
                ({"repeat_pict":False},"frame_presentation_unsupported"),
                ({"side_data_list":[]},"malformed_frame")):
            with self.subTest(reason=reason):
                frame={**self.frame(0),**changes}
                self.assertEqual(self.review([frame])["reason"],reason)

    def test_fractional_cadence_without_rounding(self):
        frames=(self.frame(i*1001,1001) for i in range(30))
        report=self.review(frames,time_base_den=30000,rate_num=30000,rate_den=1001,duration_ms=1001)
        self.assertEqual(report["status"],"matched")
        self.assertEqual(report["covered_ticks"],30030)
        self.assertEqual(report["expected_frames"],30)

    def test_unsupported_grid_and_frame_budget_before_consumption(self):
        def forbidden():
            raise AssertionError("unsupported selection consumed frames")
            yield {}
        for options,reason in (({"rate_num":121},"frame_rate_unsupported"),
                ({"time_base_den":1001},"inexact_frame_grid_or_endpoint"),
                ({"duration_ms":999},"inexact_frame_grid_or_endpoint"),
                ({"time_base_den":120,"rate_num":120,"duration_ms":7200000},"frame_budget_exceeded")):
            self.assertEqual(self.review(forbidden(),**options)["reason"],reason)
        with patch("cliplard.video_timeline.MAX_FRAMES",25):
            result=self.review(self.frames()+[self.frame(12800)])
        self.assertEqual((result["status"],result["reason"]),("incomplete","frame_budget_exceeded"))

    def test_invalid_selection_and_iterator_failure(self):
        for options in ({"rate_num":True},{"rate_den":0},{"stream_index":32},
                {"duration_ms":7200001},{"expected_timeline_sha256":"bad"}):
            with self.subTest(options=options),self.assertRaises(ValueError):
                self.review([],**options)
        def failed():
            yield from self.frames()
            raise ValueError("producer failed after apparent coverage")
        with self.assertRaisesRegex(ValueError,"producer failed"):
            self.review(failed())
