"""Disposable schema-44 and installed schema-45 observation fixtures."""
import hashlib
from pathlib import Path
import sqlite3
import tempfile
import unittest

from cliplard.campaigns import create_campaign,set_paused
from cliplard.eligibility import record_local_permission,revoke_local_permission
from cliplard.storage import register_candidate
from cliplard.migrations import migrate
from cliplard.long_transcription import create_run,_run,_plan,_encode,_observation_context
from cliplard.long_execution_receipt import observation_sha256,pcm_identity
from cliplard.long_execution_schema import TABLE,DDL,FIELDS,validate_structure
from cliplard.long_execution_storage import _finish_observed_locked
from cliplard.transcription import Transcript


class LongExecutionStorageTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.path=Path(temp.name).resolve()/"fixture.mp4"
        self.path.write_bytes(b"synthetic")
        self.conn=sqlite3.connect(":memory:")
        self.addCleanup(self.conn.close)
        self.conn.execute("PRAGMA foreign_keys=ON")
        self.conn.execute("PRAGMA trusted_schema=OFF")
        migrate(self.conn)
        validate_structure(self.conn)
        self.conn.execute("DROP TABLE local_write_recovery")
        self.conn.execute(f"DROP TABLE {TABLE}")
        self.conn.execute("PRAGMA user_version=44")
        self.cid=create_campaign(self.conn,"Fixture").id
        self.other=create_campaign(self.conn,"Other").id
        set_paused(self.conn,self.cid,False)
        register_candidate(self.conn,self.path)
        self.conn.execute("INSERT INTO campaign_candidates VALUES (?,?)",(self.cid,str(self.path)))
        record_local_permission(self.conn,self.cid,self.path,"synthetic fixture",now=1)
        self.conn.commit()
        sid=hashlib.sha256((self.cid+"\0"+str(self.path)).encode()).hexdigest()
        self.rid=create_run(self.conn,self.cid,sid,total_ms=1000,core_ms=1000,context_ms=0,
            provider="faster-whisper",model="fixture-row",simulated=False,device="cpu",
            config_sha256="a"*64,confirmed=True,clock=lambda:10)["id"]
        self.run=_run(self.conn,self.cid,self.rid)
        self.window=_plan(self.run)[0]
        self.slot="c"*32
        self.review="b"*64
        self.conn.execute("INSERT INTO media_slots VALUES (?,'transcribe',11)",(self.slot,))
        self.conn.execute("UPDATE long_transcription_windows SET state='running',attempts=1,slot_id=? WHERE run_id=?",
                          (self.slot,self.rid))
        self.conn.execute("INSERT INTO long_window_attempt_evidence VALUES (?,?,?,?,?,11,'running',NULL,NULL)",
                          (self.rid,0,1,"a"*64,self.review))
        self.conn.commit()
        self.payload=_encode(Transcript("en",1000,()).to_dict())
        self.fields={**_observation_context(self.run,self.window,1,self.review,self.payload),
            "source_sha256":hashlib.sha256(self.path.read_bytes()).hexdigest(),
            "source_size_bytes":len(self.path.read_bytes()),**pcm_identity(bytes(32000),1000)}
        self.digest=observation_sha256(self.fields)

    def stage(self):
        with self.conn:
            self.conn.execute("BEGIN IMMEDIATE")
            for sql in DDL:
                self.conn.execute(sql)

    def finish(self,**overrides):
        args={"run":self.run,"window":self.window,"attempt":1,"slot":self.slot,
              "review":self.review,"payload":self.payload,"fields":self.fields,"digest":self.digest,
              "clock":lambda:12,**overrides}
        return _finish_observed_locked(self.conn,**args)

    def insert(self,**overrides):
        row={"observation_sha256":self.digest,**self.fields,**overrides}
        self.conn.execute(f"INSERT INTO {TABLE} ("+",".join(row)+") VALUES ("+
                          ",".join("?" for _ in row)+")",tuple(row.values()))

    def state(self):
        return (self.conn.execute("SELECT state,payload_sha256,slot_id FROM long_transcription_windows").fetchone(),
                self.conn.execute("SELECT state,payload_sha256 FROM long_window_attempt_evidence").fetchone(),
                self.conn.execute("SELECT COUNT(*) FROM media_slots").fetchone()[0],
                self.conn.execute(f"SELECT COUNT(*) FROM {TABLE}").fetchone()[0])

    def test_staging_preserves_schema_and_does_not_backfill(self):
        before=self.conn.execute("SELECT * FROM long_window_attempt_evidence").fetchall()
        self.assertIsNone(self.conn.execute("SELECT name FROM sqlite_schema WHERE name=?",(TABLE,)).fetchone())
        self.stage()
        self.assertEqual(self.conn.execute("PRAGMA user_version").fetchone(),(44,))
        self.assertEqual(self.conn.execute("SELECT * FROM long_window_attempt_evidence").fetchall(),before)
        self.assertEqual(self.state(),(("running",None,self.slot),("running",None),1,0))
        self.assertEqual(self.conn.execute("PRAGMA foreign_key_check").fetchall(),[])

    def test_atomic_completion_and_outer_rollback(self):
        self.stage()
        before=self.state()
        self.conn.execute("BEGIN IMMEDIATE")
        self.finish()
        self.assertEqual(self.state(),(("completed",self.fields["payload_sha256"],None),
            ("completed",self.fields["payload_sha256"]),0,1))
        row=self.conn.execute(f"SELECT observation_sha256,"+",".join(FIELDS)+f" FROM {TABLE}").fetchone()
        self.assertEqual(row,(self.digest,*(self.fields[k] for k in FIELDS)))
        self.conn.rollback()
        self.assertEqual(self.state(),before)
        with self.conn:
            self.conn.execute("BEGIN IMMEDIATE")
            self.finish()
        self.assertEqual(self.state()[-2:],(0,1))
        self.assertEqual(self.conn.execute("PRAGMA quick_check").fetchall(),[("ok",)])

    def test_insert_failure_rolls_back_completion_even_if_caught(self):
        self.stage()
        # Inject an insert failure after the real _finish has run, using the
        # existing structural uniqueness constraint on this disposable fixture.
        self.insert()
        self.conn.commit()
        before=self.state()
        with self.conn:
            self.conn.execute("BEGIN IMMEDIATE")
            with self.assertRaises(sqlite3.IntegrityError):
                self.finish()
            self.assertEqual(self.state(),before)
        self.assertEqual(self.state(),before)

    def test_structural_bounds_and_foreign_keys(self):
        self.stage()
        for changes in ({"campaign_id":self.other},{"attempt":2},{"run_id":"d"*32},
                        {"source_sha256":"A"*64},{"source_sha256":"a"*64+"\x00"},
                        {"source_sha256":b"a"*64},{"pcm_size_bytes":31999},
                        {"source_size_bytes":2147483649},{"core_end_ms":1001},
                        {"schema_version":2},{"window_index":256}):
            with self.subTest(changes=changes),self.assertRaises(sqlite3.IntegrityError):
                self.insert(**changes)
        self.assertEqual(self.state()[-1],0)
        self.insert()
        with self.assertRaises(sqlite3.IntegrityError):
            self.insert(observation_sha256="f"*64)

    def test_revocation_and_mismatch_do_not_complete(self):
        self.stage()
        before=self.state()
        changed={**self.fields,"payload_sha256":"d"*64}
        with self.conn:
            self.conn.execute("BEGIN IMMEDIATE")
            with self.assertRaises(ValueError):
                self.finish(fields=changed,digest=observation_sha256(changed))
            with self.assertRaises(ValueError):
                self.finish(slot="e"*32)
            self.assertEqual(self.state(),before)
        revoke_local_permission(self.conn,self.cid,self.path)
        self.conn.commit()
        with self.conn:
            self.conn.execute("BEGIN IMMEDIATE")
            with self.assertRaises(ValueError):
                self.finish()
        self.assertEqual(self.state(),before)

    def test_requires_outer_transaction(self):
        self.stage()
        with self.assertRaises(ValueError):
            self.finish()


    def test_populated_schema44_upgrade_is_empty_and_idempotent(self):
        before=self.conn.execute("SELECT * FROM long_window_attempt_evidence").fetchall()
        windows=self.conn.execute("SELECT * FROM long_transcription_windows").fetchall()
        migrate(self.conn)
        self.assertEqual(self.conn.execute("PRAGMA user_version").fetchone(),(49,))
        validate_structure(self.conn)
        self.assertEqual(self.state(),(("running",None,self.slot),("running",None),1,0))
        self.assertEqual(self.conn.execute("SELECT * FROM long_window_attempt_evidence").fetchall(),before)
        self.assertEqual(self.conn.execute("SELECT * FROM long_transcription_windows").fetchall(),windows)
        migrate(self.conn)
        self.assertEqual(self.state(),(("running",None,self.slot),("running",None),1,0))
        self.assertEqual(self.conn.execute("PRAGMA foreign_key_check").fetchall(),[])

    def test_snapshot_rejects_missing_or_unconstrained_observation_table(self):
        from cliplard.backup import _validate_snapshot
        migrate(self.conn)
        _validate_snapshot(self.conn)
        self.conn.execute(f"DROP TABLE {TABLE}")
        with self.assertRaises(ValueError):
            _validate_snapshot(self.conn)
        self.conn.execute(f"CREATE TABLE {TABLE}(fixture TEXT)")
        with self.assertRaises(ValueError):
            _validate_snapshot(self.conn)


    def inspect_receipts(self,**options):
        from cliplard.long_execution_reader import preview
        return preview(self.conn,self.cid,self.rid,clock=lambda:12,**options)

    def complete_observation(self):
        migrate(self.conn)
        with self.conn:
            self.conn.execute("BEGIN IMMEDIATE")
            self.finish()

    def test_observation_reader_validates_complete_receipt_without_authority(self):
        self.complete_observation()
        before=list(self.conn.iterdump())
        result=self.inspect_receipts()
        self.assertEqual((result["recorded_observation_count"],result["missing_completed_observation_count"]),(1,0))
        self.assertTrue(result["all_windows_observed"])
        for flag in ("trusted_producer_verified","runtime_verified","native_seek_verified","pcm_recomputed",
                     "admission_allowed","cache_authorized","rendering_enabled","publishing_enabled"):
            self.assertIs(result[flag],False)
        self.assertTrue(self.inspect_receipts(expected_inventory_sha256=result["inventory_sha256"])["expected_inventory_matched"])
        self.assertEqual(list(self.conn.iterdump()),before)
        self.assertNotIn(str(self.path),str(result))
        self.assertNotIn(self.payload,str(result))

    def test_observation_reader_distinguishes_historical_absence_and_deletion(self):
        self.complete_observation()
        previous=self.inspect_receipts()["inventory_sha256"]
        self.conn.execute(f"DELETE FROM {TABLE}")
        self.conn.commit()
        result=self.inspect_receipts()
        self.assertEqual((result["recorded_observation_count"],result["missing_completed_observation_count"]),(0,1))
        self.assertFalse(result["all_windows_observed"])
        with self.assertRaisesRegex(ValueError,"inventory changed"):
            self.inspect_receipts(expected_inventory_sha256=previous)

    def test_observation_reader_rejects_digest_corruption(self):
        self.complete_observation()
        self.conn.execute(f"UPDATE {TABLE} SET pcm_sha256=?",("f"*64,))
        self.conn.commit()
        with self.assertRaisesRegex(ValueError,"digest or window"):
            self.inspect_receipts()

    def test_observation_reader_rejects_rehashed_context_mismatch(self):
        self.complete_observation()
        for field,value in (("runtime_review_sha256","e"*64),("source_sha256","e"*64),
                            ("core_start_ms",1),("config_sha256","e"*64)):
            modified={**self.fields,field:value}
            with self.subTest(field=field):
                self.conn.execute(f"UPDATE {TABLE} SET {field}=?,observation_sha256=?",
                                  (value,observation_sha256(modified)))
                self.conn.commit()
                with self.assertRaises(ValueError):
                    self.inspect_receipts()
                self.conn.execute(f"UPDATE {TABLE} SET {field}=?,observation_sha256=?",
                                  (self.fields[field],self.digest))
                self.conn.commit()

    def test_observation_reader_rejects_payload_drift(self):
        self.complete_observation()
        self.conn.execute("UPDATE long_transcription_windows SET payload_json=?",('{"audio_ms":1000,"language":"fr","segments":[]}',))
        self.conn.commit()
        with self.assertRaisesRegex(ValueError,"payload or context"):
            self.inspect_receipts()

    def test_observation_reader_rejects_running_receipt_and_revoked_permission(self):
        migrate(self.conn)
        self.insert()
        self.conn.commit()
        with self.assertRaisesRegex(ValueError,"matching completed attempt"):
            self.inspect_receipts()
        self.conn.execute(f"DELETE FROM {TABLE}")
        self.conn.commit()
        revoke_local_permission(self.conn,self.cid,self.path)
        self.conn.commit()
        with self.assertRaises(ValueError):
            self.inspect_receipts()


    def test_database_only_audit_preserves_revoked_missing_media_history(self):
        from cliplard.long_execution_audit import audit_locked
        from unittest.mock import patch
        self.complete_observation()
        revoke_local_permission(self.conn,self.cid,self.path)
        self.conn.commit()
        self.path.unlink()
        before=list(self.conn.iterdump())
        with self.conn:
            self.conn.execute("BEGIN")
            with patch("cliplard.long_execution_reader._eligible",side_effect=AssertionError("no media access")):
                result=audit_locked(self.conn)
        self.assertEqual((result["status"],result["checked_runs"],result["checked_observations"]),("complete",1,1))
        self.assertFalse(result["current_eligibility_checked"])
        self.assertFalse(result["runtime_verified"])
        self.assertEqual(list(self.conn.iterdump()),before)
        with self.assertRaises(ValueError):
            self.inspect_receipts()

    def test_database_only_audit_rejects_corrupt_receipt(self):
        from cliplard.long_execution_audit import audit_locked
        self.complete_observation()
        self.conn.execute(f"UPDATE {TABLE} SET pcm_sha256=?",("f"*64,))
        self.conn.commit()
        with self.conn:
            self.conn.execute("BEGIN")
            with self.assertRaises(ValueError):
                audit_locked(self.conn)

    def test_database_only_audit_budget_is_incomplete(self):
        from cliplard.long_execution_audit import audit_locked
        from unittest.mock import patch
        self.complete_observation()
        with self.conn:
            self.conn.execute("BEGIN")
            for key in ("MAX_RUNS","MAX_OBSERVATIONS","MAX_PAYLOAD_BYTES"):
                with self.subTest(key=key),patch("cliplard.long_execution_audit."+key,0):
                    result=audit_locked(self.conn)
                    self.assertEqual(result["status"],"budget_exceeded")
                    self.assertEqual(result["checked_observations"],0)
            self.assertEqual(audit_locked(self.conn,deadline=0)["status"],"budget_exceeded")


    def export_database(self):
        from contextlib import closing
        data=self.path.parent/"audit-db"
        data.mkdir()
        with closing(sqlite3.connect(data/"cliplard.sqlite3")) as target:
            self.conn.backup(target)
        return data

    def test_backup_and_health_audit_revoked_missing_media(self):
        from cliplard.backup import backup_database,restore_database
        from cliplard.backup_preview import backup_preview
        from cliplard.database_health import report
        self.complete_observation()
        revoke_local_permission(self.conn,self.cid,self.path)
        self.conn.commit()
        self.path.unlink()
        data=self.export_database()
        copy=data.parent/"copy.sqlite3"
        before=(data/"cliplard.sqlite3").read_bytes()
        health=report(data)
        self.assertEqual(health["status"],"checks_passed")
        self.assertEqual(health["checks"]["execution_observations"],"pass")
        preview=backup_preview(data,copy)
        self.assertEqual(preview["manifest"]["observation_audit"]["checked_observations"],1)
        self.assertEqual(backup_database(data,copy)["status"],"complete")
        restored=data.parent/"restored"
        self.assertEqual(restore_database(copy,restored)["checked_observations"],1)
        self.assertEqual(report(restored)["status"],"checks_passed")
        self.assertEqual((data/"cliplard.sqlite3").read_bytes(),before)

    def test_corrupt_receipt_blocks_backup_and_health(self):
        from cliplard.backup import backup_database,restore_database
        from cliplard.backup_preview import backup_preview
        from cliplard.database_health import report
        self.complete_observation()
        self.conn.execute(f"UPDATE {TABLE} SET pcm_sha256=?",("f"*64,))
        self.conn.commit()
        data=self.export_database()
        copy=data.parent/"copy.sqlite3"
        health=report(data)
        self.assertEqual(health["status"],"issues_detected")
        self.assertEqual(health["checks"]["execution_observations"],"fail")
        self.assertNotIn("f"*64,str(health))
        with self.assertRaises(ValueError):
            backup_preview(data,copy)
        with self.assertRaises(ValueError):
            backup_database(data,copy)
        self.assertFalse(copy.exists())
        restored=data.parent/"restored"
        with self.assertRaises(ValueError):
            restore_database(data/"cliplard.sqlite3",restored)
        self.assertFalse(restored.exists())

    def test_audit_budget_allows_copy_but_not_health_pass(self):
        from cliplard.backup import backup_database,restore_database
        from cliplard.backup_preview import backup_preview
        from cliplard.database_health import report
        from unittest.mock import patch
        self.complete_observation()
        data=self.export_database()
        copy=data.parent/"copy.sqlite3"
        with patch("cliplard.long_execution_audit.MAX_RUNS",0):
            health=report(data)
            self.assertEqual(health["status"],"incomplete")
            self.assertEqual(health["reason"],"check_budget_exceeded")
            self.assertEqual(health["checks"]["execution_observations"],"not_run")
            self.assertEqual(backup_preview(data,copy)["manifest"]["observation_audit"]["status"],"budget_exceeded")
            self.assertEqual(backup_database(data,copy)["status"],"budget_exceeded")
            self.assertEqual(restore_database(copy,data.parent/"restored")["status"],"budget_exceeded")
        self.assertTrue(copy.is_file())


    def test_receipt_cli_read_only_and_digest_fenced(self):
        from contextlib import redirect_stdout,redirect_stderr
        from io import StringIO
        import json
        from cliplard.__main__ import main
        self.complete_observation()
        data=self.export_database()
        before=(data/"cliplard.sqlite3").read_bytes()
        command=["--data-dir",str(data),"long-transcription-observations",self.cid,self.rid]
        with redirect_stdout(StringIO()) as out,redirect_stderr(StringIO()) as err:
            self.assertEqual(main(command),0)
            result=json.loads(out.getvalue())
            self.assertNotIn(str(self.path),out.getvalue()+err.getvalue())
            self.assertNotIn(self.payload,out.getvalue()+err.getvalue())
        self.assertEqual(result["recorded_observation_count"],1)
        self.assertFalse(result["runtime_verified"])
        with redirect_stdout(StringIO()) as out,redirect_stderr(StringIO()):
            self.assertEqual(main(command+["--expected-inventory-sha256",result["inventory_sha256"]]),0)
            self.assertTrue(json.loads(out.getvalue())["expected_inventory_matched"])
        with redirect_stdout(StringIO()) as out,redirect_stderr(StringIO()):
            self.assertNotEqual(main(command+["--expected-inventory-sha256","f"*64]),0)
        self.assertEqual((data/"cliplard.sqlite3").read_bytes(),before)
        missing=data.parent/"absent"
        with redirect_stdout(StringIO()),redirect_stderr(StringIO()):
            self.assertNotEqual(main(["--data-dir",str(missing),"long-transcription-observations",self.cid,self.rid]),0)
        self.assertFalse(missing.exists())

    def test_provenance_inventory_binds_receipt_deletion_and_keeps_authority_false(self):
        from cliplard.long_provenance_review import preview
        from cliplard.long_transcription import merged_run
        self.complete_observation()
        merged=merged_run(self.conn,self.cid,self.rid,clock=lambda:12)
        options={"expected_journal_sha256":merged["journal_sha256"],
                 "expected_attempt_evidence_sha256":merged["attempt_evidence_sha256"],"clock":lambda:12}
        first=preview(self.conn,self.cid,self.rid,**options)
        self.assertEqual(first["schema_version"],2)
        self.assertEqual(first["observation_inventory_sha256"],self.inspect_receipts()["inventory_sha256"])
        self.assertEqual(first["recorded_observation_count"],1)
        self.assertEqual(first["missing_completed_observation_count"],0)
        self.assertIn("trusted_execution_receipts_missing",first["blockers"])
        self.assertIn("decoded_pcm_not_independently_verified",first["blockers"])
        self.assertNotIn("decoded_pcm_fingerprints_missing",first["blockers"])
        for flag in ("trusted_producer_verified","pcm_recomputed","runtime_verified","native_seek_verified",
                     "admission_allowed","rendering_enabled","publishing_enabled"):
            self.assertIs(first[flag],False)
        self.conn.execute(f"DELETE FROM {TABLE}")
        self.conn.commit()
        absent=preview(self.conn,self.cid,self.rid,**options)
        self.assertEqual(absent["journal_sha256"],first["journal_sha256"])
        self.assertNotEqual(absent["inventory_sha256"],first["inventory_sha256"])
        self.assertEqual(absent["missing_completed_observation_count"],1)
        self.assertIn("recorded_execution_observations_missing",absent["blockers"])
        with self.assertRaisesRegex(ValueError,"inventory changed"):
            preview(self.conn,self.cid,self.rid,expected_inventory_sha256=first["inventory_sha256"],**options)


    def spool_fence(self,**overrides):
        from cliplard.sequential_pcm_fence import pin_owned_spool
        from cliplard.resources import Resources,ModelMemoryEstimate,GIB
        options={"attempt":1,"slot":self.slot,"review":self.review,"byte_budget":32000,
                 "sample":Resources(30*GIB,8*GIB,10),"memory_estimate":ModelMemoryEstimate("a"*64,"cpu",GIB,0),
                 "confirmed":True,"clock":lambda:12,**overrides}
        return pin_owned_spool(self.conn,self.cid,self.rid,0,**options)

    def test_spool_fence_read_only_and_exact_snapshot_identity(self):
        before=list(self.conn.iterdump())
        fence=self.spool_fence()
        self.assertFalse(fence.cancelled())
        fence.check(full=True)
        fence.check_snapshot_identity({"source_sha256":self.fields["source_sha256"],
                                       "source_size_bytes":self.fields["source_size_bytes"]})
        self.assertEqual(list(self.conn.iterdump()),before)
        self.assertFalse(self.conn.in_transaction)
        with self.assertRaises(ValueError):
            fence.check_snapshot_identity({"source_sha256":"f"*64,
                                           "source_size_bytes":self.fields["source_size_bytes"]})
        self.assertTrue(fence.cancelled())

    def test_spool_fence_revocation_and_pause_are_sticky(self):
        fence=self.spool_fence()
        set_paused(self.conn,self.cid,True)
        self.conn.commit()
        self.assertTrue(fence.cancelled())
        set_paused(self.conn,self.cid,False)
        self.conn.commit()
        self.assertTrue(fence.cancelled())
        fence=self.spool_fence()
        revoke_local_permission(self.conn,self.cid,self.path)
        self.conn.commit()
        self.assertTrue(fence.cancelled())

    def test_spool_fence_conflicting_slot_and_policy_changes(self):
        from cliplard.settings import write_setting
        fence=self.spool_fence()
        self.conn.execute("INSERT INTO media_slots VALUES (?,'inspect',12)",("d"*32,))
        self.conn.commit()
        self.assertTrue(fence.cancelled())
        self.conn.execute("DELETE FROM media_slots WHERE id=?",("d"*32,))
        self.conn.commit()
        fence=self.spool_fence()
        write_setting(self.conn,"resource_mode","gaming")
        self.conn.commit()
        self.assertTrue(fence.cancelled())

    def test_spool_fence_resource_and_attempt_denials_leave_journal_unchanged(self):
        from cliplard.resources import Resources,ModelMemoryEstimate,GIB
        from cliplard.media_slots import ResourceDeferred
        before=list(self.conn.iterdump())
        for overrides in ({"slot":"d"*32},{"attempt":2},{"review":"d"*64},{"byte_budget":31999},
                          {"confirmed":False},{"memory_estimate":ModelMemoryEstimate("d"*64,"cpu",GIB,0)}):
            with self.subTest(overrides=overrides),self.assertRaises(ValueError):
                self.spool_fence(**overrides)
        with self.assertRaises(ResourceDeferred) as error:
            self.spool_fence(sample=Resources(20*GIB,8*GIB,10))
        self.assertIn("sequential_spool_disk_low",error.exception.reasons)
        self.assertEqual(list(self.conn.iterdump()),before)

    def test_spool_fence_full_boundary_detects_source_change_and_preserves_transaction(self):
        fence=self.spool_fence()
        self.path.write_bytes(b"changed source")
        # Fast polling deliberately avoids hashing mutable source media.
        self.assertFalse(fence.cancelled())
        with self.assertRaises(ValueError):
            fence.check(full=True)
        self.assertTrue(fence.cancelled())
        self.path.write_bytes(b"synthetic")
        # Separate test of caller transaction ownership without re-pinning
        # a source whose metadata no longer matches its recorded permission.
        self.conn.execute("BEGIN")
        self.assertTrue(fence.cancelled())
        self.assertTrue(self.conn.in_transaction)
        self.conn.rollback()


    def owned_reference(self,tool,**overrides):
        from cliplard.owned_sequential_pcm import owned_window_reference
        from cliplard.resources import Resources,ModelMemoryEstimate,GIB
        options={"attempt":1,"slot":self.slot,"review":self.review,"byte_budget":32000,
                 "sample":Resources(30*GIB,8*GIB,10),"memory_estimate":ModelMemoryEstimate("a"*64,"cpu",GIB,0),
                 "confirmed":True,"clock":lambda:12,"timeout":10,**overrides}
        return owned_window_reference(self.conn,self.cid,self.rid,0,tool,**options)

    def test_owned_spool_success_checks_snapshot_and_cleans_context(self):
        from unittest.mock import patch
        import subprocess
        import sys
        from cliplard.processing_input import require_disk_space
        tool=self.path.parent/"fixture-ffmpeg.exe"
        tool.touch()
        before=list(self.conn.iterdump())
        children=[]
        directories=[]
        launch=subprocess.Popen
        def tracked(args,**kwargs):
            snapshot=Path(args[args.index("-i")+1])
            self.assertNotEqual(snapshot,self.path)
            self.assertEqual(snapshot.read_bytes(),b"synthetic")
            self.assertNotIn("-ss",args)
            child=launch([sys.executable,"-I","-c","import sys;sys.stdout.buffer.write(b'x'*32000)"],**kwargs)
            children.append(child)
            return child
        def disk(directory,required):
            require_disk_space(directory,required)
            directories.append(Path(directory))
        with patch("cliplard.pcm_stream.subprocess.Popen",side_effect=tracked),patch(
                "cliplard.processing_input.require_disk_space",side_effect=disk),patch(
                "cliplard.sequential_pcm_spool.require_disk_space",side_effect=disk):
            with self.owned_reference(tool) as access:
                self.assertEqual(access.window(),b"x"*32000)
                self.assertEqual(access.reference_identity(),pcm_identity(b"x"*32000,1000))
                self.assertIsNotNone(children[0].poll())
                self.assertTrue(all(path.exists() for path in directories))
            with self.assertRaises(ValueError):
                access.window()
        self.assertEqual(len(directories),2)
        self.assertTrue(all(not path.exists() for path in directories))
        self.assertEqual(list(self.conn.iterdump()),before)

    def test_owned_spool_revocation_during_child_cancels_and_reaps(self):
        from unittest.mock import patch
        import subprocess
        import sys
        from cliplard.processing_input import require_disk_space
        tool=self.path.parent/"fixture-ffmpeg.exe"
        tool.touch()
        children=[]
        directories=[]
        launch=subprocess.Popen
        def tracked(args,**kwargs):
            child=launch([sys.executable,"-I","-c","import time;time.sleep(30)"],**kwargs)
            children.append(child)
            revoke_local_permission(self.conn,self.cid,self.path)
            self.conn.commit()
            return child
        def disk(directory,required):
            require_disk_space(directory,required)
            directories.append(Path(directory))
        with patch("cliplard.pcm_stream.subprocess.Popen",side_effect=tracked),patch(
                "cliplard.processing_input.require_disk_space",side_effect=disk),patch(
                "cliplard.sequential_pcm_spool.require_disk_space",side_effect=disk):
            with self.assertRaisesRegex(ValueError,"cancelled"),self.owned_reference(tool):
                self.fail("Revoked decoder must not expose PCM")
        self.assertEqual(len(children),1)
        self.assertIsNotNone(children[0].poll())
        self.assertEqual(len(directories),2)
        self.assertTrue(all(not path.exists() for path in directories))
        self.assertEqual(self.conn.execute("SELECT state,slot_id FROM long_transcription_windows").fetchone(),
                         ("running",self.slot))

    def test_owned_spool_conflict_after_decode_invalidates_reads_and_exit(self):
        from unittest.mock import patch
        from cliplard.sequential_pcm_spool import spool_reference
        tool=self.path.parent/"fixture-ffmpeg.exe"
        tool.touch()
        pcm=bytes(32000)
        with patch("cliplard.owned_sequential_pcm.decode_spooled_reference",
                   return_value=spool_reference(iter((pcm,)),1000,byte_budget=32000)):
            with self.assertRaisesRegex(ValueError,"invalidated"):
                with self.owned_reference(tool) as access:
                    self.assertEqual(access.window(),pcm)
                    self.conn.execute("INSERT INTO media_slots VALUES (?,'inspect',12)",("d"*32,))
                    self.conn.commit()
                    with self.assertRaises(ValueError):
                        access.window()
                    self.conn.execute("DELETE FROM media_slots WHERE id=?",("d"*32,))
                    self.conn.commit()
                    with self.assertRaises(ValueError):
                        access.reference_identity()

    def test_owned_spool_snapshot_drift_rejects_before_exposure(self):
        from contextlib import contextmanager
        from unittest.mock import patch
        from cliplard.sequential_pcm_spool import spool_reference
        tool=self.path.parent/"fixture-ffmpeg.exe"
        tool.touch()
        seen=[]
        @contextmanager
        def decode(ffmpeg,snapshot,duration_ms,**kwargs):
            seen.append(snapshot)
            snapshot.write_bytes(b"corrupted")
            with spool_reference(iter((bytes(32000),)),1000,byte_budget=32000) as ref:
                yield ref
        with patch("cliplard.owned_sequential_pcm.decode_spooled_reference",side_effect=decode):
            with self.assertRaisesRegex(ValueError,"private snapshot changed"),self.owned_reference(tool):
                self.fail("Changed private copy")
        self.assertEqual(len(seen),1)
        self.assertFalse(seen[0].exists())

    def test_owned_spool_rejects_source_identity_before_decoder(self):
        from contextlib import contextmanager
        from unittest.mock import patch
        @contextmanager
        def copy(*args,**kwargs):
            yield self.path,{"source_sha256":"f"*64,"source_size_bytes":len(b"synthetic")}
        with patch("cliplard.owned_sequential_pcm._verified_input_observed",side_effect=copy),patch(
                "cliplard.owned_sequential_pcm.decode_spooled_reference",side_effect=AssertionError("no decoder")):
            with self.assertRaisesRegex(ValueError,"snapshot differs"),self.owned_reference(None):
                self.fail("Invalid source identity")
