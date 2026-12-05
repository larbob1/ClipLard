"""Bounded integrity checks on synthetic bytes and malformed historical records."""
import hashlib
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from cliplard.clip_library import _integrity,MAX_OUTPUT_BYTES,valid_output_record
from cliplard.renderer import MAX_OUTPUT_BYTES as RENDER_LIMIT


class ExportIntegrityBoundsTests(unittest.TestCase):
    def test_shared_strict_bounds_before_path_access(self):
        digest=hashlib.sha256(b"abc").hexdigest()
        self.assertEqual(MAX_OUTPUT_BYTES,RENDER_LIMIT)
        for size in (None,True,0,-1,3.0,"3",MAX_OUTPUT_BYTES,MAX_OUTPUT_BYTES+1,2**63):
            with self.subTest(size=size),patch("cliplard.clip_library.Path") as path:
                self.assertFalse(valid_output_record(size,digest))
                self.assertEqual(_integrity({"size_bytes":size,"output_sha256":digest,"path":"unused"}),"unavailable")
                path.assert_not_called()
        for bad in (None,"",digest.upper(),"g"*64,b"x"*64):
            with self.subTest(digest=bad),patch("cliplard.clip_library.Path") as path:
                self.assertEqual(_integrity({"size_bytes":3,"output_sha256":bad,"path":"unused"}),"unavailable")
                path.assert_not_called()
        self.assertTrue(valid_output_record(MAX_OUTPUT_BYTES-1,digest))

    def test_small_valid_file_changed_missing_and_invalid_path(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"output.mp4"
            row={"path":str(path),"size_bytes":3,"output_sha256":hashlib.sha256(b"abc").hexdigest()}
            self.assertEqual(_integrity(row),"missing")
            path.write_bytes(b"abc")
            self.assertEqual(_integrity(row),"verified")
            path.write_bytes(b"abd")
            self.assertEqual(_integrity(row),"changed")
            path.write_bytes(b"abcd")
            self.assertEqual(_integrity(row),"changed")
            self.assertEqual(_integrity({**row,"path":None}),"unavailable")
            self.assertEqual(_integrity({**row,"path":str(path)+"\x00"}),"unavailable")
