"""Synthetic redaction and non-mutating diagnostic boundary tests."""
import contextlib
import io
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest

from cliplard.__main__ import main
from cliplard.activity import emit_local, record, page, export
from cliplard.events import emit_event
from cliplard.storage import database


class DiagnosticSecurityTests(unittest.TestCase):
    def test_argument_parser_never_echoes_invalid_values(self):
        marker="SYNTHETIC-PRIVATE-ARGUMENT"
        for args in ([marker],["status","--"+marker],["settings-set","gpu_busy_percent", "1",marker]):
            with contextlib.redirect_stdout(io.StringIO()) as out,contextlib.redirect_stderr(io.StringIO()) as err:
                with self.assertRaises(SystemExit) as caught:
                    main(args)
                self.assertEqual(caught.exception.code,2)
                self.assertNotIn(marker,out.getvalue()+err.getvalue())
                self.assertIn("invalid arguments",err.getvalue())

    def test_event_fields_and_count_bounds(self):
        marker="SYNTHETIC-PRIVATE-COUNT"
        with contextlib.redirect_stderr(io.StringIO()) as err:
            for event,fields in (("command.failed",{"secret":marker}),
                                 ("status.completed",{"source_videos":marker}),
                                 ("status.completed",{"source_videos":2**53}),
                                 (marker,{}),([],{})):
                with self.assertRaises(ValueError):
                    emit_event(event,**fields)
            self.assertEqual(err.getvalue(),"")

    def test_diagnostic_never_initializes_or_migrates(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            with contextlib.redirect_stderr(io.StringIO()):
                emit_local(root/"missing","command.failed")
                self.assertFalse((root/"missing").exists())
                path=root/"cliplard.sqlite3"
                with contextlib.closing(sqlite3.connect(path)) as conn:
                    conn.execute("CREATE TABLE fixture (value TEXT)")
                    conn.execute("PRAGMA user_version=1")
                    conn.commit()
                emit_local(root,"command.failed")
                with contextlib.closing(sqlite3.connect(path)) as conn:
                    self.assertEqual(conn.execute("PRAGMA user_version").fetchone()[0],1)
                    self.assertEqual(conn.execute("SELECT name FROM sqlite_master WHERE type='table'").fetchall(),[("fixture",)])

    def test_current_database_diagnostic_persists_without_private_text(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            with database(root):
                pass
            with contextlib.redirect_stderr(io.StringIO()) as err:
                emit_local(root,"command.failed")
                self.assertEqual(json.loads(err.getvalue())["event"],"command.failed")
                self.assertNotIn(str(root),err.getvalue())
            with database(root) as conn:
                self.assertEqual(page(conn)["items"][0]["event"],"command.failed")

    def test_tampered_diagnostic_export_fails_before_creation(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            with database(root) as conn:
                record(conn,"command.failed",clock=lambda:10)
                # Model corrupted/imported data in this disposable test database only.
                with self.assertRaises(sqlite3.IntegrityError):
                    conn.execute("UPDATE activity_events SET sequence=?",(2**53,))
                conn.rollback()
                conn.execute("PRAGMA ignore_check_constraints=ON")
                conn.execute("UPDATE activity_events SET sequence=?",(2**53,))
                conn.execute("PRAGMA ignore_check_constraints=OFF")
                conn.commit()
                with self.assertRaises(ValueError):
                    page(conn)
                dest=root/"report.json"
                with self.assertRaises(ValueError):
                    export(conn,dest)
                self.assertFalse(dest.exists())
