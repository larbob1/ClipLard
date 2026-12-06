import contextlib
import io
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from cliplard.__main__ import main
from cliplard.database_health import report
from cliplard.migrations import SCHEMA_VERSION
from cliplard.storage import database


class DatabaseHealthTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)
        self.data=self.root/"db"
        self.path=self.data/"cliplard.sqlite3"

    def test_missing_never_created(self):
        self.assertEqual(report(self.data)["status"],"missing")
        self.assertFalse(self.data.exists())

    def test_current_schema_healthy_without_migration(self):
        with database(self.data):
            pass
        before=self.path.read_bytes()
        with patch("cliplard.storage.migrate",side_effect=AssertionError("no migration")):
            result=report(self.data)
        self.assertEqual(result["status"],"checks_passed")
        self.assertEqual(result["database_schema"],SCHEMA_VERSION)
        self.assertFalse(result["migration_performed"])
        self.assertFalse(result["repair_performed"])
        self.assertEqual(self.path.read_bytes(),before)

    def test_incompatible_schemas_not_upgraded(self):
        self.data.mkdir()
        for version in (1,SCHEMA_VERSION+1):
            with contextlib.closing(sqlite3.connect(self.path)) as conn:
                conn.execute("PRAGMA user_version="+str(version))
                conn.commit()
            before=self.path.read_bytes()
            result=report(self.data)
            self.assertEqual(result["status"],"incompatible")
            self.assertEqual(result["database_schema"],version)
            self.assertEqual(self.path.read_bytes(),before)

    def test_missing_index_and_private_unexpected_name(self):
        with database(self.data) as conn:
            conn.execute("DROP INDEX media_runtime_started")
            conn.execute("CREATE TABLE PRIVATE_FIXTURE_NAME(value TEXT)")
        result=report(self.data)
        self.assertEqual(result["status"],"issues_detected")
        self.assertIn("media_runtime_started",result["missing_expected_indexes"])
        self.assertEqual(result["unexpected_object_count"],1)
        self.assertNotIn("PRIVATE_FIXTURE_NAME",json.dumps(result))

    def test_missing_caption_revision_inventory_is_reported(self):
        with database(self.data) as conn:
            conn.execute("DROP TABLE advisory_caption_revisions")
            conn.execute("DROP INDEX advisory_draft_campaign_identity")
        result=report(self.data)
        self.assertEqual(result["status"],"issues_detected")
        self.assertIn("advisory_caption_revisions",result["missing_expected_tables"])
        self.assertIn("advisory_caption_revision_history",result["missing_expected_indexes"])
        self.assertIn("advisory_draft_campaign_identity",result["missing_expected_indexes"])
        self.assertFalse(result["repair_performed"])

    def test_missing_generation_state_detected_without_disclosure(self):
        from cliplard.advisory_caption_generation import read_state
        with database(self.data) as conn:
            current,_,_=read_state(conn)
            conn.execute("DELETE FROM advisory_caption_generation")
        before=self.path.read_bytes()
        result=report(self.data)
        self.assertEqual(result["status"],"issues_detected")
        self.assertEqual(result["checks"]["schema_inventory"],"fail")
        self.assertEqual(result["missing_expected_tables"],[])
        self.assertNotIn(current,json.dumps(result))
        self.assertEqual(self.path.read_bytes(),before)

    def test_missing_recovery_slot_detected_without_disclosure(self):
        from cliplard.local_write_recovery import read_state
        with database(self.data) as conn:
            generation=read_state(conn)["metadata"]["generation"]
            conn.execute("DELETE FROM local_write_recovery WHERE kind='subtitle'")
        before=self.path.read_bytes()
        result=report(self.data)
        self.assertEqual(result["status"],"issues_detected")
        self.assertEqual(result["checks"]["schema_inventory"],"fail")
        self.assertNotIn(generation,json.dumps(result))
        self.assertEqual(self.path.read_bytes(),before)

    def test_foreign_key_violation_aggregate_only(self):
        with database(self.data):
            pass
        with contextlib.closing(sqlite3.connect(self.path)) as conn:
            conn.execute("PRAGMA foreign_keys=OFF")
            conn.execute("INSERT INTO media_runtime_attempts VALUES ('PRIVATE_FIXTURE',1,1,'running',NULL)")
            conn.commit()
        result=report(self.data)
        self.assertEqual(result["status"],"issues_detected")
        self.assertEqual(result["checks"]["foreign_keys"],"fail")
        self.assertEqual(result["foreign_key_issues_at_least"],1)
        self.assertNotIn("PRIVATE_FIXTURE",json.dumps(result))

    def test_corrupt_and_cli_do_not_mutate_or_echo(self):
        self.data.mkdir()
        self.path.write_bytes(b"PRIVATE_FIXTURE")
        with contextlib.redirect_stdout(io.StringIO()) as out,contextlib.redirect_stderr(io.StringIO()) as err:
            self.assertEqual(main(["--data-dir",str(self.data),"database-health"]),1)
            result=json.loads(out.getvalue())
            self.assertEqual(result["status"],"incomplete")
            self.assertNotIn("PRIVATE_FIXTURE",out.getvalue()+err.getvalue())
        self.assertEqual(self.path.read_bytes(),b"PRIVATE_FIXTURE")

    def test_literal_internal_prefix_keeps_similarly_named_objects(self):
        with database(self.data) as conn:
            conn.execute("CREATE TABLE sqliteXprivate_fixture (id INTEGER PRIMARY KEY)")
            conn.execute("CREATE TABLE SqliteYprivate_fixture (value TEXT UNIQUE)")
            conn.execute("CREATE VIEW SQLITEZprivate_fixture AS SELECT id FROM sqliteXprivate_fixture")
            # The UNIQUE constraint generates an actual sqlite_autoindex entry.
            self.assertGreater(conn.execute(
                "SELECT COUNT(*) FROM sqlite_schema WHERE name GLOB 'sqlite_autoindex_*'"
            ).fetchone()[0],0)
            # Reproduce the historical filter defect on this disposable database.
            old=conn.execute("SELECT name FROM sqlite_schema WHERE name NOT LIKE 'sqlite_%'").fetchall()
            self.assertFalse(any("private_fixture" in name.lower() for (name,) in old))
        before=self.path.read_bytes()
        result=report(self.data)
        self.assertEqual(result["status"],"issues_detected")
        self.assertEqual(result["checks"]["schema_inventory"],"fail")
        self.assertEqual(result["unexpected_object_count"],3)
        self.assertEqual(result["missing_expected_tables"],[])
        self.assertEqual(result["missing_expected_indexes"],[])
        self.assertEqual(result["checks"]["quick_check"],"pass")
        self.assertNotIn("private_fixture",json.dumps(result).lower())
        self.assertEqual(self.path.read_bytes(),before)

    def test_desktop_maintenance_modes_preserve_database(self):
        from cliplard.desktop_maintenance import report as review
        with database(self.data):
            pass
        before=self.path.read_bytes()
        for mode,cutoff,expected in (("health",None,"checks_passed"),("plans",None,"complete"),("retention",100,"complete")):
            with self.subTest(mode=mode):
                result=review(self.data,json.dumps({"mode":mode,"before_utc":cutoff}))
                self.assertEqual(result["report"]["status"],expected)
                self.assertTrue(result["read_only"])
                self.assertFalse(result["maintenance_performed"])
                self.assertFalse(result["publishing_enabled"])
        self.assertEqual(self.path.read_bytes(),before)

    def test_desktop_maintenance_invalid_and_missing(self):
        from cliplard.desktop_maintenance import report as review
        for raw in ('{"mode":"health","mode":"plans","before_utc":null}',
                    '{"mode":"retention","before_utc":true}',
                    '{"mode":"health","before_utc":0}',
                    '{"mode":"delete","before_utc":null}',
                    '{"mode":"plans","before_utc":null,"sql":"SELECT 1"}',"x"*513):
            with self.subTest(raw=raw),self.assertRaises(ValueError):
                review(self.data,raw)
        for mode,cutoff in (("health",None),("plans",None),("retention",0)):
            result=review(self.data,json.dumps({"mode":mode,"before_utc":cutoff}))
            self.assertEqual(result["report"]["status"],"missing")
        self.assertFalse(self.data.exists())

    def test_desktop_maintenance_retains_incomplete_report(self):
        from cliplard.desktop_maintenance import report as review
        self.data.mkdir()
        self.path.write_bytes(b"PRIVATE_FIXTURE")
        result=review(self.data,'{"mode":"health","before_utc":null}')
        self.assertEqual(result["report"]["status"],"incomplete")
        self.assertNotIn("PRIVATE_FIXTURE",json.dumps(result))
        self.assertEqual(self.path.read_bytes(),b"PRIVATE_FIXTURE")

    def test_staged_schema49_health_validates_all_six_slots_without_mutation(self):
        from cliplard import local_write_recovery as journal
        from cliplard.database_health import _report
        with database(self.data) as conn:
            with conn:
                conn.execute("BEGIN IMMEDIATE")
                journal.upgrade_49_locked(conn)
                conn.execute("PRAGMA user_version = 49")
            generation=journal.inspect(conn,six_kind=True)["caption"]["generation"]
        before=self.path.read_bytes()
        self.assertEqual(report(self.data)["status"],"incompatible")
        healthy=_report(self.data,six_kind=True)
        self.assertEqual(healthy["status"],"checks_passed")
        self.assertEqual(healthy["database_schema"],49)
        self.assertEqual(healthy["expected_database_schema"],49)
        self.assertNotIn(generation,json.dumps(healthy))
        self.assertEqual(self.path.read_bytes(),before)
        with contextlib.closing(sqlite3.connect(self.path)) as conn:
            with conn:
                conn.execute("DELETE FROM local_write_recovery WHERE kind='timeline'")
        before=self.path.read_bytes()
        damaged=_report(self.data,six_kind=True)
        self.assertEqual(damaged["status"],"issues_detected")
        self.assertEqual(damaged["checks"]["schema_inventory"],"fail")
        self.assertNotIn(generation,json.dumps(damaged))
        self.assertFalse(damaged["repair_performed"])
        self.assertEqual(self.path.read_bytes(),before)
