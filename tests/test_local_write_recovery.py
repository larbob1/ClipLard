"""Synthetic standalone journal fixtures, not production admission."""
from contextlib import closing
import hashlib
from pathlib import Path
import sqlite3
import tempfile
import unittest

from cliplard import local_write_recovery as journal


class LocalWriteRecoveryTests(unittest.TestCase):
    def setUp(self):
        temporary=tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.path=Path(temporary.name)/"journal.sqlite3"
        self.conn=sqlite3.connect(self.path)
        self.addCleanup(self.conn.close)
        with self.conn:
            self.conn.execute("BEGIN IMMEDIATE")
            journal.initialize_locked(self.conn)
        self.reference={"campaign_id":"a"*32,"candidate_id":"b"*32,"platform":"youtube",
                        "mode":"save","revision":1,"sha256":"c"*64,"base_sha256":"d"*64}

    def admit(self,reference=None,generation=None):
        return journal.admit(self.conn,"metadata",self.reference if reference is None else reference,
            expected_generation=generation or journal.inspect(self.conn)["metadata"]["generation"],admitted_at=20)

    def test_committed_admission_survives_reopen_and_rejects_second_writer(self):
        initial=journal.inspect(self.conn)["metadata"]["generation"]
        admitted=self.admit(generation=initial)
        self.assertNotEqual(admitted["generation"],initial)
        self.assertEqual(admitted["reference"],self.reference)
        self.assertFalse(self.conn.in_transaction)
        with closing(sqlite3.connect(self.path)) as second:
            self.assertEqual(journal.inspect(second)["metadata"],admitted)
            for generation in (initial,admitted["generation"]):
                with self.assertRaises(ValueError):
                    journal.admit(second,"metadata",self.reference,expected_generation=generation,admitted_at=21)
            self.assertEqual(journal.inspect(second)["metadata"],admitted)
        self.assertIsNone(journal.inspect(self.conn)["subtitle"]["reference"])

    def test_exact_reference_and_kind_validation(self):
        initial=journal.inspect(self.conn)
        for changed in ({"metadata":"private"},{"revision":True},{"sha256":"bad"},{"mode":"open"},{"candidate_id":[]},{"path":"fixture"}):
            with self.subTest(changed=changed),self.assertRaises(ValueError):
                self.admit({**self.reference,**changed})
        self.assertEqual(journal.inspect(self.conn),initial)
        subtitle={k:v for k,v in self.reference.items() if k not in ("candidate_id","platform")}
        subtitle.update(clip_id="e"*32,target_language="es")
        result=journal.admit(self.conn,"subtitle",subtitle,expected_generation=initial["subtitle"]["generation"],admitted_at=20)
        self.assertEqual(result["reference"],subtitle)
        self.assertIsNone(journal.inspect(self.conn)["metadata"]["reference"])
        with self.assertRaises(ValueError):
            journal.admit(self.conn,"draft",self.reference,expected_generation="a"*32,admitted_at=20)

    def test_missing_or_corrupt_inventory_fails_closed(self):
        initial=journal.inspect(self.conn)
        with self.conn:
            self.conn.execute("DELETE FROM local_write_recovery WHERE kind='subtitle'")
        with self.assertRaises(ValueError):
            journal.inspect(self.conn)
        with self.assertRaises(ValueError):
            self.admit(generation=initial["metadata"]["generation"])
        with closing(sqlite3.connect(":memory:")) as missing:
            with self.assertRaises(sqlite3.OperationalError):
                journal.inspect(missing)
            self.assertEqual(missing.execute("SELECT name FROM sqlite_schema").fetchall(),[])
            self.assertFalse(missing.in_transaction)

    def test_corrupt_record_and_rollback(self):
        initial=journal.inspect(self.conn)
        with self.assertRaises(ValueError):
            self.admit(generation="f"*32)
        self.assertEqual(journal.inspect(self.conn),initial)
        self.admit()
        with self.conn:
            raw=self.conn.execute("SELECT reference_json FROM local_write_recovery WHERE kind='metadata'").fetchone()[0]+" "
            self.conn.execute("UPDATE local_write_recovery SET reference_json=?,reference_sha256=? WHERE kind='metadata'",
                              (raw,hashlib.sha256(raw.encode()).hexdigest()))
        with self.assertRaises(ValueError):
            journal.inspect(self.conn)
        self.assertFalse(self.conn.in_transaction)
