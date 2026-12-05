import contextlib
import io
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from cliplard.__main__ import main
from cliplard.database_plans import report,summarize,QUERIES
from cliplard.storage import database


class DatabasePlanTests(unittest.TestCase):
    def test_fixed_catalog_and_no_writes(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            with database(root):
                pass
            path=root/"cliplard.sqlite3"
            before=path.read_bytes()
            with patch("cliplard.storage.migrate",side_effect=AssertionError("no migration")):
                result=report(root)
            self.assertEqual(result["status"],"complete")
            self.assertEqual([p["query"] for p in result["plans"]],[q[0] for q in QUERIES])
            self.assertFalse(result["queries_executed"])
            self.assertFalse(result["index_changes"])
            self.assertEqual(path.read_bytes(),before)
            for p in result["plans"]:
                self.assertEqual(p["steps"],p["scan_steps"]+p["search_steps"]+
                                 p["temporary_sort_steps"]+p["unclassified_steps"])

    def test_summary_does_not_echo_unknown_names(self):
        result=summarize([(0,0,0,"SCAN PRIVATE_FIXTURE"),
                          (1,0,0,"SEARCH t USING COVERING INDEX transcription_cache_retention (campaign_id=?)"),
                          (2,0,0,"USE TEMP B-TREE FOR ORDER BY"),
                          (3,0,0,"SEARCH x USING AUTOMATIC COVERING INDEX (id=?)"),
                          (4,0,0,"SEARCH y USING INDEX PRIVATE_INDEX (id=?)")])
        self.assertEqual(result["scan_steps"],1)
        self.assertEqual(result["search_steps"],3)
        self.assertEqual(result["temporary_sort_steps"],1)
        self.assertEqual(result["automatic_index_steps"],1)
        self.assertEqual(result["known_indexes"],["transcription_cache_retention"])
        self.assertNotIn("PRIVATE",json.dumps(result))

    def test_missing_and_incompatible_do_not_create_or_migrate(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)/"missing"
            self.assertEqual(report(root)["status"],"missing")
            self.assertFalse(root.exists())
            root.mkdir()
            path=root/"cliplard.sqlite3"
            with contextlib.closing(sqlite3.connect(path)) as conn:
                conn.execute("PRAGMA user_version=1")
            self.assertEqual(report(root)["status"],"incompatible")
            with contextlib.closing(sqlite3.connect(path)) as conn:
                self.assertEqual(conn.execute("PRAGMA user_version").fetchone()[0],1)

    def test_missing_table_reports_incomplete_without_raw_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            with database(root) as conn:
                conn.execute("DROP TABLE media_runtime_attempts")
            result=report(root)
            self.assertEqual(result["status"],"incomplete")
            self.assertEqual(result["reason"],"query_plan_unavailable")
            self.assertNotIn("no such table",json.dumps(result))

    def test_cli_roundtrip(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            with database(root):
                pass
            with contextlib.redirect_stdout(io.StringIO()) as out:
                self.assertEqual(main(["--data-dir",tmp,"database-query-plans"]),0)
                self.assertEqual(json.loads(out.getvalue())["status"],"complete")
