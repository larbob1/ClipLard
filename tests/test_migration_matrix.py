"""Exercise genuine migration prefixes and rollback in disposable SQLite files.

Historical prefixes are replayed from the current migration trace, not claimed
to be independently archived historical releases. No production fault hook.
"""
from contextlib import closing
from pathlib import Path
import re
import sqlite3
import tempfile
import unittest

from cliplard.migrations import migrate, SCHEMA_VERSION
from cliplard.database_health import TABLES, INDEXES, EXPECTED_SCHEMA_VERSION


_VERSION=re.compile(r"PRAGMA user_version\s*=\s*(\d+)",re.I)


class FaultConnection(sqlite3.Connection):
    fail_after=None

    def execute(self,sql,parameters=()):
        result=super().execute(sql,parameters)
        version=_VERSION.fullmatch(sql.strip())
        if version and int(version.group(1))==self.fail_after:
            raise sqlite3.OperationalError("Synthetic fault after schema step")
        return result


def _open(path):
    conn=sqlite3.connect(path,factory=FaultConnection)
    conn.execute("PRAGMA foreign_keys=ON")
    return conn


def _snapshot(conn):
    return (conn.execute("PRAGMA user_version").fetchone()[0],
            conn.execute("SELECT type,name,tbl_name,sql FROM sqlite_schema ORDER BY type,name").fetchall(),
            list(conn.iterdump()))


class MigrationMatrixTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        statements=[]
        with closing(_open(":memory:")) as conn:
            conn.set_trace_callback(statements.append)
            migrate(conn)
            conn.set_trace_callback(None)
            cls.final_schema=_snapshot(conn)[1]
        cls.prefixes={0:[]}
        prefix=[]
        for statement in statements:
            if statement.strip().upper() in ("BEGIN IMMEDIATE","COMMIT"):
                continue
            prefix.append(statement)
            version=_VERSION.fullmatch(statement.strip())
            if version:
                cls.prefixes[int(version.group(1))]=prefix.copy()

    def fixture(self,conn,version):
        if version==0:
            # Original unversioned layout, including an existing source record.
            conn.execute("""CREATE TABLE source_videos (
                path TEXT PRIMARY KEY,size_bytes INTEGER NOT NULL,
                mtime_ns INTEGER NOT NULL,rights_status TEXT NOT NULL DEFAULT 'unverified'
                CHECK (rights_status IN ('unverified','approved','revoked')))""")
        else:
            conn.execute("BEGIN IMMEDIATE")
            for statement in self.prefixes[version]:
                conn.execute(statement)
        conn.execute("INSERT INTO source_videos VALUES ('fixture.mp4',123,456,'approved')")
        if version>=2:
            conn.execute("INSERT INTO settings VALUES ('gpu_busy_percent','55')")
        if version>=3:
            conn.execute("INSERT INTO campaigns(id,name) VALUES (?,?)",("a"*32,"Fixture"))
        conn.commit()

    def verify_records(self,conn,version):
        self.assertEqual(conn.execute("SELECT * FROM source_videos").fetchall(),
                         [("fixture.mp4",123,456,"approved")])
        if version>=2:
            self.assertEqual(conn.execute("SELECT * FROM settings").fetchall(),
                             [("gpu_busy_percent","55")])
        if version>=3:
            self.assertEqual(conn.execute("SELECT id,name,paused FROM campaigns").fetchall(),
                             [("a"*32,"Fixture",1)])

    def test_every_historical_prefix_upgrades_and_is_idempotent(self):
        self.assertEqual(set(self.prefixes),set(range(SCHEMA_VERSION+1)))
        with tempfile.TemporaryDirectory() as tmp:
            for version in range(SCHEMA_VERSION+1):
                with self.subTest(version=version):
                    path=Path(tmp)/("upgrade-%d.db"%version)
                    with closing(_open(path)) as conn:
                        self.fixture(conn,version)
                    with closing(_open(path)) as conn:
                        migrate(conn)
                        self.assertEqual(conn.execute("PRAGMA user_version").fetchone()[0],SCHEMA_VERSION)
                        self.verify_records(conn,version)
                        self.assertEqual(conn.execute("PRAGMA foreign_key_check").fetchall(),[])
                        self.assertEqual(conn.execute("PRAGMA quick_check").fetchall(),[("ok",)])
                        before=_snapshot(conn)
                        migrate(conn)
                        self.assertEqual(_snapshot(conn),before)

    def test_fault_after_each_schema_step_rolls_back_all_prior_work(self):
        with tempfile.TemporaryDirectory() as tmp:
            for step in range(1,SCHEMA_VERSION+1):
                with self.subTest(step=step):
                    path=Path(tmp)/("fault-%d.db"%step)
                    with closing(_open(path)) as conn:
                        self.fixture(conn,0)
                        before=_snapshot(conn)
                        conn.fail_after=step
                        with self.assertRaisesRegex(sqlite3.OperationalError,"Synthetic fault"):
                            migrate(conn)
                        self.assertFalse(conn.in_transaction)
                    with closing(_open(path)) as conn:
                        self.assertEqual(_snapshot(conn),before)
                        migrate(conn)
                        self.verify_records(conn,0)
                        self.assertEqual(conn.execute("PRAGMA user_version").fetchone()[0],SCHEMA_VERSION)

    def test_final_step_failure_preserves_each_historical_prefix(self):
        with tempfile.TemporaryDirectory() as tmp:
            for version in range(1,SCHEMA_VERSION):
                with self.subTest(version=version):
                    path=Path(tmp)/("historical-%d.db"%version)
                    with closing(_open(path)) as conn:
                        self.fixture(conn,version)
                        before=_snapshot(conn)
                        conn.fail_after=SCHEMA_VERSION
                        with self.assertRaises(sqlite3.OperationalError):
                            migrate(conn)
                        self.assertFalse(conn.in_transaction)
                    with closing(_open(path)) as conn:
                        self.assertEqual(_snapshot(conn),before)
                        migrate(conn)
                        self.verify_records(conn,version)
                        self.assertEqual(conn.execute("PRAGMA user_version").fetchone()[0],SCHEMA_VERSION)

    def test_real_ddl_conflict_rolls_back_new_table_and_preserves_existing_index(self):
        with closing(_open(":memory:")) as conn:
            self.fixture(conn,38)
            conn.execute("CREATE INDEX media_runtime_started ON source_videos(size_bytes)")
            conn.commit()
            before=_snapshot(conn)
            with self.assertRaises(sqlite3.OperationalError):
                migrate(conn)
            self.assertFalse(conn.in_transaction)
            self.assertEqual(_snapshot(conn),before)

    def test_schema_40_table_conflict_rolls_back_without_mutation(self):
        with closing(_open(":memory:")) as conn:
            self.fixture(conn,39)
            conn.execute("CREATE TABLE long_window_attempt_evidence (fixture TEXT)")
            conn.execute("INSERT INTO long_window_attempt_evidence VALUES ('keep')")
            conn.commit()
            before=_snapshot(conn)
            with self.assertRaises(sqlite3.OperationalError):
                migrate(conn)
            self.assertFalse(conn.in_transaction)
            self.assertEqual(_snapshot(conn),before)

    def test_schema_41_conflict_rolls_back_parent_index_and_preserves_prefix(self):
        with closing(_open(":memory:")) as conn:
            self.fixture(conn,40)
            conn.execute("CREATE TABLE advisory_clip_lineage (fixture TEXT)")
            conn.execute("INSERT INTO advisory_clip_lineage VALUES ('keep')")
            conn.commit()
            before=_snapshot(conn)
            with self.assertRaises(sqlite3.OperationalError):
                migrate(conn)
            self.assertFalse(conn.in_transaction)
            self.assertEqual(_snapshot(conn),before)

    def test_schema_42_conflict_rolls_back_parent_index_and_preserves_prefix(self):
        with closing(_open(":memory:")) as conn:
            self.fixture(conn,41)
            conn.execute("CREATE TABLE advisory_edit_drafts (fixture TEXT)")
            conn.execute("INSERT INTO advisory_edit_drafts VALUES ('keep')")
            conn.commit()
            before=_snapshot(conn)
            with self.assertRaises(sqlite3.OperationalError):
                migrate(conn)
            self.assertFalse(conn.in_transaction)
            self.assertEqual(_snapshot(conn),before)

    def test_schema_43_late_index_conflict_rolls_back_and_preserves_prefix(self):
        with closing(_open(":memory:")) as conn:
            self.fixture(conn,42)
            conn.execute("CREATE INDEX advisory_caption_revision_history ON source_videos(size_bytes)")
            conn.commit()
            before=_snapshot(conn)
            with self.assertRaises(sqlite3.OperationalError):
                migrate(conn)
            self.assertFalse(conn.in_transaction)
            self.assertEqual(_snapshot(conn),before)

    def test_schema_44_conflict_rolls_back_and_preserves_prefix(self):
        with closing(_open(":memory:")) as conn:
            self.fixture(conn,43)
            conn.execute("CREATE TABLE advisory_caption_generation (fixture TEXT)")
            conn.execute("INSERT INTO advisory_caption_generation VALUES ('keep')")
            conn.commit()
            before=_snapshot(conn)
            with self.assertRaises(sqlite3.OperationalError):
                migrate(conn)
            self.assertFalse(conn.in_transaction)
            self.assertEqual(_snapshot(conn),before)

    def test_schema_45_conflict_rolls_back_and_preserves_prefix(self):
        with closing(_open(":memory:")) as conn:
            self.fixture(conn,44)
            conn.execute("CREATE TABLE long_window_execution_observations (fixture TEXT)")
            conn.execute("INSERT INTO long_window_execution_observations VALUES ('keep')")
            conn.commit()
            before=_snapshot(conn)
            with self.assertRaises(sqlite3.OperationalError):
                migrate(conn)
            self.assertFalse(conn.in_transaction)
            self.assertEqual(_snapshot(conn),before)

    def test_schema_46_conflict_rolls_back_and_preserves_prefix(self):
        with closing(_open(":memory:")) as conn:
            self.fixture(conn,45)
            conn.execute("CREATE TABLE local_write_recovery (fixture TEXT)")
            conn.execute("INSERT INTO local_write_recovery VALUES ('keep')")
            conn.commit()
            before=_snapshot(conn)
            with self.assertRaises(sqlite3.OperationalError):
                migrate(conn)
            self.assertFalse(conn.in_transaction)
            self.assertEqual(_snapshot(conn),before)

    def test_schema_47_invalid_legacy_journal_rolls_back(self):
        with closing(_open(":memory:")) as conn:
            self.fixture(conn,46)
            conn.execute("DELETE FROM local_write_recovery WHERE kind='subtitle'")
            conn.commit()
            before=_snapshot(conn)
            with self.assertRaises(ValueError):
                migrate(conn)
            self.assertEqual(_snapshot(conn),before)

    def test_future_version_and_caller_transaction_not_mutated(self):
        with closing(_open(":memory:")) as conn:
            self.fixture(conn,SCHEMA_VERSION)
            conn.execute("PRAGMA user_version="+str(SCHEMA_VERSION+1))
            before=_snapshot(conn)
            with self.assertRaises(sqlite3.OperationalError):
                migrate(conn)
            self.assertEqual(_snapshot(conn),before)
            conn.execute("PRAGMA user_version="+str(SCHEMA_VERSION))
            conn.execute("BEGIN")
            conn.execute("UPDATE source_videos SET size_bytes=999")
            with self.assertRaises(sqlite3.OperationalError):
                migrate(conn)
            self.assertTrue(conn.in_transaction)
            self.assertEqual(conn.execute("SELECT size_bytes FROM source_videos").fetchone()[0],999)
            conn.rollback()
            self.verify_records(conn,SCHEMA_VERSION)

    def test_health_inventory_matches_fresh_migration(self):
        self.assertEqual(EXPECTED_SCHEMA_VERSION,SCHEMA_VERSION)
        actual={(kind,name) for kind,name,_,_ in self.final_schema if not name.startswith("sqlite_")}
        expected={("table",name) for name in TABLES}|{("index",name) for name in INDEXES}
        self.assertEqual(actual,expected)

    def test_staged_schema48_full_database_prefix_preserves_records_and_rolls_back(self):
        from cliplard import local_write_recovery as journal
        with closing(_open(":memory:")) as conn:
            self.fixture(conn,47)
            reference={"campaign_id":"a"*32,"candidate_id":"b"*32,"platform":"youtube",
                       "mode":"save","revision":1,"sha256":"c"*64,"base_sha256":"d"*64}
            initial=journal.inspect(conn,expanded=False)
            journal.admit(conn,"metadata",reference,expected_generation=initial["metadata"]["generation"],admitted_at=20,expanded=False)
            before=_snapshot(conn)
            conn.fail_after=48
            with self.assertRaisesRegex(sqlite3.OperationalError,"Synthetic fault"):
                with conn:
                    conn.execute("BEGIN IMMEDIATE")
                    journal.upgrade_48_locked(conn)
                    conn.execute("PRAGMA user_version = 48")
            self.assertEqual(_snapshot(conn),before)
            conn.fail_after=None
            with conn:
                conn.execute("BEGIN IMMEDIATE")
                journal.upgrade_48_locked(conn)
                conn.execute("PRAGMA user_version = 48")
            after=journal._read_state(conn,legacy=False,expanded=True)
            self.assertEqual(after["metadata"]["reference"],reference)
            self.assertEqual(after["metadata"]["phase"],"spent")
            self.assertEqual(after["draft"]["phase"],"idle")
            self.assertEqual(after["reservation"]["phase"],"idle")
            self.verify_records(conn,47)
            self.assertEqual(conn.execute("PRAGMA quick_check").fetchall(),[("ok",)])
            self.assertEqual(conn.execute("PRAGMA foreign_key_check").fetchall(),[])
            self.assertEqual({(row[0],row[1]) for row in _snapshot(conn)[1]},
                             {(row[0],row[1]) for row in before[1]})
            # Explicit historical reader preserves the schema-48 snapshot.
            self.assertEqual(journal.inspect(conn,six_kind=False),after)
            migrate(conn)
            self.assertEqual(conn.execute("PRAGMA user_version").fetchone()[0],49)
            self.assertEqual(journal.inspect(conn)["metadata"]["reference"],reference)

    def test_staged_schema49_full_database_prefix_and_rollback(self):
        from cliplard import local_write_recovery as journal
        with closing(_open(":memory:")) as conn:
            self.fixture(conn,48)
            reference={"campaign_id":"a"*32,"candidate_id":"b"*32,"platform":"youtube",
                       "mode":"save","revision":1,"sha256":"c"*64,"base_sha256":"d"*64}
            initial=journal.inspect(conn,six_kind=False)
            journal.admit(conn,"metadata",reference,expected_generation=initial["metadata"]["generation"],admitted_at=20,six_kind=False)
            old=journal.inspect(conn,six_kind=False)
            before=_snapshot(conn)
            conn.fail_after=49
            with self.assertRaisesRegex(sqlite3.OperationalError,"Synthetic fault"):
                with conn:
                    conn.execute("BEGIN IMMEDIATE")
                    journal.upgrade_49_locked(conn)
                    conn.execute("PRAGMA user_version = 49")
            self.assertEqual(_snapshot(conn),before)
            conn.fail_after=None
            with conn:
                conn.execute("BEGIN IMMEDIATE")
                journal.upgrade_49_locked(conn)
                conn.execute("PRAGMA user_version = 49")
            after=journal.inspect(conn,six_kind=True)
            for kind in journal.KINDS_48:
                self.assertNotIn(after[kind]["generation"],{row["generation"] for row in old.values()})
                self.assertEqual(after[kind],{**old[kind],"generation":after[kind]["generation"],
                    "phase":"spent" if old[kind]["reference"] is not None else "idle"})
            for kind in ("timeline","caption"):
                self.assertEqual(after[kind]["phase"],"idle")
            self.verify_records(conn,48)
            self.assertEqual(conn.execute("PRAGMA quick_check").fetchall(),[("ok",)])
            self.assertEqual(conn.execute("PRAGMA foreign_key_check").fetchall(),[])
            self.assertEqual({(row[0],row[1]) for row in _snapshot(conn)[1]},
                             {(row[0],row[1]) for row in before[1]})
            # Current production migration is idempotent at schema 49.
            staged=_snapshot(conn)
            migrate(conn)
            self.assertEqual(_snapshot(conn),staged)
            self.assertEqual(journal.inspect(conn),after)
