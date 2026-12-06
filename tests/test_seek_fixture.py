from contextlib import contextmanager
import hashlib
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch
import wave

from cliplard.seek_fixture import reference_pcm,run_fixture,CASES,DURATION_MS,PROFILES


class SeekFixtureTests(unittest.TestCase):
    def test_reference_is_deterministic_and_nonperiodic(self):
        reference=reference_pcm()
        self.assertEqual(len(reference),DURATION_MS*32)
        self.assertEqual(reference,reference_pcm())
        self.assertNotEqual(reference[:32000],reference[32000:64000])
        self.assertEqual(CASES[-1],(DURATION_MS-1,DURATION_MS))

    def test_unavailable_and_confirmation_requirements(self):
        with patch("cliplard.seek_fixture._run",side_effect=AssertionError("no execution")):
            with self.assertRaises(ValueError):
                run_fixture(None)
            result=run_fixture(None,confirmed=True)
        self.assertEqual(result["status"],"unavailable")
        self.assertIsNone(result["comparison"])
        self.assertFalse(result["native_seek_verified"])

    def exercise(self,*,shift=False,sequence_mismatch=False,profile="matroska-pcm",drift=False):
        reference=reference_pcm()
        seen=[]
        with tempfile.TemporaryDirectory() as directory:
            tool=Path(directory).resolve()/"private-ffmpeg.exe"
            tool.write_bytes(b"synthetic tool")
            def run(args,timeout,limit):
                if args[-1]=="pipe:1":
                    if drift:
                        tool.write_bytes(b"changed synthetic tool")
                    return bytes(len(reference)) if sequence_mismatch else reference
                muxer,codec,suffix=PROFILES[profile]
                self.assertEqual(args[args.index("-c:a")+1],codec)
                self.assertEqual(args[args.index("-f",args.index("-i"))+1],muxer)
                media=Path(args[-1])
                self.assertEqual(media.suffix,suffix)
                media.write_bytes(b"synthetic container")
                seen.append(media)
                return b""
            @contextmanager
            def extract(_,media,window):
                start,end=window.start_ms,window.end_ms
                # Shift by one sample in a nonterminal window, preserving length.
                offset=2 if shift and start==750 else 0
                pcm=reference[start*32+offset:end*32+offset]
                audio=media.parent/"prepared.wav"
                with wave.open(str(audio),"wb") as output:
                    output.setparams((1,2,16000,0,"NONE",""))
                    output.writeframes(pcm)
                yield audio
            with patch("cliplard.seek_fixture._run",side_effect=run),patch(
                    "cliplard.seek_fixture.extract_window",side_effect=extract) as windows:
                result=run_fixture(tool,profile=profile,confirmed=True)
                self.assertEqual(windows.call_count,0 if sequence_mismatch else len(CASES))
            self.assertNotIn(str(tool),str(result))
            self.assertTrue(seen)
            self.assertFalse(seen[0].exists())
        return result

    def test_mocked_fixture_matches_but_cannot_authorize(self):
        result=self.exercise()
        self.assertEqual(result["status"],"matched")
        self.assertTrue(result["comparison"]["all_cases_match"])
        self.assertEqual(result["reference_sha256"],hashlib.sha256(reference_pcm()).hexdigest())
        for flag in ("native_seek_verified","runtime_verified","trusted_producer_verified","admission_allowed",
                     "cache_authorized","rendering_enabled","publishing_enabled"):
            self.assertIs(result[flag],False)

    def test_shift_and_sequential_mismatch_distinguished(self):
        result=self.exercise(shift=True)
        self.assertEqual((result["status"],result["reason"]),("mismatch","window_reference_mismatch"))
        self.assertEqual([v["exact_match"] for v in result["comparison"]["cases"]].count(False),1)
        result=self.exercise(sequence_mismatch=True)
        self.assertEqual((result["status"],result["reason"]),("mismatch","sequential_reference_mismatch"))
        self.assertIsNone(result["comparison"])

    @unittest.skipUnless(shutil.which("ffmpeg"),"Native FFmpeg unavailable")
    def test_native_lossless_matroska_absolute_pcm(self):
        result=run_fixture(Path(shutil.which("ffmpeg")).absolute(),confirmed=True)
        self.assertEqual(result["status"],"matched",result["reason"])
        self.assertTrue(result["sequential_matches_reference"])
        self.assertEqual(result["comparison"]["case_count"],len(CASES))
        self.assertFalse(result["native_seek_verified"])


    def test_fixed_profiles_and_unsupported_selection(self):
        for profile in PROFILES:
            with self.subTest(profile=profile):
                result=self.exercise(profile=profile)
                self.assertEqual(result["profile"],profile)
                self.assertEqual(result["status"],"matched")
                self.assertFalse(result["native_seek_verified"])
        with patch("cliplard.seek_fixture._run",side_effect=AssertionError("no execution")):
            for profile in ("aac","unknown",None,["mov-pcm"]):
                with self.subTest(profile=profile),self.assertRaisesRegex(ValueError,"Unsupported"):
                    run_fixture(None,profile=profile,confirmed=True)

    def test_sequential_mismatch_does_not_hide_executable_drift(self):
        result=self.exercise(sequence_mismatch=True,drift=True)
        self.assertEqual((result["status"],result["reason"]),("failed","tool_or_fixture_changed"))
        self.assertFalse(result["native_seek_verified"])

    @unittest.skipUnless(shutil.which("ffmpeg"),"Native FFmpeg unavailable")
    def test_native_additional_lossless_profiles(self):
        for profile in ("matroska-flac","mov-pcm","avi-pcm"):
            with self.subTest(profile=profile):
                result=run_fixture(Path(shutil.which("ffmpeg")).absolute(),profile=profile,confirmed=True)
                self.assertEqual(result["status"],"matched",result["reason"])
                self.assertTrue(result["sequential_matches_reference"])
                self.assertEqual(result["comparison"]["case_count"],len(CASES))
                self.assertFalse(result["native_seek_verified"])
