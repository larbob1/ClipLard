import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from cliplard.av_timeline import review_av_headers
from cliplard.audio_timeline_stream import review_stream
from cliplard.video_timeline_stream import review_stream as review_video
from cliplard.source_timeline_review import review_source_timeline
from cliplard.transcription_runtime_review import _fingerprint


class SourceTimelineReviewTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root=Path(tmp.name).resolve()
        self.media=root/"fixture.mov"
        self.media.write_bytes(b"synthetic fixture")
        self.tool=root/"ffprobe.exe"
        self.tool.write_bytes(b"synthetic tool")
        self.identity={"source_sha256":hashlib.sha256(self.media.read_bytes()).hexdigest(),
                       "source_size_bytes":self.media.stat().st_size}
        self.tool_identity=_fingerprint(self.tool)
        self.headers={"streams":[{"index":0,"codec_name":"mpeg4","codec_type":"video",
            "time_base":"1/12800","start_pts":0,"duration_ts":12800,"disposition":{"attached_pic":0}},
            {"index":1,"codec_name":"pcm_s16le","codec_type":"audio","sample_rate":"16000","channels":1,
            "time_base":"1/16000","start_pts":0,"duration_ts":16000,"disposition":{"attached_pic":0}}],
            "format":{"start_time":"0.000000","duration":"1.000000"}}

    def header(self,*args,**kwargs):
        return {**review_av_headers(json.dumps(self.headers).encode(),duration_ms=kwargs["duration_ms"],
            expected_header_sha256=kwargs.get("expected_header_sha256")),"probe_executable":self.tool_identity}

    def frames(self,*args,**kwargs):
        selection={"stream_index":kwargs["stream_index"],"sample_rate":16000,"channels":1,
            "time_base_num":1,"time_base_den":16000,"origin_ms":kwargs["origin_ms"],
            "duration_ms":kwargs["duration_ms"]}
        chunks=(f"frame|media_type=audio|stream_index=1|pts={pts}|sample_fmt=s16|nb_samples=8000|channels=1\n".encode()
                for pts in (0,8000))
        return {**review_stream(chunks,selection),"probe_executable":self.tool_identity}

    def video(self,*args,**kwargs):
        selection={"stream_index":kwargs["stream_index"],"time_base_num":1,"time_base_den":12800,
                   "rate_num":25,"rate_den":1,"duration_ms":kwargs["duration_ms"]}
        rows=(f"frame|media_type=video|stream_index=0|pts={i*512}|duration=512|pict_type=I|interlaced_frame=0|repeat_pict=0\n".encode()
              for i in range(25))
        return {**review_video(rows,selection),"probe_executable":self.tool_identity}

    def review(self,**kwargs):
        with patch("cliplard.source_timeline_review.probe_video_stream",side_effect=kwargs.pop("video_effect",self.video)):
            return review_source_timeline(self.tool,self.media,**{"source_identity":self.identity,
                "duration_ms":1000,"confirmed":True,**kwargs})

    def test_composed_match_and_expected_digest(self):
        with patch("cliplard.source_timeline_review.probe_av_headers",side_effect=self.header) as headers,patch(
                "cliplard.source_timeline_review.probe_stream",side_effect=self.frames) as frames:
            result=self.review()
            self.assertEqual(result["status"],"matched")
            self.assertEqual(headers.call_count,2)
            self.assertEqual(frames.call_count,1)
            self.assertEqual(headers.call_args.kwargs["expected_header_sha256"],result["header_sha256"])
            self.assertTrue(result["source_boundaries_matched"])
            self.assertTrue(result["audio_metadata_continuity_checked"])
            self.assertTrue(result["video_metadata_continuity_checked"])
            self.assertEqual(result["schema_version"],2)
            self.assertIsNotNone(result["video_timeline_sha256"])
            self.assertTrue(self.review(expected_review_sha256=result["review_sha256"])["expected_review_matched"])
            self.assertEqual(self.review(expected_review_sha256="f"*64)["reason"],"review_fingerprint_changed")
            for flag in ("native_continuity_verified","av_sync_verified","runtime_verified",
                         "trusted_producer_verified","admission_allowed","cache_authorized",
                         "rendering_enabled","publishing_enabled"):
                self.assertIs(result[flag],False)

    def test_unsupported_headers_never_scan_frames(self):
        self.headers["streams"][1]["start_pts"]=1
        with patch("cliplard.source_timeline_review.probe_av_headers",side_effect=self.header),patch(
                "cliplard.source_timeline_review.probe_stream",side_effect=AssertionError("no frame scan")):
            result=self.review()
        self.assertEqual(result["reason"],"av_header_audio_starts_late")
        self.assertIsNone(result["review_sha256"])

    def test_header_change_and_frame_selection_mismatch(self):
        def drift(*args,**kwargs):
            report=self.video(*args,**kwargs)
            self.headers["streams"][0].update(time_base="1/25600",duration_ts=25600)
            return report
        with patch("cliplard.source_timeline_review.probe_av_headers",side_effect=self.header),patch(
                "cliplard.source_timeline_review.probe_stream",side_effect=self.frames):
            result=self.review(video_effect=drift)
        self.assertEqual(result["reason"],"av_header_changed")
        self.assertIsNone(result["review_sha256"])
        def wrong(*args,**kwargs):
            report=self.frames(*args,**kwargs)
            report["timeline"]["sample_rate"]=48000
            return report
        with patch("cliplard.source_timeline_review.probe_av_headers",side_effect=self.header),patch(
                "cliplard.source_timeline_review.probe_stream",side_effect=wrong):
            result=self.review()
        self.assertEqual(result["reason"],"audio_header_selection_changed")

    def test_source_and_executable_drift_fail_closed(self):
        for drift in ("source","tool"):
            with self.subTest(drift=drift):
                def changed(*args,**kwargs):
                    report=self.frames(*args,**kwargs)
                    if drift=="source":
                        self.media.write_bytes(b"Synthetic fixture")
                    else:
                        self.tool.write_bytes(b"Synthetic tool")
                    return report
                with patch("cliplard.source_timeline_review.probe_av_headers",side_effect=self.header),patch(
                        "cliplard.source_timeline_review.probe_stream",side_effect=changed):
                    with self.assertRaisesRegex(ValueError,"changed"):
                        self.review()
                self.media.write_bytes(b"synthetic fixture")
                self.tool.write_bytes(b"synthetic tool")

    def test_cancellation_and_invalid_identity_prevent_match(self):
        with patch("cliplard.source_timeline_review.probe_av_headers",side_effect=AssertionError("no header")):
            with self.assertRaisesRegex(ValueError,"cancelled"):
                self.review(cancelled=lambda:True)
            with self.assertRaises(ValueError):
                self.review(source_identity={**self.identity,"source_sha256":"f"*64})
        cancelled=False
        def stop(*args,**kwargs):
            nonlocal cancelled
            report=self.frames(*args,**kwargs)
            cancelled=True
            return report
        with patch("cliplard.source_timeline_review.probe_av_headers",side_effect=self.header),patch(
                "cliplard.source_timeline_review.probe_stream",side_effect=stop):
            with self.assertRaisesRegex(ValueError,"cancelled"):
                self.review(cancelled=lambda:cancelled)

    def test_incomplete_audio_review_never_yields_combined_digest(self):
        with patch("cliplard.source_timeline_review.probe_av_headers",side_effect=self.header),patch(
                "cliplard.source_timeline_review.probe_stream",return_value={"status":"incomplete",
                    "reason":"frame_budget_exceeded","probe_executable":self.tool_identity}):
            result=self.review()
        self.assertEqual(result["status"],"incomplete")
        self.assertEqual(result["reason"],"audio_timeline_frame_budget_exceeded")
        self.assertIsNone(result["review_sha256"])
        self.assertFalse(result["audio_metadata_continuity_checked"])


    def test_video_failure_and_selection_mismatch_prevent_combined_digest(self):
        def unsupported(*args,**kwargs):
            return {"status":"unsupported","reason":"frame_presentation_unsupported",
                    "probe_executable":self.tool_identity}
        def wrong(*args,**kwargs):
            result=self.video(*args,**kwargs)
            result["timeline"]["time_base_den"]=25600
            return result
        with patch("cliplard.source_timeline_review.probe_av_headers",side_effect=self.header),patch(
                "cliplard.source_timeline_review.probe_stream",side_effect=self.frames):
            for effect,reason in ((unsupported,"video_timeline_frame_presentation_unsupported"),
                                  (wrong,"video_header_selection_changed")):
                report=self.review(video_effect=effect)
                self.assertEqual(report["reason"],reason)
                self.assertIsNone(report["review_sha256"])
                self.assertFalse(report["video_metadata_continuity_checked"])

    def test_combined_digest_changes_with_video_frame_metadata(self):
        def changed(*args,**kwargs):
            result=self.video(*args,**kwargs)
            result["timeline"]["timeline_sha256"]="f"*64
            return result
        with patch("cliplard.source_timeline_review.probe_av_headers",side_effect=self.header),patch(
                "cliplard.source_timeline_review.probe_stream",side_effect=self.frames):
            baseline=self.review()
            report=self.review(video_effect=changed,expected_review_sha256=baseline["review_sha256"])
            self.assertEqual(report["reason"],"review_fingerprint_changed")
            self.assertNotEqual(report["review_sha256"],baseline["review_sha256"])
