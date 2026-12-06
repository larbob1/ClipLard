import hashlib
import json
from pathlib import Path
import tempfile
import shutil
import unittest
from unittest.mock import patch

from cliplard.av_timeline import review_av_headers
from cliplard.audio_timeline_stream import review_stream
from cliplard.video_timeline_stream import review_stream as review_video
from cliplard.source_timeline_review import review_source_timeline
from cliplard.transcription_runtime_review import _fingerprint
from cliplard.mov_edit_review import inspect_mov_edits,preflight_mov
from cliplard.media_tools import _run
from test_mov_edit_review import edit,box
from test_mov_sample_tables import EXPECTATIONS
from test_mov_direct_layout import fixture
from test_mov_local_references import EXTERNAL
from test_mov_sample_timing import payload


class SourceTimelineReviewTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root=Path(tmp.name).resolve()
        self.media=root/"fixture.mov"
        self.original=fixture(audio_edit=edit([(1000,0,1,0)]))
        self.media.write_bytes(self.original)
        self.tool=root/"ffprobe.exe"
        self.tool.write_bytes(b"synthetic tool")
        self.identity={"source_sha256":hashlib.sha256(self.media.read_bytes()).hexdigest(),
                       "source_size_bytes":self.media.stat().st_size}
        self.tool_identity=_fingerprint(self.tool)
        self.headers={"streams":[{"index":0,"id":"0x1","codec_name":"mpeg4","codec_type":"video",
            "time_base":"1/12800","start_pts":0,"duration_ts":12800,"disposition":{"attached_pic":0}},
            {"index":1,"id":"0x2","codec_name":"pcm_s16le","codec_type":"audio","sample_rate":"16000","channels":1,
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
            self.assertEqual(result["schema_version"],6)
            self.assertTrue(result["container_preflight_checked"])
            self.assertTrue(result["preflight_reconciled"])
            self.assertTrue(result["direct_local_references_checked"])
            self.assertTrue(result["chunk_layout_checked"])
            self.assertTrue(result["cross_track_layout_checked"])
            self.assertFalse(result["media_bytes_verified"])
            self.assertFalse(result["data_references_verified"])
            self.assertTrue(result["sample_timing_checked"])
            self.assertEqual(result["sample_timing_sha256"],inspect_mov_edits(
                self.media,duration_ms=1000,confirmed=True,
                sample_expectations=EXPECTATIONS,check_local_references=True,
                check_chunk_layout=True)["sample_timing_sha256"])
            self.assertEqual(result["chunk_layout_sha256"],inspect_mov_edits(
                self.media,duration_ms=1000,confirmed=True,sample_expectations=EXPECTATIONS,
                check_local_references=True,check_chunk_layout=True)["chunk_layout_sha256"])
            self.assertTrue(result["direct_edits_checked"])
            self.assertFalse(result["container_timing_verified"])
            self.assertEqual(result["edit_sha256"],inspect_mov_edits(
                self.media,duration_ms=1000,confirmed=True)["edit_sha256"])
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
        self.headers["streams"][0].update(time_base="1/12800",duration_ts=12800)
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
                        self.media.write_bytes(self.original[:-1]+bytes([self.original[-1]^1]))
                    else:
                        self.tool.write_bytes(b"Synthetic tool")
                    return report
                with patch("cliplard.source_timeline_review.probe_av_headers",side_effect=self.header),patch(
                        "cliplard.source_timeline_review.probe_stream",side_effect=changed):
                    with self.assertRaisesRegex(ValueError,"changed"):
                        self.review()
                self.media.write_bytes(self.original)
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


    def set_fixture(self,data):
        self.media.write_bytes(data)
        self.identity={"source_sha256":hashlib.sha256(data).hexdigest(),"source_size_bytes":len(data)}

    def test_unsupported_edits_stop_before_native_probes(self):
        self.set_fixture(fixture(audio_edit=edit([(200,-1,1,0),(800,0,1,0)])))
        with patch("cliplard.source_timeline_review.probe_av_headers",side_effect=AssertionError("no header")):
            report=self.review(video_effect=AssertionError("no video"))
        self.assertEqual(report["reason"],"mov_preflight_multiple_or_empty_edits")
        self.assertIsNone(report["review_sha256"])
        self.assertFalse(report["direct_edits_checked"])

    def test_direct_media_grid_mismatch_stops_before_frame_scan(self):
        self.headers["streams"][0].update(time_base="1/25600",duration_ts=25600)
        with patch("cliplard.source_timeline_review.probe_av_headers",side_effect=self.header),patch(
                "cliplard.source_timeline_review.probe_stream",side_effect=AssertionError("no frame scan")):
            report=self.review()
        self.assertEqual(report["reason"],"mov_header_media_grid_changed")
        self.assertIsNone(report["review_sha256"])

    def test_edit_recheck_and_combined_digest(self):
        with patch("cliplard.source_timeline_review.probe_av_headers",side_effect=self.header),patch(
                "cliplard.source_timeline_review.probe_stream",side_effect=self.frames):
            baseline=self.review()
            first=preflight_mov(self.media,duration_ms=1000,confirmed=True)
            changed={**first,"status":"mismatch","reason":"edit_fingerprint_changed"}
            with patch("cliplard.source_timeline_review.inspect_mov_edits",side_effect=(first,changed)) as inspect:
                result=self.review()
                self.assertEqual(inspect.call_args.kwargs["expected_edit_sha256"],first["edit_sha256"])
            self.assertEqual(result["reason"],"mov_edits_changed")
            self.assertIsNone(result["review_sha256"])
            self.set_fixture(fixture())
            updated=self.review(expected_review_sha256=baseline["review_sha256"])
            self.assertEqual(updated["reason"],"review_fingerprint_changed")
            self.assertNotEqual(updated["edit_sha256"],baseline["edit_sha256"])

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"),"Native media tools unavailable")
    def test_native_composed_aligned_and_delayed_mov(self):
        ffmpeg=str(Path(shutil.which("ffmpeg")).absolute())
        ffprobe=Path(shutil.which("ffprobe")).absolute()
        for name,offset,duration in (("aligned","0","1"),("delayed","0.2","0.8")):
            media=self.media.parent/(name+".mov")
            _run([ffmpeg,"-v","error","-nostdin","-f","lavfi","-i","color=c=black:s=32x32:r=25:d=1",
                "-itsoffset",offset,"-f","lavfi","-i","anullsrc=r=16000:cl=mono:d="+duration,
                "-map","0:v:0","-map","1:a:0","-c:v","mpeg4","-bf","0","-c:a","pcm_s16le",
                "-f","mov","-n",str(media)],30,0)
            data=media.read_bytes()
            identity={"source_sha256":hashlib.sha256(data).hexdigest(),"source_size_bytes":len(data)}
            report=review_source_timeline(ffprobe,media,source_identity=identity,duration_ms=1000,confirmed=True)
            if name=="aligned":
                self.assertEqual(report["status"],"matched",report["reason"])
                self.assertTrue(report["direct_edits_checked"])
                self.assertTrue(report["audio_metadata_continuity_checked"])
                self.assertTrue(report["video_metadata_continuity_checked"])
                self.assertTrue(report["sample_timing_checked"])
                self.assertTrue(report["chunk_layout_checked"])
                self.assertTrue(report["direct_local_references_checked"])
                self.assertTrue(report["cross_track_layout_checked"])
                self.assertTrue(report["preflight_reconciled"])
            else:
                self.assertEqual(report["reason"],"mov_preflight_multiple_or_empty_edits")
                self.assertIsNone(report["review_sha256"])
            self.assertFalse(report["av_sync_verified"])
            self.assertFalse(report["admission_allowed"])


    def test_native_track_id_mismatch_precedes_frame_scan(self):
        self.headers["streams"][0]["id"]="0x2"
        self.headers["streams"][1]["id"]="0x1"
        with patch("cliplard.source_timeline_review.probe_av_headers",side_effect=self.header),patch(
                "cliplard.source_timeline_review.probe_stream",side_effect=AssertionError("no frame scan")):
            report=self.review()
        self.assertEqual(report["reason"],"mov_native_track_id_changed")
        self.assertIsNone(report["review_sha256"])


    def test_native_metadata_counts_reconcile_with_direct_tables(self):
        with patch("cliplard.source_timeline_review.probe_av_headers",side_effect=self.header),patch(
                "cliplard.source_timeline_review.probe_stream",side_effect=self.frames),patch(
                "cliplard.source_timeline_review.inspect_mov_edits",wraps=inspect_mov_edits) as inspect:
            report=self.review()
            self.assertEqual(report["status"],"matched")
            self.assertEqual(inspect.call_args.kwargs["sample_expectations"],EXPECTATIONS)
            self.assertIs(inspect.call_args.kwargs["check_local_references"],True)
            self.assertIs(inspect.call_args.kwargs["check_chunk_layout"],True)
            self.assertEqual(inspect.call_count,2)
            self.assertIs(inspect.call_args_list[0].kwargs["derive_sample_expectations"],True)
            self.assertEqual(inspect.call_args.kwargs["expected_sample_sha256"],report["sample_timing_sha256"])
            self.assertEqual(inspect.call_args.kwargs["expected_layout_sha256"],report["chunk_layout_sha256"])

    def test_sample_table_mismatch_or_offsets_prevent_combined_match(self):
        for data,reason in ((fixture(video_count=24),"stsz_sample_count_differs"),
                (fixture(video_runs=((24,512),)),"stts_incomplete_sample_coverage"),
                (fixture(extra=box(b"ctts",payload((25,0)))),"composition_offsets_unsupported")):
            self.set_fixture(data)
            with patch("cliplard.source_timeline_review.probe_av_headers",side_effect=AssertionError("no native header")),patch(
                    "cliplard.source_timeline_review.probe_stream",side_effect=AssertionError("no native audio")):
                result=self.review(video_effect=AssertionError("no native video"))
            self.assertEqual(result["reason"],"mov_preflight_"+reason)
            self.assertIsNone(result["review_sha256"])
            self.assertFalse(result["sample_timing_checked"])

    def test_sample_evidence_missing_or_changed_fails_closed(self):
        first=preflight_mov(self.media,duration_ms=1000,confirmed=True)
        complete=inspect_mov_edits(self.media,duration_ms=1000,confirmed=True,
            expected_edit_sha256=first["edit_sha256"],sample_expectations=EXPECTATIONS,
                expected_sample_sha256=first["sample_timing_sha256"],
                expected_layout_sha256=first["chunk_layout_sha256"],
                check_local_references=True,check_chunk_layout=True)
        wrong={**complete,"sample_tracks":[{**complete["sample_tracks"][0],"track_id":2},
                                        complete["sample_tracks"][1]]}
        for last,reason in (({**complete,"sample_timing_checked":False},"sample_timing_evidence_missing"),
                            (wrong,"sample_timing_evidence_changed")):
            with patch("cliplard.source_timeline_review.probe_av_headers",side_effect=self.header),patch(
                    "cliplard.source_timeline_review.probe_stream",side_effect=self.frames),patch(
                    "cliplard.source_timeline_review.inspect_mov_edits",side_effect=(first,last)):
                report=self.review()
            self.assertEqual(report["reason"],reason)
            self.assertIsNone(report["review_sha256"])

    def test_preflight_pins_reject_changed_sample_timing(self):
        with patch("cliplard.source_timeline_review.probe_av_headers",side_effect=self.header),patch(
                "cliplard.source_timeline_review.probe_stream",side_effect=self.frames):
            baseline=self.review()
            first=preflight_mov(self.media,duration_ms=1000,confirmed=True)
            complete=inspect_mov_edits(self.media,duration_ms=1000,confirmed=True,
                expected_edit_sha256=first["edit_sha256"],sample_expectations=EXPECTATIONS,
                expected_sample_sha256=first["sample_timing_sha256"],
                expected_layout_sha256=first["chunk_layout_sha256"],
                check_local_references=True,check_chunk_layout=True)
            with patch("cliplard.source_timeline_review.inspect_mov_edits",side_effect=(
                    first,{**complete,"sample_timing_sha256":"f"*64})):
                changed=self.review(expected_review_sha256=baseline["review_sha256"])
            self.assertEqual(changed["reason"],"preflight_fingerprint_changed")
            self.assertIsNone(changed["review_sha256"])
            self.assertFalse(changed["preflight_reconciled"])


    def test_actual_reference_and_chunk_failures_prevent_match(self):
        for data,reason in ((fixture(dref=EXTERNAL),"local_reference_external_or_unreviewed_data_reference"),
            (fixture(audio_offset=57),"chunk_layout_cross_track_chunk_overlap"),
            (fixture(audio_offset=59),"chunk_layout_audio_chunk_outside_media_data")):
            self.set_fixture(data)
            with patch("cliplard.source_timeline_review.probe_av_headers",side_effect=AssertionError("no native header")),patch(
                    "cliplard.source_timeline_review.probe_stream",side_effect=AssertionError("no native audio")):
                report=self.review(video_effect=AssertionError("no native video"))
            self.assertEqual(report["reason"],"mov_preflight_"+reason)
            self.assertIsNone(report["review_sha256"])
            self.assertFalse(report["chunk_layout_checked"])

    def test_missing_or_inconsistent_layout_evidence(self):
        first=preflight_mov(self.media,duration_ms=1000,confirmed=True)
        complete=inspect_mov_edits(self.media,duration_ms=1000,confirmed=True,
            expected_edit_sha256=first["edit_sha256"],sample_expectations=EXPECTATIONS,
                expected_sample_sha256=first["sample_timing_sha256"],
                expected_layout_sha256=first["chunk_layout_sha256"],
            check_local_references=True,check_chunk_layout=True)
        video,audio=complete["layout_tracks"]
        cases=(
            ({"direct_local_references_checked":False},"local_reference_evidence_missing"),
            ({"cross_track_layout_checked":False},"chunk_layout_evidence_missing"),
            ({"layout_tracks":[{**video,"track_id":2},audio]},"chunk_layout_evidence_changed"),
            ({"layout_tracks":[video,{**audio,"covered_bytes":31999}]},"chunk_layout_byte_coverage_changed"),
            ({"layout_tracks":[{**video,"checked_chunks":26},audio]},"chunk_layout_evidence_changed"))
        for changes,reason in cases:
            with patch("cliplard.source_timeline_review.probe_av_headers",side_effect=self.header),patch(
                    "cliplard.source_timeline_review.probe_stream",side_effect=self.frames),patch(
                    "cliplard.source_timeline_review.inspect_mov_edits",side_effect=(first,{**complete,**changes})):
                result=self.review()
            self.assertEqual(result["reason"],reason)
            self.assertIsNone(result["review_sha256"])

    def test_preflight_pins_reject_changed_layout(self):
        with patch("cliplard.source_timeline_review.probe_av_headers",side_effect=self.header),patch(
                "cliplard.source_timeline_review.probe_stream",side_effect=self.frames):
            baseline=self.review()
            first=preflight_mov(self.media,duration_ms=1000,confirmed=True)
            complete=inspect_mov_edits(self.media,duration_ms=1000,confirmed=True,
                expected_edit_sha256=first["edit_sha256"],sample_expectations=EXPECTATIONS,
                expected_sample_sha256=first["sample_timing_sha256"],
                expected_layout_sha256=first["chunk_layout_sha256"],
                check_local_references=True,check_chunk_layout=True)
            with patch("cliplard.source_timeline_review.inspect_mov_edits",side_effect=(
                    first,{**complete,"chunk_layout_sha256":"f"*64})):
                changed=self.review(expected_review_sha256=baseline["review_sha256"])
            self.assertEqual(changed["reason"],"preflight_fingerprint_changed")
            self.assertIsNone(changed["review_sha256"])
            self.assertFalse(changed["preflight_reconciled"])


    def test_preflight_precedes_every_native_call(self):
        events=[]
        def inspect(*args,**kwargs):
            events.append("preflight" if kwargs.get("derive_sample_expectations") else "final")
            return inspect_mov_edits(*args,**kwargs)
        def header(*args,**kwargs):
            events.append("header")
            return self.header(*args,**kwargs)
        def audio(*args,**kwargs):
            events.append("audio")
            return self.frames(*args,**kwargs)
        def video(*args,**kwargs):
            events.append("video")
            return self.video(*args,**kwargs)
        with patch("cliplard.source_timeline_review.inspect_mov_edits",side_effect=inspect),patch(
                "cliplard.source_timeline_review.probe_av_headers",side_effect=header),patch(
                "cliplard.source_timeline_review.probe_stream",side_effect=audio):
            report=self.review(video_effect=video)
        self.assertEqual(report["status"],"matched",report["reason"])
        self.assertEqual(events,["preflight","header","audio","video","header","final"])

    def test_independent_video_count_disagreement_blocks_final_review(self):
        def alternate(*args,**kwargs):
            result=self.video(*args,**kwargs)
            result["timeline"].update(checked_frames=50,expected_frames=50,frame_period_ticks=256)
            return result
        with patch("cliplard.source_timeline_review.probe_av_headers",side_effect=self.header),patch(
                "cliplard.source_timeline_review.probe_stream",side_effect=self.frames),patch(
                "cliplard.source_timeline_review.inspect_mov_edits",wraps=inspect_mov_edits) as inspect:
            report=self.review(video_effect=alternate)
        self.assertEqual(report["reason"],"preflight_native_coverage_changed")
        self.assertEqual(inspect.call_count,1)
        self.assertTrue(report["container_preflight_checked"])
        self.assertFalse(report["preflight_reconciled"])
        self.assertIsNone(report["review_sha256"])

    def test_incomplete_preflight_evidence_never_launches_native_probe(self):
        first=preflight_mov(self.media,duration_ms=1000,confirmed=True)
        with patch("cliplard.source_timeline_review.inspect_mov_edits",return_value={
                **first,"cross_track_layout_checked":False}),patch(
                "cliplard.source_timeline_review.probe_av_headers",side_effect=AssertionError("no native probe")):
            with self.assertRaisesRegex(ValueError,"Invalid matched container preflight"):
                self.review()
