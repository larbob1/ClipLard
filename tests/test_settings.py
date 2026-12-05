import contextlib
import io
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest

from cliplard.__main__ import main
from cliplard.migrations import SCHEMA_VERSION, migrate
from cliplard.settings import DEFAULTS, read_settings, write_setting
from cliplard.storage import database


class SettingsTests(unittest.TestCase):
    def test_legacy_database_preserves_records(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with contextlib.closing(sqlite3.connect(root / "cliplard.sqlite3")) as conn:
                conn.execute("CREATE TABLE source_videos(path TEXT PRIMARY KEY, size_bytes INTEGER, mtime_ns INTEGER, rights_status TEXT)")
                conn.execute("INSERT INTO source_videos VALUES ('old.mp4', 10, 12, 'approved')")
                conn.commit()
            with database(root) as conn:
                self.assertEqual(conn.execute("PRAGMA user_version").fetchone()[0], SCHEMA_VERSION)
                self.assertEqual(conn.execute("SELECT * FROM source_videos").fetchone(), ("old.mp4", 10, 12, "approved"))
                self.assertEqual(read_settings(conn), DEFAULTS)
            with database(root) as conn:
                self.assertEqual(conn.execute("SELECT COUNT(*) FROM source_videos").fetchone()[0], 1)

    def test_future_schema_rejected(self):
        with contextlib.closing(sqlite3.connect(":memory:")) as conn:
            conn.execute("PRAGMA user_version = 99")
            with self.assertRaises(sqlite3.OperationalError):
                migrate(conn)
            self.assertEqual(conn.execute("PRAGMA user_version").fetchone()[0], 99)
            self.assertFalse(conn.in_transaction)

    def test_failed_migration_rolls_back(self):
        with contextlib.closing(sqlite3.connect(":memory:")) as conn:
            conn.execute("CREATE TABLE settings (unexpected TEXT)")
            with self.assertRaises(sqlite3.OperationalError):
                migrate(conn)
            self.assertEqual(conn.execute("PRAGMA user_version").fetchone()[0], 0)
            self.assertIsNone(conn.execute("SELECT name FROM sqlite_master WHERE name='source_videos'").fetchone())

    def test_settings_persist_and_validate(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            with database(root) as conn:
                write_setting(conn, "resource_mode", "eco")
                write_setting(conn, "max_local_jobs", 2)
                for key, value in [("max_local_jobs", True), ("gpu_busy_percent", 101), ("resource_mode", "invalid"), ("publishing_enabled", True), ("pause_while_gaming", 1)]:
                    with self.assertRaises(ValueError):
                        write_setting(conn, key, value)
            with database(root) as conn:
                expected = dict(DEFAULTS, resource_mode="eco", max_local_jobs=2)
                self.assertEqual(read_settings(conn), expected)

    def test_cli_settings(self):
        with tempfile.TemporaryDirectory() as tmp:
            prefix = ["--data-dir", tmp]
            with contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(main(prefix + ["settings-set", "gpu_busy_percent", "55"]), 0)
                self.assertEqual(json.loads(out.getvalue())["gpu_busy_percent"], 55)
            with contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(main(prefix + ["settings-set", "gpu_busy_percent", "false"]), 1)
                self.assertEqual(out.getvalue(), "")
            with contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(main(prefix + ["settings-show"]), 0)
                self.assertEqual(json.loads(out.getvalue())["gpu_busy_percent"], 55)
