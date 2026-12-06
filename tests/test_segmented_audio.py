import tempfile
import hashlib
from pathlib import Path
import unittest
from unittest.mock import patch
import wave

from cliplard.segmented_audio import (AudioWindow,plan_windows,extract_window,
    transcribe_window,merge_windows,MAX_TOTAL_MS,_transcribe_window_observed)
from cliplard.transcription import Transcript,Segment,Word,FixtureTranscriber


class SegmentedAudioTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name).resolve()
        self.tool=self.root/"fixture.exe"
        self.tool.touch()
        self.media=self.root/"input.mp4"
        self.media.touch()

    def test_long_plan_covers_every_core_and_bounds_windows(self):
        windows=plan_windows(720123)
        self.assertEqual(len(windows),3)
        self.assertEqual([(w.start_ms,w.end_ms,w.core_start_ms,w.core_end_ms) for w in windows],
                         [(0,302000,0,300000),(298000,602000,300000,600000),
                          (598000,720123,600000,720123)])
        self.assertTrue(all(w.duration_ms<=600000 for w in plan_windows(MAX_TOTAL_MS)))
        self.assertEqual(plan_windows(1)[0].duration_ms,1)

    def test_invalid_windows_and_plans(self):
        for kwargs in ({"total_ms":True},{"total_ms":MAX_TOTAL_MS+1},{"core_ms":600000},
                       {"core_ms":1000,"context_ms":501},{"core_ms":1000,"context_ms":0}):
            args={"total_ms":720123,**kwargs}
            with self.assertRaises(ValueError):
                plan_windows(**args)
        with self.assertRaises(ValueError):
            AudioWindow(0,0,600001,0,600001)

    def test_extract_exact_sample_count_and_fixed_seek(self):
        window=AudioWindow(1,1234,2345,1500,2000)
        with patch("cliplard.segmented_audio._run",return_value=bytes(1111*32)) as run:
            with extract_window(self.tool,self.media,window) as audio:
                with wave.open(str(audio),"rb") as stream:
                    self.assertEqual((stream.getnchannels(),stream.getsampwidth(),stream.getframerate()),(1,2,16000))
                    self.assertEqual(stream.getnframes(),1111*16)
                args,timeout,limit=run.call_args.args
                self.assertEqual(args[args.index("-ss")+1],"1.234")
                self.assertEqual(args[args.index("-t")+1],"1.111")
                self.assertEqual(args[args.index("-protocol_whitelist")+1],"file")
                self.assertEqual((timeout,limit),(180,1111*32))
            self.assertFalse(audio.exists())

    def test_short_or_extra_audio_rejected(self):
        window=AudioWindow(0,0,1000,0,1000)
        for size in (0,31998,32002):
            with patch("cliplard.segmented_audio._run",return_value=bytes(size)):
                with self.assertRaises(ValueError),extract_window(self.tool,self.media,window):
                    self.fail("Unexpected window")

    def test_transcribe_window_checks_coverage(self):
        window=AudioWindow(0,0,1000,0,1000)
        with patch("cliplard.segmented_audio._run",return_value=bytes(32000)):
            expected=Transcript("en",1000,(Segment(10,800,"Example."),))
            self.assertEqual(transcribe_window(self.tool,self.media,window,FixtureTranscriber(expected)),expected)
            with self.assertRaises(ValueError):
                transcribe_window(self.tool,self.media,window,FixtureTranscriber(Transcript("en",999,())))

    def test_midpoint_ownership_and_absolute_word_timestamps(self):
        windows=plan_windows(12000,core_ms=6000,context_ms=1000)
        left=Transcript("en",7000,(
            Segment(100,400,"repeat"),
            Segment(5600,6400,"boundary", (Word(5600,6400,"boundary"),)),
        ))
        # Right starts at source 5000; its copy is exactly at the boundary midpoint.
        right=Transcript("en",7000,(
            Segment(600,1400,"boundary",(Word(600,1400,"boundary"),)),
            Segment(3000,3500,"repeat"),
        ))
        result=merge_windows(12000,windows,(left,right))
        self.assertEqual([(s.start_ms,s.end_ms,s.text) for s in result.segments],
                         [(100,400,"repeat"),(5600,6400,"boundary"),(8000,8500,"repeat")])
        self.assertEqual(result.segments[1].words,(Word(5600,6400,"boundary"),))
        self.assertEqual(result.context_segments_discarded,1)
        self.assertEqual(result.overlapping_segments_discarded,0)

    def test_conflicting_boundary_segments_counted_without_invented_text(self):
        windows=plan_windows(12000,core_ms=6000,context_ms=1000)
        left=Transcript("en",7000,(Segment(5300,6300,"left wording"),))
        right=Transcript("en",7000,(Segment(900,1900,"right wording"),))
        result=merge_windows(12000,windows,(left,right))
        self.assertEqual(result.segments,(Segment(5300,6300,"left wording"),))
        self.assertEqual(result.overlapping_segments_discarded,1)

    def test_incomplete_coverage_and_language_mismatch_rejected(self):
        windows=plan_windows(12000,core_ms=6000,context_ms=1000)
        left=Transcript("en",7000,(Segment(0,100,"one"),))
        right=Transcript("fr",7000,(Segment(2000,2100,"deux"),))
        with self.assertRaises(ValueError):
            merge_windows(12000,windows,(left,right))
        with self.assertRaises(ValueError):
            merge_windows(12000,windows,(left,))
        with self.assertRaises(ValueError):
            merge_windows(12000,windows,(left,Transcript("en",6999,())))
        with self.assertRaises(ValueError):
            merge_windows(12000,(windows[1],windows[0]),(left,left))

    def test_long_silent_result_has_full_coverage_without_legacy_type_change(self):
        windows=plan_windows(720123)
        result=merge_windows(720123,windows,tuple(Transcript("en",w.duration_ms,()) for w in windows))
        self.assertEqual(result.audio_ms,720123)
        self.assertEqual(result.segments,())
        with self.assertRaises(ValueError):
            Transcript("en",720123,())

    def test_observed_pcm_matches_provider_wav_from_single_extraction(self):
        window=AudioWindow(1,1234,1236,1234,1236)
        pcm=b"\x01\x02\x03\x04"*16
        transcript=Transcript("en",2,())
        paths=[]
        class Provider:
            name="fixture"
            model="synthetic"
            simulated=True
            def transcribe(self,audio):
                paths.append(audio)
                with wave.open(str(audio),"rb") as stream:
                    if (stream.getnchannels(),stream.getsampwidth(),stream.getframerate())!=(1,2,16000):
                        raise AssertionError("Incorrect WAV format")
                    if stream.readframes(32)!=pcm:
                        raise AssertionError("Unexpected PCM")
                return transcript
        with patch("cliplard.segmented_audio._run",return_value=pcm) as run:
            result,identity=_transcribe_window_observed(self.tool,self.media,window,Provider())
        run.assert_called_once()
        self.assertEqual(result,transcript)
        self.assertEqual(identity,{"pcm_sha256":hashlib.sha256(pcm).hexdigest(),"pcm_size_bytes":64})
        self.assertEqual(len(paths),1)
        self.assertFalse(paths[0].exists())

    def test_observed_pcm_changes_even_for_same_window_and_length(self):
        window=AudioWindow(0,0,1,0,1)
        provider=FixtureTranscriber(Transcript("en",1,()))
        with patch("cliplard.segmented_audio._run",side_effect=[b"\x00"*32,b"\x01"*32]):
            first=_transcribe_window_observed(self.tool,self.media,window,provider)[1]
            second=_transcribe_window_observed(self.tool,self.media,window,provider)[1]
        self.assertEqual(first["pcm_size_bytes"],second["pcm_size_bytes"])
        self.assertNotEqual(first["pcm_sha256"],second["pcm_sha256"])

    def test_observed_transcription_failure_cleans_prepared_audio(self):
        window=AudioWindow(0,0,1,0,1)
        paths=[]
        class Provider:
            name="fixture"
            model="synthetic"
            simulated=True
            def transcribe(self,audio):
                paths.append(audio)
                raise RuntimeError("Synthetic provider failure")
        with patch("cliplard.segmented_audio._run",return_value=b"\x00"*32):
            with self.assertRaises(RuntimeError):
                _transcribe_window_observed(self.tool,self.media,window,Provider())
        self.assertEqual(len(paths),1)
        self.assertFalse(paths[0].exists())
        with patch("cliplard.segmented_audio._run",return_value=b"short"):
            with self.assertRaises(ValueError):
                _transcribe_window_observed(self.tool,self.media,window,Provider())
        self.assertEqual(len(paths),1)

    def test_legacy_transcription_does_not_compute_pcm_observation(self):
        window=AudioWindow(0,0,1,0,1)
        expected=Transcript("en",1,())
        with patch("cliplard.segmented_audio._run",return_value=b"\x00"*32), \
             patch("cliplard.segmented_audio.pcm_identity",side_effect=AssertionError("unexpected hashing")):
            self.assertEqual(transcribe_window(self.tool,self.media,window,FixtureTranscriber(expected)),expected)
