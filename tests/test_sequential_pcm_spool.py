import hashlib
from pathlib import Path
import unittest
from unittest.mock import patch

from cliplard.segmented_audio import AudioWindow
from cliplard.sequential_pcm_spool import spool_reference,MAX_SPOOL_BYTES,MAX_CHUNK_BYTES


class SequentialPCMSpoolTests(unittest.TestCase):
    def setUp(self):
        self.pcm=hashlib.shake_256(b"private spool fixture").digest(96000)

    def test_odd_chunk_boundaries_overlap_eof_and_context_close(self):
        with spool_reference(iter((self.pcm[:17],self.pcm[17:64001],self.pcm[64001:])),
                             3000,byte_budget=96000) as ref:
            self.assertEqual(ref.identity(),{"pcm_sha256":hashlib.sha256(self.pcm).hexdigest(),
                                           "pcm_size_bytes":96000})
            a=ref.window(AudioWindow(0,0,1500,0,1000))
            b=ref.window(AudioWindow(1,1000,2500,1500,2000))
            self.assertEqual(a[32000:],b[:16000])
            self.assertEqual(ref.window(AudioWindow(2,2999,3000,2999,3000)),self.pcm[-32:])
            with self.assertRaises(ValueError):
                ref.window(AudioWindow(0,2999,3001,2999,3001))
            path=Path(ref._stream.name)
            self.assertTrue(path.is_file())
        self.assertFalse(path.exists())
        self.assertFalse(path.parent.exists())
        with self.assertRaises(ValueError):
            ref.identity()
        with self.assertRaises(ValueError):
            ref.window(AudioWindow(0,0,1,0,1))

    def test_rejects_short_long_invalid_and_empty_chunks(self):
        for chunks in ((b"x"*31,),(b"x"*33,),(b"",bytes(32)),
                       (bytearray(32),),(bytes(MAX_CHUNK_BYTES+1),)):
            with self.subTest(lengths=[len(v) for v in chunks]),self.assertRaises(ValueError):
                with spool_reference(iter(chunks),1,byte_budget=32):
                    self.fail("Partial spool must not be exposed")

    def test_budget_and_disk_check_precede_consumption(self):
        def forbidden():
            raise AssertionError("must not consume source")
            yield b""
        for duration,budget in ((True,32),(1,31),(7200001,MAX_SPOOL_BYTES),
                                (1,MAX_SPOOL_BYTES+1),(1,True)):
            with self.subTest(duration=duration,budget=budget),self.assertRaises(ValueError):
                with spool_reference(forbidden(),duration,byte_budget=budget):
                    self.fail("Invalid budget")
        with patch("cliplard.sequential_pcm_spool.require_disk_space",side_effect=ValueError("no space")) as disk:
            with self.assertRaisesRegex(ValueError,"no space"):
                with spool_reference(forbidden(),7200000,byte_budget=MAX_SPOOL_BYTES):
                    self.fail("Disk check required")
            self.assertEqual(disk.call_args.args[1],230400000)

    def test_cleanup_on_stream_and_consumer_failure(self):
        seen=[]
        def check(directory,required):
            seen.append(Path(directory))
        def broken():
            yield bytes(16)
            raise RuntimeError("synthetic source failed")
        with patch("cliplard.sequential_pcm_spool.require_disk_space",side_effect=check):
            with self.assertRaisesRegex(RuntimeError,"source failed"):
                with spool_reference(broken(),1,byte_budget=32):
                    self.fail("Broken stream")
            with self.assertRaisesRegex(RuntimeError,"consumer failed"):
                with spool_reference(iter((bytes(32),)),1,byte_budget=32):
                    raise RuntimeError("consumer failed")
        self.assertEqual(len(seen),2)
        self.assertTrue(all(not directory.exists() for directory in seen))

    def test_read_detects_changed_spool_size(self):
        with spool_reference(iter((bytes(32),)),1,byte_budget=32) as ref:
            # Simulate accidental mutation, not a hostile same-user guarantee.
            ref._stream.truncate(30)
            ref._stream.flush()
            with self.assertRaisesRegex(ValueError,"spool changed"):
                ref.window(AudioWindow(0,0,1,0,1))

    def test_long_source_budget_without_full_pcm_allocation(self):
        # 20 minutes exceeds the in-memory prototype limit. Generate and
        # reuse one small chunk, never allocate a full reference in Python.
        duration=1200000
        total=duration*32
        block=bytes(MAX_CHUNK_BYTES)
        def chunks():
            count,remainder=divmod(total,len(block))
            for _ in range(count):
                yield block
            if remainder:
                yield block[:remainder]
        with spool_reference(chunks(),duration,byte_budget=total) as ref:
            self.assertEqual(ref.identity()["pcm_size_bytes"],total)
            self.assertEqual(ref.window(AudioWindow(0,duration-1,duration,duration-1,duration)),bytes(32))
