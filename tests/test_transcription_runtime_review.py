import contextlib
import hashlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from cliplard.transcription_runtime_review import review,_fingerprint


class RuntimeReviewTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name).resolve()
        self.ffmpeg=self.root/"private-ffmpeg.exe"
        self.ffprobe=self.root/"private-ffprobe.exe"
        self.ffmpeg.write_bytes(b"synthetic decoder")
        self.ffprobe.write_bytes(b"synthetic probe")

    def test_review_stable_and_detects_executable_and_metadata_changes(self):
        with patch("cliplard.transcription_runtime_review._package",
                   return_value={"state":"detected","version":"1.2.3"}), \
             patch("subprocess.Popen",side_effect=AssertionError("no execution")):
            with self.assertRaises(ValueError):
                review(self.ffmpeg,self.ffprobe)
            result=review(self.ffmpeg,self.ffprobe,confirmed=True)
            self.assertEqual(result["executables"]["ffmpeg"]["sha256"],
                             hashlib.sha256(b"synthetic decoder").hexdigest())
            self.assertTrue(result["package_metadata_complete"])
            for flag in ("runtime_verified","package_code_verified","shared_libraries_verified",
                         "cache_authorized","launch_authorized","subprocesses_launched"):
                self.assertIs(result[flag],False)
            self.assertNotIn(str(self.root),json.dumps(result))
            digest=result["review_sha256"]
            self.assertTrue(review(self.ffmpeg,self.ffprobe,confirmed=True,
                                   expected_sha256=digest)["expected_review_matched"])
            self.ffmpeg.write_bytes(b"changed decoder")
            with self.assertRaisesRegex(ValueError,"Runtime review changed"):
                review(self.ffmpeg,self.ffprobe,confirmed=True,expected_sha256=digest)
            self.ffmpeg.write_bytes(b"synthetic decoder")
        with patch("cliplard.transcription_runtime_review._package",
                   return_value={"state":"not_detected","version":None}):
            result=review(self.ffmpeg,self.ffprobe,confirmed=True)
            self.assertFalse(result["package_metadata_complete"])
            self.assertNotEqual(result["review_sha256"],digest)

    def test_fingerprint_rejects_relative_empty_directory_and_oversized(self):
        empty=self.root/"empty.exe"
        empty.touch()
        for path in (Path("relative.exe"),empty,self.root):
            with self.subTest(path=path),self.assertRaises(ValueError):
                _fingerprint(path)
        with patch("cliplard.transcription_runtime_review.MAX_EXECUTABLE_BYTES",1):
            with self.assertRaises(ValueError):
                _fingerprint(self.ffmpeg)

    def test_cli_does_not_initialize_database(self):
        from cliplard.__main__ import main
        missing=self.root/"absent"
        args=["--data-dir",str(missing),"long-transcription-runtime-review",
              "--ffmpeg",str(self.ffmpeg),"--ffprobe",str(self.ffprobe),"--confirm-review"]
        with contextlib.redirect_stdout(io.StringIO()) as out,contextlib.redirect_stderr(io.StringIO()), \
             patch("cliplard.__main__.database",side_effect=AssertionError("no database")), \
             patch("subprocess.Popen",side_effect=AssertionError("no execution")):
            self.assertEqual(main(args),0)
            self.assertFalse(json.loads(out.getvalue())["runtime_verified"])
        self.assertFalse(missing.exists())

    def test_windows_cross_api_stat_comparison_retains_size_and_mtime_checks(self):
        from types import SimpleNamespace
        from cliplard.transcription_runtime_review import _same_opened_file
        path=SimpleNamespace(st_dev=10,st_ino=20,st_size=30,st_mtime_ns=40,st_ctime_ns=50)
        descriptor=SimpleNamespace(st_dev=0,st_ino=0,st_size=30,st_mtime_ns=40,st_ctime_ns=60)
        self.assertTrue(_same_opened_file(path,descriptor,windows=True))
        self.assertFalse(_same_opened_file(path,descriptor,windows=False))
        descriptor.st_size=31
        self.assertFalse(_same_opened_file(path,descriptor,windows=True))
        descriptor.st_size=30
        descriptor.st_mtime_ns=41
        self.assertFalse(_same_opened_file(path,descriptor,windows=True))
