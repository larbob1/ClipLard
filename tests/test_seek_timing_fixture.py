import json
from pathlib import Path
import shutil
import unittest
from unittest.mock import patch

from cliplard.seek_timing_reference import source_pcm,measure_pcm,CASES,DURATION_MS
from cliplard.seek_timing_fixture import PROFILES,run_timing_fixture,validate_probe


class TimingFixtureTests(unittest.TestCase):
    def test_independent_reference_and_absolute_marker_interiors(self):
        for rate in (16000,44100,48000):
            self.assertEqual(len(source_pcm(rate)),rate*4)
        reference=source_pcm(16000)
        for start,end in CASES:
            with self.subTest(start=start,end=end):
                result=measure_pcm(reference[start*32:end*32],start,end)
                self.assertTrue(result["sample_count_matches"])
                self.assertTrue(result["interior_markers_match"])
                self.assertGreater(result["checked_interior_samples"],0)
                self.assertEqual(result["max_interior_error"],0)

    def test_equal_length_shift_and_length_discrepancy(self):
        reference=source_pcm(16000)
        shifted=measure_pcm(reference[157*32:757*32],137,737)
        self.assertTrue(shifted["sample_count_matches"])
        self.assertFalse(shifted["interior_markers_match"])
        for delta in (-6,2):
            pcm=reference[137*32:737*32]
            changed=pcm[:len(pcm)+delta] if delta<0 else pcm+bytes(delta)
            result=measure_pcm(changed,137,737)
            self.assertEqual(result["sample_delta"],delta//2)
            self.assertFalse(result["sample_count_matches"])
            self.assertIsNone(result["interior_errors"])

    def test_invalid_and_uninformative_measurements(self):
        for rate in (0,True,96000):
            with self.assertRaises(ValueError):
                source_pcm(rate)
        for pcm,start,end in ((b"x",0,1),(bytes(32),True,1),(bytes(32),0,DURATION_MS+1)):
            with self.assertRaises(ValueError):
                measure_pcm(pcm,start,end)
        result=measure_pcm(source_pcm(16000)[:32],0,1)
        self.assertTrue(result["sample_count_matches"])
        self.assertFalse(result["interior_markers_match"])

    def test_probe_checks_actual_stream_and_origin(self):
        stream={"codec_type":"audio","codec_name":"pcm_s16le","sample_rate":"48000",
                "channels":1,"start_time":"0.250000"}
        data={"streams":[stream],"format":{"start_time":"0.250000"}}
        validate_probe(json.dumps(data),48000,250)
        for patch_value in ({"start_time":"0"},{"sample_rate":"44100"},{"channels":True},
                            {"codec_name":"aac"},{"start_time":"NaN"}):
            with self.assertRaises(ValueError):
                validate_probe(json.dumps({**data,"streams":[{**stream,**patch_value}]}),48000,250)
        with self.assertRaises(ValueError):
            validate_probe(json.dumps({**data,"format":{"start_time":"0"}}),48000,250)

    def test_explicit_confirmation_and_tool_unavailability(self):
        with patch("cliplard.seek_timing_fixture._run",side_effect=AssertionError("no execution")):
            with self.assertRaises(ValueError):
                run_timing_fixture(None,None,profile="offset-16k")
            with self.assertRaises(ValueError):
                run_timing_fixture(None,None,profile="arbitrary",confirmed=True)
            for profile in PROFILES:
                result=run_timing_fixture(None,None,profile=profile,confirmed=True)
                self.assertEqual(result["status"],"unavailable")
                self.assertFalse(result["admission_allowed"])
                self.assertFalse(result["native_seek_verified"])

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"),"Native media tools unavailable")
    def test_native_timing_profiles_report_measured_limitations(self):
        for profile in PROFILES:
            with self.subTest(profile=profile):
                result=run_timing_fixture(Path(shutil.which("ffmpeg")).absolute(),
                    Path(shutil.which("ffprobe")).absolute(),profile=profile,confirmed=True)
                self.assertIn(result["status"],("matched","limitations_detected"),result["reason"])
                self.assertTrue(result["fixture_timeline_checked"])
                self.assertTrue(result["sequential"]["sample_count_matches"])
                self.assertTrue(result["sequential"]["interior_markers_match"])
                self.assertEqual(len(result["cases"]),len(CASES))
                candidate=result["sequential_slice_review"]
                self.assertIsNotNone(candidate)
                self.assertTrue(candidate["all_cases_match"])
                self.assertTrue(candidate["repeat_decode_matches"])
                self.assertEqual(len(candidate["cases"]),len(CASES))
                self.assertFalse(result["native_seek_verified"])
                self.assertFalse(result["admission_allowed"])
                if result["status"]=="matched":
                    self.assertTrue(all(row["matches_sequential_slice"] for row in result["cases"]))
