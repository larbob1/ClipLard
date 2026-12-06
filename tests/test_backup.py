import contextlib
import io
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest

from cliplard.__main__ import main
from cliplard.backup import backup_database, restore_database, DB_NAME
from cliplard import advisory_caption_generation as fence
from cliplard.settings import read_settings, write_setting
from cliplard.storage import database


class BackupTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.data = self.root / "original"
        self.snapshot = self.root / "backup.sqlite3"
        with database(self.data) as conn:
            conn.execute("INSERT INTO source_videos VALUES ('fixture.mp4', 3, 4, 'unverified')")
            write_setting(conn, "gpu_busy_percent", 55)

    def test_backup_restore_preserves_data(self):
        backup_database(self.data, self.snapshot)
        with database(self.data) as conn:
            write_setting(conn, "gpu_busy_percent", 80)
        target = self.root / "restored"
        restore_database(self.snapshot, target)
        with database(target) as conn:
            self.assertEqual(read_settings(conn)["gpu_busy_percent"], 55)
            self.assertEqual(conn.execute("SELECT * FROM source_videos").fetchone(),
                             ("fixture.mp4", 3, 4, "unverified"))
        with database(self.data) as conn:
            self.assertEqual(read_settings(conn)["gpu_busy_percent"], 80)

    def test_missing_draft_table_rejects_current_schema_backup(self):
        with database(self.data) as conn:
            conn.execute("DROP TABLE advisory_caption_revisions")
            conn.execute("DROP INDEX advisory_draft_campaign_identity")
            conn.execute("DROP TABLE advisory_edit_drafts")
        with self.assertRaises((sqlite3.Error,ValueError)):
            backup_database(self.data,self.snapshot)
        self.assertFalse(self.snapshot.exists())

    def test_missing_caption_revision_table_rejects_current_schema_backup(self):
        with database(self.data) as conn:
            conn.execute("DROP TABLE advisory_caption_revisions")
        with self.assertRaises((sqlite3.Error,ValueError)):
            backup_database(self.data,self.snapshot)
        self.assertFalse(self.snapshot.exists())

    def test_generation_rotation_only_in_restored_copy(self):
        with database(self.data) as conn:
            current,_,_=fence.read_state(conn)
            conn.execute("BEGIN IMMEDIATE")
            current=fence.advance_locked(conn,current,removed_selection_sha256="a"*64)
        backup_database(self.data,self.snapshot)
        before=self.snapshot.read_bytes()
        with contextlib.closing(sqlite3.connect(self.snapshot)) as conn:
            saved=fence.read_state(conn)
        target=self.root/"restored"
        restore_database(self.snapshot,target)
        with contextlib.closing(sqlite3.connect(target/DB_NAME)) as conn:
            rotated=fence.read_state(conn)
            self.assertNotEqual(rotated[0],current)
            self.assertEqual(rotated[1:],(None,None))
        with database(self.data) as conn:
            self.assertEqual(fence.read_state(conn),saved)
        self.assertEqual(self.snapshot.read_bytes(),before)

    def test_missing_generation_row_rejects_backup(self):
        with database(self.data) as conn:
            conn.execute("DELETE FROM advisory_caption_generation")
        with self.assertRaises(ValueError):
            backup_database(self.data,self.snapshot)
        self.assertFalse(self.snapshot.exists())

    def test_generation_rotation_failure_cleans_only_new_destination(self):
        from unittest.mock import patch
        backup_database(self.data,self.snapshot)
        before=self.snapshot.read_bytes()
        target=self.root/"restored"
        with patch.object(fence,"new_generation",return_value="invalid"),self.assertRaises(ValueError):
            restore_database(self.snapshot,target)
        self.assertFalse(target.exists())
        self.assertEqual(self.snapshot.read_bytes(),before)

    def test_recovery_restore_preserves_intent_and_rotates_generations(self):
        from cliplard import local_write_recovery as journal
        reference={"campaign_id":"a"*32,"candidate_id":"b"*32,"platform":"youtube",
                   "mode":"save","revision":1,"sha256":"c"*64,"base_sha256":"d"*64}
        with database(self.data) as conn:
            initial=journal.inspect(conn)
            journal.admit(conn,"metadata",reference,expected_generation=initial["metadata"]["generation"],admitted_at=20)
            admitted=journal.inspect(conn)
        backup_database(self.data,self.snapshot)
        before=self.snapshot.read_bytes()
        target=self.root/"restored"
        restore_database(self.snapshot,target)
        with database(target) as conn:
            restored=journal.inspect(conn)
        for kind in journal.KINDS_48:
            self.assertNotEqual(restored[kind]["generation"],admitted[kind]["generation"])
            self.assertEqual({k:v for k,v in restored[kind].items() if k not in ("generation","phase")},
                             {k:v for k,v in admitted[kind].items() if k not in ("generation","phase")})
            self.assertEqual(restored[kind]["phase"],"spent" if admitted[kind]["reference"] is not None else "idle")
        with database(self.data) as conn:
            self.assertEqual(journal.inspect(conn),admitted)
        self.assertEqual(self.snapshot.read_bytes(),before)

    def test_missing_recovery_slot_rejects_backup(self):
        with database(self.data) as conn:
            conn.execute("DELETE FROM local_write_recovery WHERE kind='subtitle'")
        with self.assertRaises(ValueError):
            backup_database(self.data,self.snapshot)
        self.assertFalse(self.snapshot.exists())

    def test_backup_never_overwrites(self):
        self.snapshot.write_bytes(b"keep me")
        with self.assertRaises(FileExistsError):
            backup_database(self.data, self.snapshot)
        self.assertEqual(self.snapshot.read_bytes(), b"keep me")

    def test_restore_never_overwrites_existing_directory(self):
        backup_database(self.data, self.snapshot)
        with self.assertRaises(FileExistsError):
            restore_database(self.snapshot, self.data)
        with database(self.data) as conn:
            self.assertEqual(read_settings(conn)["gpu_busy_percent"], 55)

    def test_corrupt_snapshot_rejected(self):
        self.snapshot.write_bytes(b"not a database")
        target = self.root / "restored"
        with self.assertRaises((sqlite3.Error, ValueError)):
            restore_database(self.snapshot, target)
        self.assertFalse(target.exists())

    def test_missing_source_not_created(self):
        missing = self.root / "missing"
        with self.assertRaises(FileNotFoundError):
            backup_database(missing, self.snapshot)
        self.assertFalse(missing.exists())
        self.assertFalse(self.snapshot.exists())

    def test_cli_roundtrip(self):
        with contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(main(["--data-dir", str(self.data), "backup", str(self.snapshot)]), 0)
            self.assertTrue(json.loads(out.getvalue())["backup_created"])
        with contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(main(["restore", str(self.snapshot), str(self.root / "restored")]), 0)
            self.assertTrue(json.loads(out.getvalue())["restored_to_new_directory"])

    def test_staged_schema49_backup_and_restore_preserve_all_six_slots(self):
        from cliplard import local_write_recovery as journal
        from cliplard.backup import _copy_snapshot
        reference={"campaign_id":"a"*32,"candidate_id":"b"*32,"operation":"approve",
                   "revision":1,"sha256":"c"*64,"base_sha256":"d"*64,"plan_sha256":None}
        with database(self.data) as conn:
            with conn:
                conn.execute("BEGIN IMMEDIATE")
                journal.upgrade_49_locked(conn)
                conn.execute("PRAGMA user_version = 49")
                journal._admit_locked(conn,"caption",reference,
                    expected_generation=journal.read_locked(conn,six_kind=True)["caption"]["generation"],
                    admitted_at=20,six_kind=True)
            original=journal.inspect(conn,six_kind=True)
        source=self.data/DB_NAME
        before=source.read_bytes()
        with self.assertRaises(ValueError):
            backup_database(self.data,self.snapshot)
        self.assertFalse(self.snapshot.exists())
        _copy_snapshot(source,self.snapshot,six_kind=True)
        snapshot_bytes=self.snapshot.read_bytes()
        with contextlib.closing(sqlite3.connect(self.snapshot)) as conn:
            self.assertEqual(journal.inspect(conn,six_kind=True),original)
        restored=self.root/"restored.sqlite3"
        _copy_snapshot(self.snapshot,restored,rotate_generation=True,six_kind=True)
        with contextlib.closing(sqlite3.connect(restored)) as conn:
            result=journal.inspect(conn,six_kind=True)
            self.assertEqual(read_settings(conn)["gpu_busy_percent"],55)
            self.assertEqual(conn.execute("PRAGMA user_version").fetchone()[0],49)
        old={r["generation"] for r in original.values()}
        self.assertEqual(len({r["generation"] for r in result.values()}),6)
        for kind in journal.KINDS_49:
            self.assertNotIn(result[kind]["generation"],old)
            self.assertEqual(result[kind],{**original[kind],"generation":result[kind]["generation"],
                "phase":"spent" if original[kind]["reference"] is not None else "idle"})
        self.assertEqual(source.read_bytes(),before)
        self.assertEqual(self.snapshot.read_bytes(),snapshot_bytes)
        with contextlib.closing(sqlite3.connect(restored)) as conn:
            with conn:
                conn.execute("DELETE FROM local_write_recovery WHERE kind='timeline'")
        invalid=self.root/"invalid.sqlite3"
        with self.assertRaises(ValueError):
            _copy_snapshot(restored,invalid,six_kind=True)
        self.assertFalse(invalid.exists())
