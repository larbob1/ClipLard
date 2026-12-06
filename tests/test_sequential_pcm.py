import hashlib
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from cliplard.segmented_audio import AudioWindow
from cliplard.sequential_pcm import SequentialPCM,decode_reference,MAX_REFERENCE_MS,MAX_REFERENCE_BYTES


class SequentialPCMTests(unittest.TestCase):
    def setUp(self):
        self.pcm=hashlib.shake_256(b"sequential reference").digest(32000*3)

    def test_absolute_slices_overlap_and_eof(self):
        ref=SequentialPCM(3000,self.pcm)
        left=ref.window(AudioWindow(0,0,1500,0,1000))
        right=ref.window(AudioWindow(1,1000,2500,1500,2000))
        self.assertEqual(left[32000:],right[:16000])
        self.assertEqual(ref.window(AudioWindow(2,2999,3000,2999,3000)),self.pcm[-32:])
        self.assertEqual(ref.identity()["pcm_sha256"],hashlib.sha256(self.pcm).hexdigest())
        self.assertEqual(MAX_REFERENCE_BYTES,19200000)

    def test_rejects_inexact_and_out_of_bounds_reference(self):
        for duration,pcm in ((True,self.pcm),(3000,self.pcm[:-2]),
                             (3000,self.pcm+b"xx"),(3000,bytearray(self.pcm)),
                             (MAX_REFERENCE_MS+1,b""),(0,b"")):
            with self.subTest(duration=duration),self.assertRaises(ValueError):
                SequentialPCM(duration,pcm)
        ref=SequentialPCM(3000,self.pcm)
        for window in (None,AudioWindow(0,2999,3001,2999,3001)):
            with self.assertRaises(ValueError):
                ref.window(window)

    def test_decode_no_seek_or_duration_trim_and_exact_capture_limit(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory).resolve()
            tool=root/"ffmpeg.exe"
            media=root/"fixture.mkv"
            tool.touch()
            media.touch()
            with patch("cliplard.sequential_pcm._run",return_value=self.pcm) as run:
                ref=decode_reference(tool,media,3000)
                args,timeout,limit=run.call_args.args
                self.assertNotIn("-ss",args)
                self.assertNotIn("-t",args)
                self.assertEqual(args[-1],"pipe:1")
                self.assertEqual((timeout,limit),(180,96000))
                self.assertEqual(ref.pcm,self.pcm)
            for pcm in (self.pcm[:-2],self.pcm+b"xx"):
                with patch("cliplard.sequential_pcm._run",return_value=pcm),self.assertRaises(ValueError):
                    decode_reference(tool,media,3000)

    def test_rejects_invalid_duration_before_execution(self):
        with patch("cliplard.sequential_pcm._run",side_effect=AssertionError("no execution")):
            for duration in (0,True,MAX_REFERENCE_MS+1):
                with self.assertRaises(ValueError):
                    decode_reference(None,None,duration)
