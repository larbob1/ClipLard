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
            journal.initialize_46_locked(self.conn)
            journal.upgrade_47_locked(self.conn)
        self.reference={"campaign_id":"a"*32,"candidate_id":"b"*32,"platform":"youtube",
                        "mode":"save","revision":1,"sha256":"c"*64,"base_sha256":"d"*64}

    def admit(self,reference=None,generation=None):
        return journal.admit(self.conn,"metadata",self.reference if reference is None else reference,
            expected_generation=generation or journal.inspect(self.conn,expanded=False)["metadata"]["generation"],admitted_at=20,expanded=False)

    def test_committed_admission_survives_reopen_and_rejects_second_writer(self):
        initial=journal.inspect(self.conn,expanded=False)["metadata"]["generation"]
        admitted=self.admit(generation=initial)
        self.assertNotEqual(admitted["generation"],initial)
        self.assertEqual(admitted["reference"],self.reference)
        self.assertFalse(self.conn.in_transaction)
        with closing(sqlite3.connect(self.path)) as second:
            self.assertEqual(journal.inspect(second,expanded=False)["metadata"],admitted)
            for generation in (initial,admitted["generation"]):
                with self.assertRaises(ValueError):
                    journal.admit(second,"metadata",self.reference,expected_generation=generation,admitted_at=21,expanded=False)
            self.assertEqual(journal.inspect(second,expanded=False)["metadata"],admitted)
        self.assertIsNone(journal.inspect(self.conn,expanded=False)["subtitle"]["reference"])

    def test_exact_reference_and_kind_validation(self):
        initial=journal.inspect(self.conn,expanded=False)
        for changed in ({"metadata":"private"},{"revision":True},{"sha256":"bad"},{"mode":"open"},{"candidate_id":[]},{"path":"fixture"}):
            with self.subTest(changed=changed),self.assertRaises(ValueError):
                self.admit({**self.reference,**changed})
        self.assertEqual(journal.inspect(self.conn,expanded=False),initial)
        subtitle={k:v for k,v in self.reference.items() if k not in ("candidate_id","platform")}
        subtitle.update(clip_id="e"*32,target_language="es")
        result=journal.admit(self.conn,"subtitle",subtitle,expected_generation=initial["subtitle"]["generation"],admitted_at=20,expanded=False)
        self.assertEqual(result["reference"],subtitle)
        self.assertIsNone(journal.inspect(self.conn,expanded=False)["metadata"]["reference"])
        with self.assertRaises(ValueError):
            journal.admit(self.conn,"draft",self.reference,expected_generation="a"*32,admitted_at=20,expanded=False)

    def test_missing_or_corrupt_inventory_fails_closed(self):
        initial=journal.inspect(self.conn,expanded=False)
        with self.conn:
            self.conn.execute("DELETE FROM local_write_recovery WHERE kind='subtitle'")
        with self.assertRaises(ValueError):
            journal.inspect(self.conn,expanded=False)
        with self.assertRaises(ValueError):
            self.admit(generation=initial["metadata"]["generation"])
        with closing(sqlite3.connect(":memory:")) as missing:
            with self.assertRaises(ValueError):
                journal.inspect(missing,expanded=False)
            self.assertEqual(missing.execute("SELECT name FROM sqlite_schema").fetchall(),[])
            self.assertFalse(missing.in_transaction)

    def test_corrupt_record_and_rollback(self):
        initial=journal.inspect(self.conn,expanded=False)
        with self.assertRaises(ValueError):
            self.admit(generation="f"*32)
        self.assertEqual(journal.inspect(self.conn,expanded=False),initial)
        self.admit()
        with self.conn:
            raw=self.conn.execute("SELECT reference_json FROM local_write_recovery WHERE kind='metadata'").fetchone()[0]+" "
            self.conn.execute("UPDATE local_write_recovery SET reference_json=?,reference_sha256=? WHERE kind='metadata'",
                              (raw,hashlib.sha256(raw.encode()).hexdigest()))
        with self.assertRaises(ValueError):
            journal.inspect(self.conn,expanded=False)
        self.assertFalse(self.conn.in_transaction)

    def fenced(self,record,reference=None,kind="metadata"):
        return journal.fenced_database_write(self.conn,kind,
            record["reference"] if reference is None else reference,
            generation=record["generation"],admitted_at=record["admitted_at"],expanded=False)

    def test_fenced_write_commits_only_database_body_and_preserves_intent(self):
        self.conn.execute("CREATE TABLE fixture_mutations (value TEXT)")
        admitted=self.admit()
        before=journal.inspect(self.conn,expanded=False)
        with self.fenced(admitted) as writer:
            self.assertIs(writer,self.conn)
            self.assertTrue(writer.in_transaction)
            writer.execute("INSERT INTO fixture_mutations VALUES ('fixture')")
            with closing(sqlite3.connect(self.path,timeout=0)) as other:
                with self.assertRaises(sqlite3.OperationalError):
                    other.execute("BEGIN IMMEDIATE")
                self.assertFalse(other.in_transaction)
        self.assertFalse(self.conn.in_transaction)
        with closing(sqlite3.connect(self.path)) as other:
            self.assertEqual(other.execute("SELECT value FROM fixture_mutations").fetchall(),[("fixture",)])
            before["metadata"]["phase"]="spent"
            self.assertEqual(journal.inspect(other,expanded=False),before)
            with self.assertRaises(ValueError),journal.fenced_database_write(other,"metadata",self.reference,generation=admitted["generation"],admitted_at=20,expanded=False):
                self.fail("Admission executed twice")

    def test_fence_rejects_wrong_identity_and_delayed_writer(self):
        admitted=self.admit()
        for changed in ({"generation":"f"*32},{"admitted_at":21},
                        {"reference":{**self.reference,"revision":2}},
                        {"reference":{**self.reference,"mode":"approve"}}):
            with self.subTest(changed=changed),self.assertRaises(ValueError):
                with self.fenced({**admitted,**changed}):
                    self.fail("Invalid fence admitted body")
            self.assertFalse(self.conn.in_transaction)
        # Simulate a generation rotation in a disposable database only.
        with closing(sqlite3.connect(self.path)) as other:
            with other:
                other.execute("BEGIN IMMEDIATE")
                journal.rotate_restored_locked(other,expanded=False)
        fresh=journal.inspect(self.conn,expanded=False)["metadata"]
        self.assertNotEqual(fresh["generation"],admitted["generation"])
        self.assertEqual(fresh["reference"],admitted["reference"])
        with self.assertRaises(ValueError),self.fenced(admitted):
            self.fail("Delayed writer entered body")
        self.assertEqual(fresh["phase"],"spent")
        with self.assertRaises(ValueError),self.fenced(fresh):
            self.fail("Restored intent was re-executable")

    def test_fenced_body_failure_rolls_back_but_retains_admitted_intent(self):
        self.conn.execute("CREATE TABLE fixture_mutations (value TEXT)")
        admitted=self.admit()
        before=journal.inspect(self.conn,expanded=False)
        with self.assertRaisesRegex(RuntimeError,"fixture failure"):
            with self.fenced(admitted) as writer:
                writer.execute("INSERT INTO fixture_mutations VALUES ('fixture')")
                raise RuntimeError("fixture failure")
        self.assertEqual(self.conn.execute("SELECT * FROM fixture_mutations").fetchall(),[])
        before["metadata"]["phase"]="spent"
        self.assertEqual(journal.inspect(self.conn,expanded=False),before)
        with self.assertRaises(ValueError):
            with self.fenced(admitted) as writer:
                self.fail("Failed admission executed twice")
        self.assertEqual(self.conn.execute("SELECT * FROM fixture_mutations").fetchall(),[])
        self.assertEqual(journal.inspect(self.conn,expanded=False),before)

    def test_fence_refuses_existing_transaction_without_rolling_it_back(self):
        admitted=self.admit()
        self.conn.execute("BEGIN")
        with self.assertRaises(ValueError),self.fenced(admitted):
            self.fail("Nested writer entered body")
        self.assertTrue(self.conn.in_transaction)
        self.conn.rollback()
        self.assertEqual(journal.inspect(self.conn,expanded=False)["metadata"],admitted)

    def test_fenced_body_journal_tampering_rolls_back_without_replay(self):
        admitted=self.admit()
        with self.assertRaises(ValueError),self.fenced(admitted) as writer:
            writer.execute("DELETE FROM local_write_recovery WHERE kind='subtitle'")
        after=journal.inspect(self.conn,expanded=False)
        self.assertEqual(after["metadata"],{**admitted,"phase":"spent"})
        self.assertIsNone(after["subtitle"]["reference"])

    def test_schema46_upgrade_conservatively_preserves_old_intent(self):
        with closing(sqlite3.connect(":memory:")) as conn:
            with conn:
                conn.execute("BEGIN IMMEDIATE")
                journal.initialize_46_locked(conn)
                raw=journal.drafts._json(self.reference)
                conn.execute("UPDATE local_write_recovery SET reference_json=?,reference_sha256=?,admitted_at=20 WHERE kind='metadata'",
                             (raw,hashlib.sha256(raw.encode()).hexdigest()))
                before=journal._read_state(conn,legacy=True)
                journal.upgrade_47_locked(conn)
            self.assertEqual(journal.inspect(conn,expanded=False),before)
            self.assertEqual(before["metadata"]["phase"],"spent")
            with self.assertRaises(ValueError),journal.fenced_database_write(conn,"metadata",self.reference,
                generation=before["metadata"]["generation"],admitted_at=20,expanded=False):
                self.fail("Legacy intent executed")

    def test_admission_generation_must_advance(self):
        from types import SimpleNamespace
        from unittest.mock import patch
        before=journal.inspect(self.conn,expanded=False)
        generation=before["metadata"]["generation"]
        with patch.object(journal.uuid,"uuid4",return_value=SimpleNamespace(hex=generation)):
            with self.assertRaisesRegex(ValueError,"did not advance"):
                self.admit(generation=generation)
        self.assertEqual(journal.inspect(self.conn,expanded=False),before)
        self.assertFalse(self.conn.in_transaction)

    def test_staged_schema48_migration_preserves_evidence_and_fences_old_generations(self):
        initial=journal.inspect(self.conn,expanded=False)
        first=self.admit()
        subtitle={k:v for k,v in self.reference.items() if k not in ("candidate_id","platform")}
        subtitle.update(clip_id="e"*32,target_language="es")
        second=journal.admit(self.conn,"subtitle",subtitle,expected_generation=initial["subtitle"]["generation"],admitted_at=21,expanded=False)
        with journal.fenced_database_write(self.conn,"subtitle",subtitle,generation=second["generation"],admitted_at=21,expanded=False):
            pass
        before=journal.inspect(self.conn,expanded=False)
        with self.assertRaisesRegex(ValueError,"migration transaction"):
            journal.upgrade_48_locked(self.conn)
        with self.conn:
            self.conn.execute("BEGIN IMMEDIATE")
            journal.upgrade_48_locked(self.conn)
        after=journal._read_state(self.conn,legacy=False,expanded=True)
        self.assertEqual(set(after),set(journal.KINDS_48))
        self.assertEqual(len({r["generation"] for r in after.values()}),4)
        for kind in journal.KINDS:
            self.assertNotIn(after[kind]["generation"],{r["generation"] for r in before.values()})
            self.assertEqual(after[kind],{**before[kind],"generation":after[kind]["generation"],"phase":"spent"})
        for kind in ("draft","reservation"):
            self.assertEqual(after[kind],{"generation":after[kind]["generation"],"phase":"idle",
                                         "reference":None,"reference_sha256":None,"admitted_at":None})
        # Old active contracts must refuse the expanded schema, not hide slots.
        with self.assertRaises(ValueError):
            journal.inspect(self.conn,expanded=False)
        with self.assertRaises(ValueError),journal.fenced_database_write(self.conn,"metadata",self.reference,
                generation=first["generation"],admitted_at=20,expanded=False):
            self.fail("Old generation entered expanded schema")
        with self.conn:
            self.conn.execute("DELETE FROM local_write_recovery WHERE kind='reservation'")
        with self.assertRaisesRegex(ValueError,"Incomplete local recovery inventory"):
            journal._read_state(self.conn,legacy=False,expanded=True)

    def test_staged_schema48_invalid_inventory_and_generation_roll_back(self):
        from unittest.mock import patch
        from types import SimpleNamespace
        before=journal.inspect(self.conn,expanded=False)
        with patch.object(journal.uuid,"uuid4",return_value=SimpleNamespace(hex=before["metadata"]["generation"])):
            with self.assertRaisesRegex(ValueError,"did not advance"):
                with self.conn:
                    self.conn.execute("BEGIN IMMEDIATE")
                    journal.upgrade_48_locked(self.conn)
        self.assertEqual(journal.inspect(self.conn,expanded=False),before)
        with self.assertRaises(ValueError):
            with self.conn:
                self.conn.execute("BEGIN IMMEDIATE")
                self.conn.execute("DELETE FROM local_write_recovery WHERE kind='subtitle'")
                journal.upgrade_48_locked(self.conn)
        self.assertEqual(journal.inspect(self.conn,expanded=False),before)

    def test_staged_schema48_reference_validation(self):
        draft={"campaign_id":"a"*32,"clip_id":"b"*32,"account_id":"c"*32,"platform":"youtube",
               "metadata_sha256":"d"*64,"export_provenance_sha256":"e"*64}
        reservation={"campaign_id":"a"*32,"draft_id":"b"*32,"account_id":"c"*32,"platform":"youtube",
                     "draft_sha256":"d"*64,"export_provenance_sha256":"e"*64,
                     "scheduled_at":600,"timezone":"UTC","spacing_seconds":60}
        from zoneinfo import ZoneInfo,ZoneInfoNotFoundError
        try:
            ZoneInfo("UTC")
        except ZoneInfoNotFoundError:
            self.skipTest("UTC zone data unavailable")
        with self.conn:
            self.conn.execute("BEGIN IMMEDIATE")
            journal.upgrade_48_locked(self.conn)
        for kind,reference in (("draft",draft),("reservation",reservation)):
            raw=journal.drafts._json(reference)
            self.assertEqual(journal._reference(kind,raw),reference)
            for invalid in (raw+" ",journal.drafts._json({**reference,"private":"fixture"}),
                            journal.drafts._json({**reference,"platform":True})):
                with self.assertRaises(ValueError):
                    journal._reference(kind,invalid)
            with self.conn:
                self.conn.execute("UPDATE local_write_recovery SET reference_json=?,reference_sha256=?,admitted_at=20,phase='spent' WHERE kind=?",
                                  (raw,hashlib.sha256(raw.encode()).hexdigest(),kind))
            self.assertEqual(journal._read_state(self.conn,legacy=False,expanded=True)[kind]["reference"],reference)

    def test_staged_expanded_restore_rotates_every_slot_and_retains_references(self):
        draft={"campaign_id":"a"*32,"clip_id":"b"*32,"account_id":"c"*32,"platform":"youtube",
               "metadata_sha256":"d"*64,"export_provenance_sha256":"e"*64}
        with self.conn:
            self.conn.execute("BEGIN IMMEDIATE")
            journal.upgrade_48_locked(self.conn)
            self.conn.execute("PRAGMA user_version = 48")
            slot=journal.read_locked(self.conn,expanded=True,six_kind=False)["draft"]
            journal._admit_locked(self.conn,"draft",draft,expected_generation=slot["generation"],
                                  admitted_at=20,expanded=True,six_kind=False)
        before=journal._read_state(self.conn,legacy=False,expanded=True)
        with self.conn:
            self.conn.execute("BEGIN IMMEDIATE")
            journal.rotate_restored_locked(self.conn,expanded=True,six_kind=False)
        after=journal._read_state(self.conn,legacy=False,expanded=True)
        old={r["generation"] for r in before.values()}
        self.assertEqual(len({r["generation"] for r in after.values()}),4)
        for kind in journal.KINDS_48:
            self.assertNotIn(after[kind]["generation"],old)
            self.assertEqual(after[kind],{**before[kind],"generation":after[kind]["generation"],
                            "phase":"spent" if before[kind]["reference"] else "idle"})
        with self.conn:
            self.conn.execute("BEGIN IMMEDIATE")
            with self.assertRaises(ValueError):
                journal.require_pair_writer_locked(self.conn,"draft")
            journal.require_pair_writer_locked(self.conn,"reservation")
            self.conn.execute("DELETE FROM local_write_recovery WHERE kind='subtitle'")
            with self.assertRaises(ValueError):
                journal.require_pair_writer_locked(self.conn,"reservation")
            self.conn.rollback()
        self.assertEqual(journal._read_state(self.conn,legacy=False,expanded=True),after)

    def test_expanded_inventory_rejects_cross_slot_generation_collisions(self):
        from unittest.mock import patch
        from types import SimpleNamespace
        with self.conn:
            self.conn.execute("BEGIN IMMEDIATE")
            journal.upgrade_48_locked(self.conn)
        before=journal.inspect(self.conn,six_kind=False)
        other=before["reservation"]["generation"]
        with patch.object(journal.uuid,"uuid4",return_value=SimpleNamespace(hex=other)):
            with self.assertRaisesRegex(ValueError,"did not advance"):
                journal.admit(self.conn,"metadata",self.reference,
                    expected_generation=before["metadata"]["generation"],admitted_at=20,six_kind=False)
        self.assertEqual(journal.inspect(self.conn,six_kind=False),before)
        with self.conn:
            self.conn.execute("UPDATE local_write_recovery SET generation=? WHERE kind='metadata'",(other,))
        with self.assertRaisesRegex(ValueError,"Duplicate local recovery generation"):
            journal.inspect(self.conn,six_kind=False)
        self.assertFalse(self.conn.in_transaction)

    def test_staged_schema49_preserves_four_kind_intents_and_rotates_generations(self):
        with self.conn:
            self.conn.execute("BEGIN IMMEDIATE")
            journal.upgrade_48_locked(self.conn)
        old=journal.inspect(self.conn,six_kind=False)
        draft={"campaign_id":"a"*32,"clip_id":"b"*32,"account_id":"c"*32,"platform":"youtube",
               "metadata_sha256":"d"*64,"export_provenance_sha256":"e"*64}
        first=journal.admit(self.conn,"metadata",self.reference,
            expected_generation=old["metadata"]["generation"],admitted_at=20,six_kind=False)
        second=journal.admit(self.conn,"draft",draft,
            expected_generation=old["draft"]["generation"],admitted_at=21,six_kind=False)
        with journal.fenced_database_write(self.conn,"draft",draft,
                generation=second["generation"],admitted_at=21,six_kind=False):
            pass
        before=journal.inspect(self.conn,six_kind=False)
        with self.assertRaisesRegex(ValueError,"migration transaction"):
            journal.upgrade_49_locked(self.conn)
        with self.conn:
            self.conn.execute("BEGIN IMMEDIATE")
            journal.upgrade_49_locked(self.conn)
        after=journal._read_state(self.conn,legacy=False,expanded=True,six_kind=True)
        self.assertEqual(set(after),set(journal.KINDS_49))
        self.assertEqual(len({r["generation"] for r in after.values()}),6)
        for kind in journal.KINDS_48:
            self.assertNotIn(after[kind]["generation"],{r["generation"] for r in before.values()})
            self.assertEqual(after[kind],{**before[kind],"generation":after[kind]["generation"],
                              "phase":"spent" if before[kind]["reference"] else "idle"})
        for kind in ("timeline","caption"):
            self.assertEqual(after[kind],{"generation":after[kind]["generation"],"phase":"idle",
                                          "reference":None,"reference_sha256":None,"admitted_at":None})
        # Four-kind readers cannot silently hide new slots.
        with self.assertRaises(ValueError):
            journal.inspect(self.conn,six_kind=False)
        with self.assertRaises(ValueError),journal.fenced_database_write(self.conn,"metadata",self.reference,
                generation=first["generation"],admitted_at=20,six_kind=False):
            self.fail("Old generation entered expanded schema")

    def test_staged_schema49_migration_fault_and_corruption_roll_back(self):
        from unittest.mock import patch
        from types import SimpleNamespace
        with self.conn:
            self.conn.execute("BEGIN IMMEDIATE")
            journal.upgrade_48_locked(self.conn)
        before=journal.inspect(self.conn,six_kind=False)
        with patch.object(journal.uuid,"uuid4",return_value=SimpleNamespace(hex=before["draft"]["generation"])):
            with self.assertRaisesRegex(ValueError,"did not advance"):
                with self.conn:
                    self.conn.execute("BEGIN IMMEDIATE")
                    journal.upgrade_49_locked(self.conn)
        self.assertEqual(journal.inspect(self.conn,six_kind=False),before)
        with self.assertRaisesRegex(RuntimeError,"synthetic migration interruption"):
            with self.conn:
                self.conn.execute("BEGIN IMMEDIATE")
                journal.upgrade_49_locked(self.conn)
                raise RuntimeError("synthetic migration interruption")
        self.assertEqual(journal.inspect(self.conn,six_kind=False),before)
        with self.assertRaises(ValueError):
            with self.conn:
                self.conn.execute("BEGIN IMMEDIATE")
                self.conn.execute("DELETE FROM local_write_recovery WHERE kind='draft'")
                journal.upgrade_49_locked(self.conn)
        self.assertEqual(journal.inspect(self.conn,six_kind=False),before)

    def test_staged_schema49_exact_timeline_and_caption_references(self):
        base={"campaign_id":"a"*32,"candidate_id":"b"*32,"revision":1,
              "sha256":"c"*64,"base_sha256":"d"*64,"plan_sha256":"e"*64}
        with self.conn:
            self.conn.execute("BEGIN IMMEDIATE")
            journal.upgrade_48_locked(self.conn)
            journal.upgrade_49_locked(self.conn)
        for kind,reference in (("timeline",base),("caption",{**base,"operation":"save"}),
                               ("caption",{**base,"operation":"approve","plan_sha256":None})):
            raw=journal.drafts._json(reference)
            self.assertEqual(journal._reference(kind,raw),reference)
            for invalid in (raw+" ",journal.drafts._json({**reference,"revision":True}),
                            journal.drafts._json({**reference,"private":"fixture"}),
                            journal.drafts._json({**reference,"base_sha256":"bad"})):
                with self.assertRaises(ValueError):
                    journal._reference(kind,invalid)
            with self.conn:
                self.conn.execute("UPDATE local_write_recovery SET reference_json=?,reference_sha256=?,admitted_at=20,phase='spent' WHERE kind=?",
                                  (raw,hashlib.sha256(raw.encode()).hexdigest(),kind))
            self.assertEqual(journal._read_state(self.conn,legacy=False,expanded=True,six_kind=True)[kind]["reference"],reference)
        for invalid in ({**base,"operation":"approve"},{**base,"operation":"save","plan_sha256":None},
                        {**base,"operation":"open"}):
            with self.assertRaises(ValueError):
                journal._reference("caption",journal.drafts._json(invalid))
        with self.conn:
            self.conn.execute("DELETE FROM local_write_recovery WHERE kind='timeline'")
        with self.assertRaisesRegex(ValueError,"Incomplete local recovery inventory"):
            journal._read_state(self.conn,legacy=False,expanded=True,six_kind=True)

    def test_staged_six_kind_restore_preserves_new_and_existing_intents(self):
        timeline={"campaign_id":"a"*32,"candidate_id":"b"*32,"revision":1,
                  "sha256":"c"*64,"base_sha256":"d"*64,"plan_sha256":"e"*64}
        with self.conn:
            self.conn.execute("BEGIN IMMEDIATE")
            journal.upgrade_48_locked(self.conn)
            journal.upgrade_49_locked(self.conn)
            journal._admit_locked(self.conn,"timeline",timeline,
                expected_generation=journal.read_locked(self.conn,six_kind=True)["timeline"]["generation"],
                admitted_at=20,six_kind=True)
        before=journal.inspect(self.conn,six_kind=True)
        with self.conn:
            self.conn.execute("BEGIN IMMEDIATE")
            journal.rotate_restored_locked(self.conn,six_kind=True)
        after=journal.inspect(self.conn,six_kind=True)
        old={r["generation"] for r in before.values()}
        self.assertEqual(len({r["generation"] for r in after.values()}),6)
        for kind in journal.KINDS_49:
            self.assertNotIn(after[kind]["generation"],old)
            self.assertEqual(after[kind],{**before[kind],"generation":after[kind]["generation"],
                            "phase":"spent" if before[kind]["reference"] else "idle"})
        with self.conn:
            self.conn.execute("BEGIN IMMEDIATE")
            self.conn.execute("PRAGMA user_version = 49")
            with self.assertRaisesRegex(ValueError,"slot unavailable"):
                journal.require_authoring_writer_locked(self.conn,"timeline")
            journal.require_authoring_writer_locked(self.conn,"caption")
            self.conn.execute("DELETE FROM local_write_recovery WHERE kind='metadata'")
            with self.assertRaises(ValueError):
                journal.require_authoring_writer_locked(self.conn,"caption")
            self.conn.rollback()
        self.assertEqual(journal.inspect(self.conn,six_kind=True),after)
