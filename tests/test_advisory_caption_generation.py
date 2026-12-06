"""Disposable installed generation tests; no user migration or deletion."""
from contextlib import closing
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from cliplard import advisory_caption_generation as fence
from cliplard.migrations import migrate,SCHEMA_VERSION


class CaptionGenerationTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.path=Path(self.temp.name)/"fixture.sqlite3"
        self.conn=sqlite3.connect(self.path,timeout=0.1)
        self.addCleanup(self.conn.close)
        self.conn.execute("PRAGMA trusted_schema=OFF")
        self.conn.execute("PRAGMA foreign_keys=ON")
        migrate(self.conn)
        self.assertEqual(self.conn.execute("PRAGMA user_version").fetchone(),(SCHEMA_VERSION,))
        self.assertEqual(SCHEMA_VERSION,46)
        self.original="a"*64
        self.selection="b"*64
        self.conn.execute("UPDATE advisory_caption_generation SET generation=? WHERE id=1",(self.original,))
        self.conn.commit()

    def test_staged_state_is_bounded_and_validated(self):
        with self.assertRaises(ValueError):
            fence.read_locked(self.conn)
        with self.conn:
            self.conn.execute("BEGIN")
            self.assertEqual(fence.read_locked(self.conn),(self.original,None,None))
            for values in ((2,"c"*64,None,None),(1,"c"*64,None,None)):
                with self.assertRaises(sqlite3.IntegrityError):
                    self.conn.execute("INSERT INTO advisory_caption_generation VALUES (?,?,?,?)",values)
            for value in ("A"*64,"x"*64,"a"*63,"a"*64+"\x00",b"a"*64,None):
                with self.assertRaises(sqlite3.IntegrityError):
                    self.conn.execute("UPDATE advisory_caption_generation SET generation=?",(value,))
            for previous,selection in ((self.original,self.selection),(None,self.selection),("c"*64,None)):
                with self.assertRaises(sqlite3.IntegrityError):
                    self.conn.execute("UPDATE advisory_caption_generation SET previous_generation=?,removed_selection_sha256=?",
                                      (previous,selection))
        self.assertEqual(self.conn.execute("PRAGMA user_version").fetchone(),(SCHEMA_VERSION,))

    def test_rotation_invalidates_old_generation_and_keeps_one_receipt(self):
        with self.conn:
            self.conn.execute("BEGIN IMMEDIATE")
            with patch.object(fence,"new_generation",return_value="c"*64):
                current=fence.advance_locked(self.conn,self.original,removed_selection_sha256=self.selection)
            self.assertEqual(fence.read_locked(self.conn),(current,self.original,self.selection))
        with self.conn:
            self.conn.execute("BEGIN IMMEDIATE")
            with self.assertRaisesRegex(ValueError,"generation changed"):
                fence.require_locked(self.conn,self.original)
            fence.require_locked(self.conn,current)
            with patch.object(fence,"new_generation",return_value="d"*64):
                latest=fence.advance_locked(self.conn,current,removed_selection_sha256="e"*64)
            self.assertEqual(fence.read_locked(self.conn),(latest,current,"e"*64))
            self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM advisory_caption_generation").fetchone()[0],1)
        self.assertEqual(self.conn.execute("PRAGMA foreign_key_check").fetchall(),[])

    def test_writer_serialization_and_rollback(self):
        with closing(sqlite3.connect(self.path,timeout=0.05)) as other:
            self.conn.execute("BEGIN IMMEDIATE")
            with patch.object(fence,"new_generation",return_value="c"*64):
                current=fence.advance_locked(self.conn,self.original,removed_selection_sha256=self.selection)
            with self.assertRaises(sqlite3.OperationalError):
                other.execute("BEGIN IMMEDIATE")
            self.conn.rollback()
            with other:
                other.execute("BEGIN IMMEDIATE")
                fence.require_locked(other,self.original)
                with patch.object(fence,"new_generation",return_value=current):
                    fence.advance_locked(other,self.original,removed_selection_sha256=self.selection)
            with self.conn:
                self.conn.execute("BEGIN IMMEDIATE")
                with self.assertRaisesRegex(ValueError,"generation changed"):
                    fence.require_locked(self.conn,self.original)
                self.assertEqual(fence.read_locked(self.conn),(current,self.original,self.selection))

    def test_restore_copy_rotation_does_not_modify_source(self):
        with self.conn:
            self.conn.execute("BEGIN IMMEDIATE")
            with patch.object(fence,"new_generation",return_value="c"*64):
                current=fence.advance_locked(self.conn,self.original,removed_selection_sha256=self.selection)
        with closing(sqlite3.connect(":memory:")) as copied:
            self.conn.backup(copied)
            with copied:
                copied.execute("BEGIN IMMEDIATE")
                self.assertEqual(fence.read_locked(copied),(current,self.original,self.selection))
                with patch.object(fence,"new_generation",return_value="d"*64):
                    rotated=fence.advance_locked(copied,current)
                self.assertEqual(fence.read_locked(copied),(rotated,None,None))
                with self.assertRaisesRegex(ValueError,"generation changed"):
                    fence.require_locked(copied,current)
        with self.conn:
            self.conn.execute("BEGIN")
            self.assertEqual(fence.read_locked(self.conn),(current,self.original,self.selection))

    def test_invalid_rotation_does_not_advance(self):
        with self.conn:
            self.conn.execute("BEGIN IMMEDIATE")
            for value in (self.original,"bad",None):
                with patch.object(fence,"new_generation",return_value=value),self.assertRaises(ValueError):
                    fence.advance_locked(self.conn,self.original,removed_selection_sha256=self.selection)
            with self.assertRaises(ValueError):
                fence.advance_locked(self.conn,self.original,removed_selection_sha256="bad")
            self.assertEqual(fence.read_locked(self.conn),(self.original,None,None))

    def test_v43_upgrade_initializes_once_and_preserves_records(self):
        self.conn.execute("DROP TABLE local_write_recovery")
        self.conn.execute("DROP TABLE long_window_execution_observations")
        self.conn.execute("DROP TABLE advisory_caption_generation")
        self.conn.execute("PRAGMA user_version=43")
        self.conn.execute("INSERT INTO source_videos VALUES ('fixture.mp4',1,2,'unverified')")
        self.conn.commit()
        migrate(self.conn)
        with self.conn:
            self.conn.execute("BEGIN")
            current,previous,selection=fence.read_locked(self.conn)
            self.assertIsNone(previous)
            self.assertIsNone(selection)
        migrate(self.conn)
        self.assertEqual(fence.read_state(self.conn),(current,None,None))
        self.assertEqual(self.conn.execute("SELECT * FROM source_videos").fetchall(),
                         [("fixture.mp4",1,2,"unverified")])

    def test_receipt_lookup_rejects_missing_or_invalid_state_and_caller_transaction(self):
        from cliplard.advisory_caption_retention import receipt
        with self.conn:
            self.conn.execute("BEGIN")
            with self.assertRaises(ValueError):
                receipt(self.conn,self.original,self.selection)
            self.assertTrue(self.conn.in_transaction)
        self.conn.execute("DELETE FROM advisory_caption_generation")
        self.conn.commit()
        with self.assertRaises(ValueError):
            receipt(self.conn,self.original,self.selection)
        self.assertFalse(self.conn.in_transaction)
        self.assertEqual(self.conn.execute("SELECT COUNT(*) FROM advisory_caption_generation").fetchone(),(0,))
