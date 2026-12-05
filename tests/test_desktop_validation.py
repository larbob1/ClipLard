import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from cliplard.__main__ import main
from cliplard.desktop_validation import parse_request, lexical_path
from cliplard.desktop_backup import request
from cliplard.desktop_campaigns import save_campaign
from cliplard.desktop_resources import save
from cliplard.storage import database


class DesktopValidationTests(unittest.TestCase):
    def test_strict_json(self):
        for raw in ('{"x":1,"x":2}','{"x":{"a":1,"a":2}}','{"x":NaN}',
                    '{"x":Infinity}','{"x":1e999}','{"x":"\\ud800"}',
                    "["*40+"0"+"]"*40,"["*1100+"0"+"]"*1100,
                    '"'+chr(0xd800)+'"'):
            with self.subTest(raw=raw[:20]),self.assertRaises(ValueError):
                parse_request(raw,16384)
        self.assertEqual(parse_request('{"name":"café","n":1}',100),{"name":"café","n":1})
        with self.assertRaises(ValueError):
            parse_request('"é"',3)

    def test_windows_lexical_paths_cross_platform(self):
        for value in (r"\\host\share\x",r"\\?\C:\x",r"C:x",r"C:\a\..\b",r"C:\NUL.txt",
                      r"C:\COM¹",r"C:\dir.\x",r"C:\a:stream",r"C:\a?b",r"C:\ "):
            with self.subTest(value=value),self.assertRaises(ValueError):
                lexical_path(value,windows=True)
        self.assertEqual(lexical_path(r"C:\Clips\café.mp4",windows=True).name,"café.mp4")

    def test_posix_unicode_and_ambiguous_paths(self):
        for value in ("relative","/","//host/share","/tmp/../other","/tmp/a\\b",
                      "/tmp/a\u202eb","/tmp/a\x7fb","/tmp/a\u0085b","/tmp/a\ud800"):
            with self.subTest(value=repr(value)),self.assertRaises(ValueError):
                lexical_path(value,windows=False)
        self.assertEqual(lexical_path("/tmp/café.mp4",windows=False).name,"café.mp4")

    def test_duplicate_and_deep_requests_no_mutation(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve()
            with database(root) as conn:
                with self.assertRaises(ValueError):
                    save_campaign(conn,'{"action":"create","name":"one","name":"two","topic":""}')
                with self.assertRaises(ValueError):
                    save(conn,"["*1100+"0"+"]"*1100)
                self.assertEqual(conn.execute("SELECT COUNT(*) FROM campaigns").fetchone()[0],0)
                self.assertFalse(conn.in_transaction)
            with self.assertRaises(ValueError):
                request(root,'{"mode":"backup","mode":"restore"}')

    def test_campaign_stdin_and_sanitized_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            prefix=["--data-dir",tmp,"desktop-campaign-save"]
            raw=json.dumps({"action":"create","name":"café","topic":"local"}).encode()
            with patch("cliplard.__main__.sys.stdin") as stdin,contextlib.redirect_stdout(io.StringIO()) as out:
                stdin.buffer.read.return_value=raw
                self.assertEqual(main(prefix),0)
                self.assertEqual(json.loads(out.getvalue())["name"],"café")
            marker="PRIVATE-FIXTURE-DO-NOT-ECHO"
            raw=('{"action":"create","name":"'+marker+'","name":"duplicate","topic":""}').encode()
            with patch("cliplard.__main__.sys.stdin") as stdin,contextlib.redirect_stdout(io.StringIO()) as out,contextlib.redirect_stderr(io.StringIO()) as err:
                stdin.buffer.read.return_value=raw
                self.assertEqual(main(prefix),1)
                self.assertNotIn(marker,out.getvalue()+err.getvalue())
            with database(Path(tmp)) as conn:
                self.assertEqual(conn.execute("SELECT COUNT(*) FROM campaigns").fetchone()[0],1)
