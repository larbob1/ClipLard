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

    def test_bounded_json_stream_reads_at_most_limit_plus_one(self):
        from cliplard.desktop_validation import read_bounded_json
        for raw,limit in ((b'{}',2),('"é"'.encode(),4)):
            stream=io.BytesIO(raw)
            self.assertEqual(read_bounded_json(stream,limit),raw.decode())
        for raw in (b"x"*1000,b"\xff",b"\xc3"):
            stream=io.BytesIO(raw)
            with self.assertRaises(ValueError):
                read_bounded_json(stream,8)
            self.assertLessEqual(stream.tell(),9)

    def test_new_read_only_desktop_routes_reject_invalid_without_writes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve()
            existing=root/"db"
            with database(existing):
                pass
            path=existing/"cliplard.sqlite3"
            before=path.read_bytes()
            missing=root/"absent"
            marker=b"PRIVATE-FIXTURE"
            for command,limit in (("desktop-cost-report",2048),("desktop-maintenance-review",512),
                                  ("desktop-backup-preview",16384),("desktop-schedule-review",512),
                                  ("desktop-clip-review",2048)):
                for raw in (b'{"x":"'+marker+b'","x":1}',marker*(limit+1),b'\xff'+marker):
                    for data in (existing,missing):
                        with self.subTest(command=command,size=len(raw),existing=data==existing):
                            stream=io.BytesIO(raw)
                            with patch("cliplard.__main__.sys.stdin") as stdin, \
                                 patch("cliplard.__main__.database",side_effect=AssertionError("must not initialize")), \
                                 contextlib.redirect_stdout(io.StringIO()) as out,contextlib.redirect_stderr(io.StringIO()) as err:
                                stdin.buffer=stream
                                self.assertEqual(main(["--data-dir",str(data),command]),1)
                            self.assertLessEqual(stream.tell(),limit+1)
                            self.assertNotIn(marker.decode(),out.getvalue()+err.getvalue())
            self.assertFalse(missing.exists())
            self.assertEqual(path.read_bytes(),before)
            with database(existing) as conn:
                self.assertEqual(conn.execute("SELECT COUNT(*) FROM activity_events").fetchone()[0],0)

    def test_maintenance_cli_delivers_missing_and_incompatible_without_initialization(self):
        import sqlite3
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve()
            missing=root/"absent"
            old=root/"old"
            old.mkdir()
            path=old/"cliplard.sqlite3"
            with contextlib.closing(sqlite3.connect(path)) as conn:
                conn.execute("PRAGMA user_version=1")
                conn.commit()
            before=path.read_bytes()
            for data,state in ((missing,"missing"),(old,"incompatible")):
                with patch("cliplard.__main__.sys.stdin") as stdin, \
                     patch("cliplard.__main__.database",side_effect=AssertionError("must not initialize")), \
                     contextlib.redirect_stdout(io.StringIO()) as out,contextlib.redirect_stderr(io.StringIO()):
                    stdin.buffer=io.BytesIO(b'{"mode":"health","before_utc":null}')
                    self.assertEqual(main(["--data-dir",str(data),"desktop-maintenance-review"]),0)
                    result=json.loads(out.getvalue())
                self.assertEqual(result["report"]["status"],state)
                self.assertFalse(result["maintenance_performed"])
            self.assertFalse(missing.exists())
            self.assertEqual(path.read_bytes(),before)

    def test_subtitle_stream_limit_is_bounded_and_supported(self):
        from cliplard.desktop_validation import read_bounded_json
        stream=io.BytesIO(b"x"*32768)
        self.assertEqual(len(read_bounded_json(stream,32768)),32768)
        stream=io.BytesIO(b"x"*40000)
        with self.assertRaises(ValueError):
            read_bounded_json(stream,32768)
        self.assertEqual(stream.tell(),32769)
        stream=io.BytesIO(b"{}")
        with self.assertRaises(ValueError):
            read_bounded_json(stream,32769)
        self.assertEqual(stream.tell(),0)
