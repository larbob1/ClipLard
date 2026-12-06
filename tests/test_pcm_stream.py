from contextlib import closing
import hashlib
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

from cliplard.pcm_stream import _chunks,decode_spooled_reference,MAX_CHUNK_BYTES
from cliplard.segmented_audio import AudioWindow


class PCMStreamTests(unittest.TestCase):
    def command(self,code):
        # Trusted, fixed synthetic Python fixtures; no media/network access.
        return [sys.executable,"-I","-c",code]

    def test_real_child_exact_bytes_and_bounded_chunks(self):
        code="import sys; sys.stdout.buffer.write(b'ab'*100000); sys.stdout.buffer.flush()"
        digest=hashlib.sha256()
        total=0
        with closing(_chunks(self.command(code),10,200000)) as chunks:
            for chunk in chunks:
                self.assertLessEqual(len(chunk),MAX_CHUNK_BYTES)
                self.assertGreater(len(chunk),0)
                total+=len(chunk)
                digest.update(chunk)
        self.assertEqual(total,200000)
        self.assertEqual(digest.hexdigest(),hashlib.sha256(b"ab"*100000).hexdigest())

    def test_real_child_overflow_and_nonzero_after_exact_output(self):
        for code,limit,message in (
            ("import sys;sys.stdout.buffer.write(b'x'*100000)",32,"exceeded"),
            ("import sys;sys.stdout.buffer.write(b'x'*32);sys.stdout.buffer.flush();sys.exit(7)",32,"decoder failed")):
            with self.subTest(message=message),closing(_chunks(self.command(code),10,limit)) as chunks:
                with self.assertRaisesRegex(ValueError,message):
                    list(chunks)

    def test_real_child_timeout_after_stdout_eof(self):
        code="import os,time;os.close(1);time.sleep(30)"
        with closing(_chunks(self.command(code),.3,32)) as chunks:
            with self.assertRaisesRegex(ValueError,"timed out"):
                list(chunks)

    def test_real_child_cancellation_and_early_close_reap(self):
        launch=subprocess.Popen
        for cancel in (True,False):
            with self.subTest(cancel=cancel):
                children=[]
                def tracked(*args,**kwargs):
                    child=launch(*args,**kwargs)
                    children.append(child)
                    return child
                flag=False
                code="import sys,time;sys.stdout.buffer.write(b'x'*65536);sys.stdout.buffer.flush();time.sleep(30)"
                with patch("cliplard.pcm_stream.subprocess.Popen",side_effect=tracked):
                    with closing(_chunks(self.command(code),10,131072,cancelled=lambda:flag)) as chunks:
                        self.assertTrue(next(chunks))
                        if cancel:
                            flag=True
                            with self.assertRaisesRegex(ValueError,"cancelled"):
                                next(chunks)
                self.assertEqual(len(children),1)
                self.assertIsNotNone(children[0].poll())

    def test_invalid_and_pre_cancelled_never_launch(self):
        with patch("cliplard.pcm_stream.subprocess.Popen",side_effect=AssertionError("no launch")):
            for timeout,limit,cancelled in ((0,32,None),(True,32,None),(1,0,None),(1,32,False),
                                             (1,32,lambda:True)):
                with self.subTest(timeout=timeout,limit=limit),self.assertRaises(ValueError):
                    list(_chunks(self.command("pass"),timeout,limit,cancelled=cancelled))

    def test_fixed_decoder_path_and_exact_spool_integration(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory).resolve()
            tool=root/"ffmpeg.exe"
            source=root/"fixture.mkv"
            tool.touch()
            source.touch()
            expected=b"ab"*16000
            def chunks(args,timeout,limit,*,cancelled):
                self.assertEqual(args[0],str(tool))
                self.assertNotIn("-ss",args)
                self.assertNotIn("-t",args)
                self.assertEqual(args[-1],"pipe:1")
                self.assertEqual((timeout,limit),(600,32000))
                yield expected[:17]
                yield expected[17:]
            with patch("cliplard.pcm_stream._chunks",side_effect=chunks):
                with decode_spooled_reference(tool,source,1000,byte_budget=32000,confirmed=True) as ref:
                    self.assertEqual(ref.window(AudioWindow(0,999,1000,999,1000)),expected[-32:])
                    self.assertEqual(ref.identity()["pcm_sha256"],hashlib.sha256(expected).hexdigest())
                with self.assertRaises(ValueError):
                    ref.identity()
            for length in (31998,32002):
                with patch("cliplard.pcm_stream._chunks",return_value=(v for v in (bytes(length),))):
                    with self.assertRaises(ValueError),decode_spooled_reference(
                            tool,source,1000,byte_budget=32000,confirmed=True):
                        self.fail("Incomplete or oversized reference")

    def test_disk_precheck_before_lazy_child_start(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory).resolve()
            tool=root/"ffmpeg.exe"
            source=root/"fixture.mkv"
            tool.touch()
            source.touch()
            with patch("cliplard.sequential_pcm_spool.require_disk_space",side_effect=ValueError("no space")),patch(
                    "cliplard.pcm_stream.subprocess.Popen",side_effect=AssertionError("no launch")):
                with self.assertRaisesRegex(ValueError,"no space"),decode_spooled_reference(
                        tool,source,1000,byte_budget=32000,confirmed=True):
                    self.fail("Disk check")


    def test_actual_child_failure_cleans_spool_and_reaps_before_retry(self):
        from cliplard.sequential_pcm_spool import require_disk_space
        launch=subprocess.Popen
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory).resolve()
            tool=root/"ffmpeg.exe"
            source=root/"fixture.mkv"
            tool.touch()
            source.touch()
            children=[]
            spools=[]
            def disk(directory,required):
                require_disk_space(directory,required)
                spools.append(Path(directory))
            for code in ("import sys;sys.stdout.buffer.write(b'x'*31)",
                         "import sys;sys.stdout.buffer.write(b'x'*33)",
                         "import sys;sys.stdout.buffer.write(b'x'*32);sys.exit(7)",
                         "import time;time.sleep(30)"):
                with self.subTest(code=code):
                    def tracked(args,**kwargs):
                        child=launch(self.command(code),**kwargs)
                        children.append(child)
                        return child
                    with patch("cliplard.pcm_stream.subprocess.Popen",side_effect=tracked),patch(
                            "cliplard.sequential_pcm_spool.require_disk_space",side_effect=disk):
                        with self.assertRaises(ValueError),decode_spooled_reference(
                                tool,source,1,byte_budget=32,confirmed=True,timeout=1 if "sleep" in code else 10):
                            self.fail("Failed decoder must not expose reference")
                    self.assertIsNotNone(children[-1].poll())
                    self.assertFalse(spools[-1].exists())
            def good(args,**kwargs):
                child=launch(self.command("import sys;sys.stdout.buffer.write(b'x'*32)"),**kwargs)
                children.append(child)
                return child
            with patch("cliplard.pcm_stream.subprocess.Popen",side_effect=good),patch(
                    "cliplard.sequential_pcm_spool.require_disk_space",side_effect=disk):
                with decode_spooled_reference(tool,source,1,byte_budget=32,confirmed=True,timeout=10) as ref:
                    self.assertEqual(ref.window(AudioWindow(0,0,1,0,1)),b"x"*32)
                    self.assertIsNotNone(children[-1].poll())
            self.assertEqual(len(children),5)
            self.assertTrue(all(not path.exists() for path in spools))
