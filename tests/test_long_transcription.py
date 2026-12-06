import hashlib
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from cliplard.migrations import SCHEMA_VERSION
from cliplard.storage import database,register_candidate
from cliplard.campaigns import create_campaign,set_paused
from cliplard.eligibility import record_local_permission,revoke_local_permission
from cliplard.transcription import Transcript,Segment,FixtureTranscriber
from cliplard.resources import Resources,GIB
from cliplard.media_slots import ResourceDeferred,clear_stopped_slot
from cliplard.long_transcription import create_run,work_window,control_window,merged_run,run_status


class LongTranscriptionTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root=Path(tmp.name).resolve()
        self.data=root/"db"
        self.path=root/"video.mp4"
        self.path.write_bytes(b"fixture")
        self.tool=root/"fixture.exe"
        self.tool.touch()
        self.provider=FixtureTranscriber(Transcript("en",1000,(Segment(100,900,"Example."),)))
        self.sample=Resources(30*GIB,8*GIB,10)
        with database(self.data) as conn:
            self.cid=create_campaign(conn,"Alpha").id
            self.other=create_campaign(conn,"Other").id
            set_paused(conn,self.cid,False)
            register_candidate(conn,self.path)
            conn.execute("INSERT INTO campaign_candidates VALUES (?,?)",(self.cid,str(self.path)))
            record_local_permission(conn,self.cid,self.path,"private",now=1)
        self.sid=hashlib.sha256((self.cid+"\0"+str(self.path)).encode()).hexdigest()
        with database(self.data) as conn:
            self.rid=create_run(conn,self.cid,self.sid,total_ms=2000,core_ms=1000,context_ms=0,
                provider="fixture",model="synthetic",simulated=True,device="cpu",config_sha256="a"*64,
                confirmed=True,clock=lambda:10)["id"]

    def work(self,conn,index,**kwargs):
        opts={"config_sha256":"a"*64,"device":"cpu","confirmed":True,"clock":lambda:11,**kwargs}
        return work_window(conn,self.cid,self.rid,index,self.tool,self.provider,opts.pop("sample",self.sample),**opts)

    def control(self,conn,index,action,attempts=1):
        return control_window(conn,self.cid,self.rid,index,action,expected_attempts=attempts,confirmed=True,clock=lambda:12)

    def test_caption_revision_storage_requires_existing_current_database(self):
        import sqlite3
        from cliplard.advisory_caption_storage import save_report,prepare_report
        missing=self.data.parent/"absent"
        scope=("a"*32,"b"*64,"c"*64)
        options={"expected_base_sha256":"d"*64,"expected_revision_sha256":"e"*64,
                 "replacements":[{"index":0,"expected_cue_sha256":"f"*64,"text":"Synthetic."}]}
        with self.assertRaises(ValueError):
            save_report(missing,*scope,**options,expected_record_sha256="0"*64,expected_generation="1"*64,confirmed=False)
        with self.assertRaises((ValueError,OSError,sqlite3.Error)):
            save_report(missing,*scope,**options,expected_record_sha256="0"*64,expected_generation="1"*64,confirmed=True)
        self.assertFalse(missing.exists())
        missing.mkdir()
        path=missing/"cliplard.sqlite3"
        with sqlite3.connect(path) as conn:
            conn.execute("CREATE TABLE fixture(value TEXT)")
            conn.execute("PRAGMA user_version=42")
        conn.close()
        before=path.read_bytes()
        with self.assertRaises(ValueError):
            prepare_report(missing,*scope,**options)
        with self.assertRaises(ValueError):
            save_report(missing,*scope,**options,expected_record_sha256="0"*64,expected_generation="1"*64,confirmed=True)
        self.assertEqual(path.read_bytes(),before)

    def test_caption_removal_wrapper_never_creates_or_migrates(self):
        import sqlite3
        from contextlib import closing
        from cliplard.advisory_caption_removal import remove_report
        from cliplard.advisory_caption_retention import preview_report,receipt_report
        from unittest.mock import patch
        missing=self.data.parent/"missing-removal"
        scope=("a"*32,"b"*64,"c"*64,"d"*64)
        options={"expected_generation":"e"*64,"expected_selection_sha256":"f"*64,"confirmed":True}
        with patch("cliplard.advisory_caption_removal._open",side_effect=AssertionError("must validate first")):
            for change in ({"confirmed":False},{"confirmed":1},{"expected_generation":None},{"expected_selection_sha256":"bad"}):
                with self.assertRaises(ValueError):
                    remove_report(missing,*scope,**{**options,**change})
            with self.assertRaises(ValueError):
                remove_report(missing,"bad",*scope[1:],**options)
        for operation in (lambda:remove_report(missing,*scope,**options),
                          lambda:preview_report(missing,*scope),
                          lambda:receipt_report(missing,"e"*64,"f"*64)):
            with self.assertRaises((OSError,sqlite3.Error,ValueError)):
                operation()
        self.assertFalse(missing.exists())
        missing.mkdir()
        db=missing/"cliplard.sqlite3"
        with closing(sqlite3.connect(db)) as conn:
            conn.execute("CREATE TABLE fixture(value TEXT)")
            conn.execute("INSERT INTO fixture VALUES ('preserved')")
            conn.execute("PRAGMA user_version=43")
            conn.commit()
        before=db.read_bytes()
        for operation in (lambda:remove_report(missing,*scope,**options),
                          lambda:preview_report(missing,*scope),
                          lambda:receipt_report(missing,"e"*64,"f"*64)):
            with self.assertRaises(ValueError):
                operation()
        self.assertEqual(db.read_bytes(),before)

    def test_resume_and_deterministic_merge(self):
        with database(self.data) as conn:
            with patch("cliplard.long_transcription.transcribe_window",return_value=self.provider.transcript):
                status=self.work(conn,1)
            self.assertEqual(status["completed_core_ms"],1000)
            self.assertFalse(status["complete"])
            with self.assertRaises(ValueError):
                merged_run(conn,self.cid,self.rid,clock=lambda:12)
        with database(self.data) as conn:
            with patch("cliplard.long_transcription.transcribe_window",return_value=self.provider.transcript):
                self.assertTrue(self.work(conn,0)["complete"])
            merged=merged_run(conn,self.cid,self.rid,clock=lambda:12)
            self.assertTrue(merged["simulated"])
            self.assertEqual([s.start_ms for s in merged["merged"].segments],[100,1100])
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM transcripts").fetchone()[0],0)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM media_slots").fetchone()[0],0)

    def test_retry_limit_and_sanitized_error(self):
        with database(self.data) as conn:
            for attempt in range(1,4):
                with patch("cliplard.long_transcription.transcribe_window",side_effect=ValueError("private")):
                    status=self.work(conn,0)
                self.assertEqual(status["windows"][0]["error_code"],"window_failed")
                self.assertEqual(status["windows"][0]["attempts"],attempt)
                if attempt<3:
                    self.control(conn,0,"retry",attempt)
            with self.assertRaises(ValueError):
                self.control(conn,0,"retry",3)

    def test_interruption_recovery_fences_slot(self):
        with database(self.data) as conn:
            with patch("cliplard.long_transcription.transcribe_window",side_effect=KeyboardInterrupt):
                with self.assertRaises(KeyboardInterrupt):
                    self.work(conn,0)
            slot=conn.execute("SELECT slot_id FROM long_transcription_windows WHERE run_id=? AND window_index=0",(self.rid,)).fetchone()[0]
            with self.assertRaises(ValueError):
                clear_stopped_slot(conn,slot,confirmed=True)
            with self.assertRaises(ResourceDeferred):
                self.work(conn,1)
            self.assertEqual(self.control(conn,0,"recover_stopped")["windows"][0]["error_code"],"interrupted")
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM media_slots").fetchone()[0],0)
            self.control(conn,0,"retry")
            with self.assertRaises(ValueError):
                self.control(conn,0,"recover_stopped")

    def test_permission_changes_and_scope(self):
        with database(self.data) as conn:
            with self.assertRaises(ValueError):
                run_status(conn,self.other,self.rid)
            with self.assertRaises(ValueError):
                self.work(conn,0,config_sha256="b"*64)
            with self.assertRaises(ResourceDeferred):
                self.work(conn,0,sample=Resources())
            revoke_local_permission(conn,self.cid,self.path)
            conn.commit()
            with self.assertRaises(ValueError):
                self.work(conn,0)
            self.assertEqual(run_status(conn,self.cid,self.rid)["completed_core_ms"],0)

    def test_revocation_during_window_disallows_commit(self):
        def revoke(*args):
            with database(self.data) as other:
                revoke_local_permission(other,self.cid,self.path)
            return self.provider.transcript
        with database(self.data) as conn:
            with patch("cliplard.long_transcription.transcribe_window",side_effect=revoke):
                status=self.work(conn,0)
            self.assertEqual(status["windows"][0]["error_code"],"source_changed")
            self.assertEqual(status["completed_core_ms"],0)

    def test_payload_tamper_rejected(self):
        with database(self.data) as conn:
            with patch("cliplard.long_transcription.transcribe_window",return_value=self.provider.transcript):
                self.work(conn,0)
                self.work(conn,1)
            conn.execute("UPDATE long_transcription_windows SET payload_json='{}' WHERE run_id=? AND window_index=0",(self.rid,))
            conn.commit()
            with self.assertRaises(ValueError):
                merged_run(conn,self.cid,self.rid,clock=lambda:12)

    def test_schema18_upgrade_preserves_existing_records(self):
        with database(self.data) as conn:
            conn.execute("DROP TABLE local_write_recovery")
            conn.execute("DROP TABLE long_window_execution_observations")
            conn.execute("DROP TABLE advisory_caption_generation")
            conn.execute("DROP TABLE advisory_caption_revisions")
            conn.execute("DROP INDEX advisory_draft_campaign_identity")
            conn.execute("DROP TABLE advisory_edit_drafts")
            conn.execute("DROP TABLE advisory_clip_lineage")
            conn.execute("DROP INDEX long_run_campaign_identity")
            conn.execute("DROP TABLE long_window_attempt_evidence")
            conn.execute("DROP TABLE IF EXISTS media_runtime_attempts")
            conn.execute("DROP TABLE synthetic_daily_metrics")
            conn.execute("DROP TABLE translation_revisions")
            conn.execute("DROP TABLE metadata_revisions")
            conn.execute("DROP TABLE mock_publication_attempts")
            conn.execute("DROP TABLE mock_publication_slots")
            conn.execute("DROP TABLE publication_drafts")
            conn.execute("DROP TABLE mock_accounts")
            conn.execute("DROP TABLE activity_events")
            conn.execute("DROP TABLE scheduler_campaign_schedules")
            conn.execute("DROP TABLE scheduler_state")
            conn.execute("DROP TABLE branding_templates")
            conn.execute("DROP TABLE export_caption_revisions")
            conn.execute("DROP TABLE caption_revisions")
            conn.execute("DROP TABLE timeline_revisions")
            conn.execute("DROP TABLE crop_generation_policies")
            conn.execute("DROP TABLE crop_generation_tasks")
            conn.execute("DROP TABLE transcription_cache")
            conn.execute("DROP TABLE transcription_cache_stats")
            conn.execute("DROP TABLE campaign_model_preferences")
            conn.execute("DROP TABLE local_models")
            conn.execute("DROP TABLE long_transcription_windows")
            conn.execute("DROP TABLE long_transcription_runs")
            conn.execute("DROP TABLE IF EXISTS synthetic_learning_revisions")
            conn.execute("PRAGMA user_version=18")
        with database(self.data) as conn:
            self.assertEqual(conn.execute("PRAGMA user_version").fetchone()[0],SCHEMA_VERSION)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM local_permissions").fetchone()[0],1)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM long_transcription_runs").fetchone()[0],0)


    def new_run(self,conn,config="a"*64):
        return create_run(conn,self.cid,self.sid,total_ms=2000,core_ms=1000,context_ms=0,
            provider="fixture",model="synthetic",simulated=True,device="cpu",config_sha256=config,
            confirmed=True,clock=lambda:12)["id"]

    def test_cache_hit_reuses_completed_window_without_inference(self):
        from cliplard.transcription_cache import cache_report
        with database(self.data) as conn:
            with patch("cliplard.long_transcription.transcribe_window",return_value=self.provider.transcript):
                self.work(conn,0,runtime_sha256="c"*64)
            self.rid=self.new_run(conn)
            with patch("cliplard.long_transcription.transcribe_window") as infer:
                status=self.work(conn,0,runtime_sha256="c"*64)
                infer.assert_not_called()
            self.assertEqual(status["completed_core_ms"],1000)
            report=cache_report(conn,self.cid,before=100)
            self.assertEqual((report["entries"],report["hits"],report["misses"],report["stale_entries"],report["deleted"]),(1,1,1,1,0))
            self.assertEqual(cache_report(conn,self.other)["entries"],0)

    def test_cache_runtime_and_configuration_isolation(self):
        from cliplard.transcription_cache import cache_report
        with database(self.data) as conn:
            with patch("cliplard.long_transcription.transcribe_window",return_value=self.provider.transcript) as infer:
                self.work(conn,0,runtime_sha256="c"*64)
                self.rid=self.new_run(conn)
                self.work(conn,0,runtime_sha256="d"*64)
                self.rid=self.new_run(conn,config="b"*64)
                self.work(conn,0,runtime_sha256="c"*64,config_sha256="b"*64)
                self.assertEqual(infer.call_count,3)
            report=cache_report(conn,self.cid)
            self.assertEqual((report["hits"],report["misses"],report["entries"]),(0,3,3))

    def test_cache_revocation_blocks_hit(self):
        from cliplard.transcription_cache import cache_report
        with database(self.data) as conn:
            with patch("cliplard.long_transcription.transcribe_window",return_value=self.provider.transcript):
                self.work(conn,0,runtime_sha256="c"*64)
            self.rid=self.new_run(conn)
            revoke_local_permission(conn,self.cid,self.path)
            conn.commit()
            with self.assertRaises(ValueError):
                self.work(conn,0,runtime_sha256="c"*64)
            self.assertEqual(cache_report(conn,self.cid)["hits"],0)

    def test_cache_corruption_fails_closed(self):
        from cliplard.transcription_cache import cache_report
        with database(self.data) as conn:
            with patch("cliplard.long_transcription.transcribe_window",return_value=self.provider.transcript):
                self.work(conn,0,runtime_sha256="c"*64)
            conn.execute("UPDATE long_transcription_windows SET payload_json='{}' WHERE run_id=? AND window_index=0",(self.rid,))
            conn.commit()
            self.rid=self.new_run(conn)
            with self.assertRaises(ValueError):
                self.work(conn,0,runtime_sha256="c"*64)
            self.assertEqual(cache_report(conn,self.cid)["hits"],0)
            self.assertEqual(run_status(conn,self.cid,self.rid)["completed_core_ms"],0)

    def test_default_worker_does_not_cache(self):
        from cliplard.transcription_cache import cache_report
        with database(self.data) as conn:
            with patch("cliplard.long_transcription.transcribe_window",return_value=self.provider.transcript):
                self.work(conn,0)
            report=cache_report(conn,self.cid)
            self.assertEqual((report["entries"],report["hits"],report["misses"]),(0,0,0))


    def test_long_quality_requires_complete_eligible_run(self):
        from cliplard.transcript_quality import long_quality
        with database(self.data) as conn:
            with self.assertRaises(ValueError):
                long_quality(conn,self.cid,self.rid,clock=lambda:12)
            with patch("cliplard.long_transcription.transcribe_window",return_value=self.provider.transcript):
                self.work(conn,0)
                self.work(conn,1)
            result=long_quality(conn,self.cid,self.rid,clock=lambda:12)
            self.assertEqual(result["segment_coverage_ms"],1600)
            self.assertTrue(result["simulated"])
            revoke_local_permission(conn,self.cid,self.path)
            conn.commit()
            with self.assertRaises(ValueError):
                long_quality(conn,self.cid,self.rid,clock=lambda:12)

    def test_window_claim_snapshot_preserves_ownership_and_attempt_gates(self):
        from cliplard.long_transcription import _check_window_claim
        with database(self.data) as conn:
            with conn:
                conn.execute("BEGIN IMMEDIATE")
                statements=[]
                conn.set_trace_callback(statements.append)
                try:
                    _check_window_claim(conn,self.cid,self.rid,0)
                finally:
                    conn.set_trace_callback(None)
                self.assertEqual(sum(s.lstrip().upper().startswith("SELECT") for s in statements),1)
                with self.assertRaisesRegex(ValueError,"Window not claimable"):
                    _check_window_claim(conn,self.cid,self.rid,2)
                with self.assertRaisesRegex(ValueError,"Window not claimable"):
                    _check_window_claim(conn,self.other,self.rid,0)
                conn.execute("INSERT INTO media_slots VALUES ('fixture','transcribe',10)")
                conn.execute("""UPDATE long_transcription_windows SET state='running',slot_id='fixture',
                    attempts=1 WHERE run_id=? AND window_index=0""",(self.rid,))
                for index in (0,1,2):
                    with self.assertRaises(ResourceDeferred) as deferred:
                        _check_window_claim(conn,self.cid,self.rid,index)
                    self.assertEqual(deferred.exception.reasons,("run_active",))
                conn.execute("""UPDATE long_transcription_windows SET state='queued',slot_id=NULL,
                    attempts=3 WHERE run_id=? AND window_index=0""",(self.rid,))
                conn.execute("DELETE FROM media_slots WHERE id='fixture'")
                with self.assertRaisesRegex(ValueError,"Window not claimable"):
                    _check_window_claim(conn,self.cid,self.rid,0)
                _check_window_claim(conn,self.cid,self.rid,1)
            self.assertFalse(conn.in_transaction)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM media_slots").fetchone()[0],0)

    def test_configured_run_cli_pins_model_without_loading_or_claiming(self):
        from cliplard.__main__ import main
        from cliplard.local_models import register_model,set_preference
        from cliplard.whisper_adapter import _REQUIRED
        from contextlib import redirect_stdout,redirect_stderr
        from io import StringIO
        import json
        directory=self.path.parent/"model"
        directory.mkdir()
        for name in _REQUIRED:
            (directory/name).write_bytes(b"synthetic model asset")
        with database(self.data) as conn:
            model=register_model(conn,directory,"local-test",confirmed=True)
            selected=set_preference(conn,self.cid,model["id"],
                {"device":"cpu","compute_type":"int8","cpu_threads":2,"language":"en","beam_size":5},
                confirmed=True)["preference"]
        digest=selected["config_sha256"]
        base=["--data-dir",str(self.data),"long-transcription-create",self.cid,self.sid,
              "--total-ms","2000","--core-ms","1000","--context-ms","0"]
        def run(args):
            with redirect_stdout(StringIO()) as out,redirect_stderr(StringIO()), \
                 patch("cliplard.whisper_adapter.LocalWhisper._load",side_effect=AssertionError("no model load")), \
                 patch("cliplard.long_transcription.transcribe_window",side_effect=AssertionError("no inference")):
                code=main(args)
            return code,out.getvalue()
        self.assertEqual(run(base+["--config-sha256","b"*64,"--confirm-plan"])[0],1)
        code,raw=run(base+["--config-sha256",digest,"--confirm-plan"])
        self.assertEqual(code,0)
        result=json.loads(raw)
        self.assertEqual(result["config_sha256"],digest)
        for flag in ("duration_verified","runtime_verified","worker_started","launch_authorized","publishing_enabled"):
            self.assertIs(result[flag],False)
        self.assertFalse(result["simulated"])
        self.assertEqual([w["state"] for w in result["windows"]],["queued","queued"])
        self.assertNotIn(str(directory),raw)
        with database(self.data) as conn:
            self.assertEqual(conn.execute("SELECT provider,model,config_sha256 FROM long_transcription_runs WHERE id=?",
                (result["id"],)).fetchone(),("faster-whisper","local-test",digest))
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM media_slots").fetchone()[0],0)
        (directory/"model.bin").write_bytes(b"changed")
        self.assertEqual(run(base+["--config-sha256",digest,"--confirm-plan"])[0],1)
        with database(self.data) as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM long_transcription_runs").fetchone()[0],2)

    def test_long_control_cli_requires_current_attempt_and_stopped_confirmation(self):
        from cliplard.__main__ import main
        from contextlib import redirect_stdout,redirect_stderr
        from io import StringIO
        import json
        with database(self.data) as conn:
            with patch("cliplard.long_transcription.transcribe_window",side_effect=KeyboardInterrupt):
                with self.assertRaises(KeyboardInterrupt):
                    self.work(conn,0)
        base=["--data-dir",str(self.data)]
        target=[self.cid,self.rid,"0"]
        def run(command,flag,attempts):
            with redirect_stdout(StringIO()) as out,redirect_stderr(StringIO()):
                code=main(base+[command]+target+["--expected-attempts",str(attempts),flag])
            return code,out.getvalue()
        self.assertEqual(run("long-transcription-recover-stopped","--confirm-stopped",0)[0],1)
        with database(self.data) as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM media_slots").fetchone()[0],1)
        code,raw=run("long-transcription-recover-stopped","--confirm-stopped",1)
        self.assertEqual(code,0)
        self.assertEqual(json.loads(raw)["windows"][0]["error_code"],"interrupted")
        code,raw=run("long-transcription-retry","--confirm-retry",1)
        self.assertEqual(code,0)
        self.assertEqual(json.loads(raw)["windows"][0]["state"],"queued")
        with database(self.data) as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM media_slots").fetchone()[0],0)

    def test_long_run_history_is_bounded_scoped_and_matches_partial_progress(self):
        from cliplard.long_run_history import preview
        import json
        with database(self.data) as conn:
            with patch("cliplard.long_transcription.transcribe_window",return_value=self.provider.transcript):
                status=self.work(conn,0)
            # Add a later run with a short final core and two completed windows.
            later=create_run(conn,self.cid,self.sid,total_ms=2500,core_ms=1000,context_ms=0,
                provider="fixture",model="synthetic",simulated=True,device="cpu",config_sha256="a"*64,
                confirmed=True,clock=lambda:20)["id"]
            conn.execute("""UPDATE long_transcription_windows SET state='completed',
                payload_json='{}',payload_sha256=? WHERE run_id=? AND window_index IN (0,2)""",("0"*64,later))
            conn.commit()
            for i in range(25):
                create_run(conn,self.cid,self.sid,total_ms=1000,core_ms=1000,context_ms=0,
                    provider="fixture",model="synthetic",simulated=True,device="cpu",config_sha256="a"*64,
                    confirmed=True,clock=lambda:30+i)
            before=conn.total_changes
            statements=[]
            conn.set_trace_callback(statements.append)
            try:
                first=preview(conn,self.cid)
            finally:
                conn.set_trace_callback(None)
            self.assertEqual(first["total"],27)
            self.assertEqual(len(first["items"]),25)
            self.assertEqual([x["created_at"] for x in first["items"]],list(range(54,29,-1)))
            self.assertEqual(sum(s.lstrip().upper().startswith(("SELECT","WITH")) for s in statements),3)
            final=preview(conn,self.cid,page=40000)
            self.assertEqual(final["page"],1)
            self.assertEqual([x["id"] for x in final["items"]],[later,self.rid])
            self.assertEqual(final["items"][0]["completed_core_ms"],1500)
            self.assertEqual(final["items"][1]["completed_core_ms"],status["completed_core_ms"])
            self.assertEqual(final["items"][0]["window_counts"],{"queued":1,"running":0,"completed":2,"failed":0})
            self.assertEqual(preview(conn,self.other)["items"],[])
            self.assertNotIn(str(self.path),json.dumps(final))
            self.assertFalse(final["payload_integrity_verified"])
            self.assertFalse(final["launch_authorized"])
            self.assertEqual(conn.total_changes,before)
            self.assertFalse(conn.in_transaction)
            conn.execute("DELETE FROM long_transcription_windows WHERE run_id=? AND window_index=1",(later,))
            conn.commit()
            with self.assertRaisesRegex(ValueError,"Invalid long transcription journal"):
                preview(conn,self.cid,page=1)

    def test_long_run_history_cli_requires_existing_database(self):
        from cliplard.__main__ import main
        from contextlib import redirect_stdout,redirect_stderr
        from io import StringIO
        import json
        missing=self.path.parent/"absent-history"
        with redirect_stdout(StringIO()),redirect_stderr(StringIO()):
            self.assertEqual(main(["--data-dir",str(missing),"long-transcription-list",self.cid]),1)
        self.assertFalse(missing.exists())
        db=self.data/"cliplard.sqlite3"
        before=db.read_bytes()
        with redirect_stdout(StringIO()) as out,redirect_stderr(StringIO()), \
             patch("cliplard.__main__.database",side_effect=AssertionError("no migrating storage")):
            self.assertEqual(main(["--data-dir",str(self.data),"long-transcription-list",self.cid]),0)
        result=json.loads(out.getvalue())
        self.assertEqual(result["items"][0]["id"],self.rid)
        self.assertTrue(result["read_only"])
        self.assertEqual(db.read_bytes(),before)

    def test_configured_preflight_checks_duration_and_fences_changed_permission(self):
        from cliplard.long_run_preflight import review
        from cliplard.long_transcription import create_configured_run
        from cliplard.local_models import register_model,set_preference
        from cliplard.whisper_adapter import _REQUIRED
        from cliplard.media_tools import MediaInfo
        import json
        directory=self.path.parent/"preflight-model"
        directory.mkdir()
        for name in _REQUIRED:
            (directory/name).write_bytes(b"synthetic model")
        with database(self.data) as conn:
            model=register_model(conn,directory,"preflight-test",confirmed=True)
            digest=set_preference(conn,self.cid,model["id"],
                {"device":"cpu","compute_type":"int8","cpu_threads":2,"language":"en","beam_size":5},
                confirmed=True)["preference"]["config_sha256"]
            rid=create_configured_run(conn,self.cid,self.sid,total_ms=2000,core_ms=1000,
                context_ms=0,expected_config_sha256=digest,confirmed=True,clock=lambda:10)["id"]
            def probe(tool,snapshot):
                self.assertNotEqual(snapshot,self.path)
                self.assertEqual(snapshot.read_bytes(),self.path.read_bytes())
                return MediaInfo(2.0,1920,1080,30.0,True)
            with patch("cliplard.long_run_preflight.probe_snapshot",side_effect=probe) as called, \
                 patch("cliplard.whisper_adapter.LocalWhisper._load",side_effect=AssertionError("no inference")):
                with self.assertRaises(ValueError):
                    review(conn,self.cid,rid,self.tool,self.sample)
                with self.assertRaises(ValueError):
                    review(conn,self.other,rid,self.tool,self.sample,confirmed=True)
                with self.assertRaises(ResourceDeferred):
                    review(conn,self.cid,rid,self.tool,Resources(),confirmed=True)
                called.assert_not_called()
                result=review(conn,self.cid,rid,self.tool,self.sample,confirmed=True,clock=lambda:11)
                called.assert_called_once()
            self.assertTrue(result["container_duration_matches"])
            self.assertTrue(result["registered_model_bytes_checked"])
            self.assertTrue(result["source_permission_checked"])
            for flag in ("duration_verified","runtime_verified","decoded_audio_coverage_verified",
                         "worker_started","cache_authorized","launch_authorized","publishing_enabled"):
                self.assertIs(result[flag],False)
            self.assertNotIn(str(directory),json.dumps(result))
            with patch("cliplard.long_run_preflight.probe_snapshot",
                       return_value=MediaInfo(2.25,1920,1080,30.0,False)):
                mismatch=review(conn,self.cid,rid,self.tool,self.sample,confirmed=True,clock=lambda:11)
            self.assertEqual(mismatch["container_duration_ms"],2250)
            self.assertIn("container_duration_mismatch",mismatch["blockers"])
            self.assertIn("audio_missing",mismatch["blockers"])
            def revoke(*args):
                with database(self.data) as other:
                    revoke_local_permission(other,self.cid,self.path)
                return MediaInfo(2.0,1920,1080,30.0,True)
            with patch("cliplard.long_run_preflight.probe_snapshot",side_effect=revoke):
                with self.assertRaises(ValueError):
                    review(conn,self.cid,rid,self.tool,self.sample,confirmed=True,clock=lambda:11)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM media_slots").fetchone()[0],0)
            self.assertEqual([w["attempts"] for w in run_status(conn,self.cid,rid)["windows"]],[0,0])
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM transcripts").fetchone()[0],0)

    def test_preflight_decodes_only_selected_window_and_rechecks_model(self):
        from cliplard.__main__ import main
        from cliplard.long_run_preflight import review
        from cliplard.long_transcription import create_configured_run
        from cliplard.local_models import register_model,set_preference
        from cliplard.whisper_adapter import _REQUIRED
        from cliplard.media_tools import MediaInfo
        from contextlib import redirect_stdout,redirect_stderr
        from io import StringIO
        import json
        directory=self.path.parent/"decode-model"
        directory.mkdir()
        for name in _REQUIRED:
            (directory/name).write_bytes(b"synthetic model")
        with database(self.data) as conn:
            model=register_model(conn,directory,"decode-test",confirmed=True)
            digest=set_preference(conn,self.cid,model["id"],
                {"device":"cpu","compute_type":"int8","cpu_threads":2,"language":"en","beam_size":5},
                confirmed=True)["preference"]["config_sha256"]
            rid=create_configured_run(conn,self.cid,self.sid,total_ms=2500,core_ms=1000,
                context_ms=100,expected_config_sha256=digest,confirmed=True,clock=lambda:10)["id"]
        def decode(args,timeout,limit):
            self.assertEqual(limit,600*32)
            self.assertEqual(args[args.index("-ss")+1],"1.900")
            self.assertEqual(args[args.index("-t")+1],"0.600")
            self.assertNotEqual(args[args.index("-i")+1],str(self.path))
            return bytes(limit)
        with patch("cliplard.long_run_preflight.probe_snapshot",return_value=MediaInfo(2.5,1920,1080,30.0,True)), \
             patch("cliplard.segmented_audio._run",side_effect=decode) as decoded, \
             patch("cliplard.whisper_adapter.LocalWhisper._load",side_effect=AssertionError("no inference")), \
             patch("cliplard.__main__.sample_media",return_value=self.sample):
            with database(self.data) as conn:
                for options in ({"ffmpeg":self.tool},{"window_index":2},
                                {"ffmpeg":self.tool,"window_index":3},
                                {"ffmpeg":self.tool,"window_index":True}):
                    with self.assertRaises(ValueError):
                        review(conn,self.cid,rid,self.tool,self.sample,confirmed=True,**options)
            decoded.assert_not_called()
            with redirect_stdout(StringIO()) as out,redirect_stderr(StringIO()):
                code=main(["--data-dir",str(self.data),"long-transcription-preflight",self.cid,rid,
                    "--ffprobe",str(self.tool),"--confirm-probe","--ffmpeg",str(self.tool),"--window-index","2"])
            self.assertEqual(code,0)
            decoded.assert_called_once()
            result=json.loads(out.getvalue())
            self.assertEqual(result["checked_window"],{"index":2,"start_ms":1900,"end_ms":2500,
                "expected_samples":9600,"decoded_samples":9600,"status":"exact_sample_count"})
            self.assertTrue(result["window_sample_count_verified"])
            for flag in ("decoded_audio_coverage_verified","duration_verified","runtime_verified",
                         "seek_accuracy_verified","cache_authorized","launch_authorized"):
                self.assertIs(result[flag],False)
        with database(self.data) as conn:
            with patch("cliplard.long_run_preflight.probe_snapshot",return_value=MediaInfo(2.5,1920,1080,30.0,True)), \
                 patch("cliplard.segmented_audio._run",return_value=b"short"):
                result=review(conn,self.cid,rid,self.tool,self.sample,confirmed=True,ffmpeg=self.tool,window_index=2)
            self.assertEqual(result["checked_window"]["status"],"decode_failed")
            self.assertFalse(result["window_sample_count_verified"])
            self.assertIn("window_decode_failed",result["blockers"])
            with patch("cliplard.long_run_preflight.probe_snapshot",return_value=MediaInfo(2.4,1920,1080,30.0,True)), \
                 patch("cliplard.segmented_audio._run",side_effect=AssertionError("no decode on mismatch")):
                result=review(conn,self.cid,rid,self.tool,self.sample,confirmed=True,ffmpeg=self.tool,window_index=2)
            self.assertEqual(result["checked_window"]["status"],"not_attempted")
            def changed(*args):
                (directory/"model.bin").write_bytes(b"changed")
                return bytes(600*32)
            with patch("cliplard.long_run_preflight.probe_snapshot",return_value=MediaInfo(2.5,1920,1080,30.0,True)), \
                 patch("cliplard.segmented_audio._run",side_effect=changed):
                with self.assertRaises(ValueError):
                    review(conn,self.cid,rid,self.tool,self.sample,confirmed=True,ffmpeg=self.tool,window_index=2)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM media_slots").fetchone()[0],0)
            self.assertEqual([w["attempts"] for w in run_status(conn,self.cid,rid)["windows"]],[0,0,0])

    def test_experimental_configured_worker_fences_and_no_cache(self):
        from cliplard import long_transcription as long
        from cliplard import long_execution_storage as storage
        from cliplard.long_execution_reader import preview as inspect_observations
        from cliplard.long_configured_worker import work_configured
        from cliplard.long_transcription import create_configured_run
        from cliplard.local_models import register_model,set_preference
        from cliplard.whisper_adapter import _REQUIRED
        from cliplard.media_tools import MediaInfo
        directory=self.path.parent/"worker-model"
        directory.mkdir()
        for name in _REQUIRED:
            (directory/name).write_bytes(b"synthetic model")
        with database(self.data) as conn:
            model=register_model(conn,directory,"worker-test",confirmed=True)
            digest=set_preference(conn,self.cid,model["id"],
                {"device":"cpu","compute_type":"int8","cpu_threads":2,"language":"en","beam_size":5},
                confirmed=True)["preference"]["config_sha256"]
            rid=create_configured_run(conn,self.cid,self.sid,total_ms=2000,core_ms=1000,
                context_ms=0,expected_config_sha256=digest,confirmed=True,clock=lambda:10)["id"]
            def work(index,**overrides):
                options={"expected_attempts":0,"expected_config_sha256":digest,
                         "expected_review_sha256":"b"*64,"ram_bytes":GIB,"vram_bytes":0,
                         "confirmed":True,"clock":lambda:11,**overrides}
                return work_configured(conn,self.cid,rid,index,self.tool,self.tool,
                    options.pop("sample",self.sample),**options)
            with patch("cliplard.long_configured_worker.review_runtime",return_value={"package_metadata_complete":True}), \
                 patch("cliplard.long_configured_worker.probe_snapshot",return_value=MediaInfo(2.0,1920,1080,30.0,True)), \
                 patch("cliplard.segmented_audio._run",return_value=bytes(32000)), \
                 patch("cliplard.whisper_adapter.LocalWhisper.transcribe",return_value=self.provider.transcript) as infer:
                with self.assertRaises(ValueError):
                    work(0,confirmed=False)
                with self.assertRaises(ValueError):
                    work(0,expected_attempts=1)
                with self.assertRaises(ResourceDeferred):
                    work(0,ram_bytes=16*GIB)
                infer.assert_not_called()
                with patch.object(storage,"_check_observation_locked",wraps=long._check_observation_locked) as check:
                    first=work(0)
                check.assert_called_once()
                args=check.call_args.args
                fields,observed_digest=args[-2:]
                self.assertEqual(fields["source_sha256"],hashlib.sha256(self.path.read_bytes()).hexdigest())
                self.assertEqual(fields["source_size_bytes"],len(self.path.read_bytes()))
                self.assertEqual(fields["pcm_sha256"],hashlib.sha256(bytes(32000)).hexdigest())
                self.assertEqual(fields["pcm_size_bytes"],32000)
                self.assertEqual(fields["payload_sha256"],long._hash(args[-3]))
                self.assertEqual((fields["run_id"],fields["window_index"],fields["attempt"]),(rid,0,1))
                self.assertEqual(observed_digest,long.observation_sha256(fields))
                self.assertNotIn("observation_sha256",first)
                self.assertNotIn("pcm_sha256",first)
                self.assertEqual(first["windows"][0]["state"],"completed")
                self.assertTrue(first["experimental"])
                self.assertFalse(first["runtime_verified"])
                self.assertFalse(first["cache_authorized"])
                infer.assert_called_once()
                evidence=conn.execute("""SELECT attempt,config_sha256,review_sha256,state,payload_sha256,error_code
                    FROM long_window_attempt_evidence WHERE run_id=? AND window_index=0""",(rid,)).fetchone()
                self.assertEqual(evidence[:4],(1,digest,"b"*64,"completed"))
                self.assertEqual(evidence[4],conn.execute("SELECT payload_sha256 FROM long_transcription_windows WHERE run_id=? AND window_index=0",
                    (rid,)).fetchone()[0])
                self.assertIsNone(evidence[5])
                receipt=conn.execute("""SELECT observation_sha256,attempt,payload_sha256
                    FROM long_window_execution_observations WHERE run_id=? AND window_index=0""",(rid,)).fetchone()
                self.assertEqual(receipt,(observed_digest,1,evidence[4]))
                inventory=inspect_observations(conn,self.cid,rid,clock=lambda:11)
                self.assertEqual(inventory["recorded_observation_count"],1)
                self.assertFalse(inventory["admission_allowed"])
                def changed(audio):
                    (directory/"model.bin").write_bytes(b"changed")
                    return self.provider.transcript
                infer.side_effect=changed
                second=work(1)
                self.assertEqual(second["windows"][1]["state"],"failed")
                self.assertEqual(second["windows"][1]["error_code"],"window_failed")
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM media_slots").fetchone()[0],0)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM transcription_cache").fetchone()[0],0)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM transcripts").fetchone()[0],0)
            self.assertIsNone(conn.execute("SELECT payload_json FROM long_transcription_windows WHERE run_id=? AND window_index=1",
                (rid,)).fetchone()[0])
            self.assertEqual(conn.execute("SELECT attempt,state,payload_sha256,error_code FROM long_window_attempt_evidence WHERE run_id=? AND window_index=1",
                (rid,)).fetchone(),(1,"failed",None,"window_failed"))
            self.assertEqual(conn.execute("SELECT window_index FROM long_window_execution_observations WHERE run_id=?",(rid,)).fetchall(),[(0,)])

    def test_long_highlight_preview_preserves_absolute_offsets_and_simulation(self):
        from cliplard.highlights import preview_long_highlights
        from cliplard.long_transcription import _encode,_hash
        from cliplard.__main__ import main
        from contextlib import redirect_stdout,redirect_stderr
        from io import StringIO
        import json
        settings={"min_ms":1000,"target_ms":1000,"max_ms":2000,"limit":5}
        with database(self.data) as conn:
            rid=create_run(conn,self.cid,self.sid,total_ms=601000,core_ms=300000,context_ms=0,
                provider="fixture",model="synthetic",simulated=True,device="cpu",config_sha256="a"*64,
                confirmed=True,clock=lambda:10)["id"]
            with self.assertRaises(ValueError):
                preview_long_highlights(conn,self.cid,rid,clock=lambda:12,**settings)
            # Synthetic journal fixtures, not model inference.
            for index,t in enumerate((Transcript("en",300000,()),
                    Transcript("en",300000,(Segment(299000,300000,"Earlier."),)),
                    Transcript("en",1000,(Segment(0,1000,"Final keyword."),)))):
                payload=_encode(t.to_dict())
                conn.execute("""UPDATE long_transcription_windows SET state='completed',
                    payload_json=?,payload_sha256=? WHERE run_id=? AND window_index=?""",
                    (payload,_hash(payload),rid,index))
            conn.commit()
            result=preview_long_highlights(conn,self.cid,rid,clock=lambda:12,keywords=("keyword",),**settings)
            self.assertTrue(result["simulated"])
            self.assertEqual(result["audio_ms"],601000)
            self.assertEqual((result["candidates"][0]["start_ms"],result["candidates"][0]["end_ms"]),(600000,601000))
            self.assertFalse(result["candidate_creation_authorized"])
            self.assertFalse(result["runtime_verified"])
            self.assertFalse(result["publishing_enabled"])
            self.assertNotIn("Final keyword.",json.dumps(result))
            with self.assertRaises(ValueError):
                preview_long_highlights(conn,self.other,rid,clock=lambda:12,**settings)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM transcripts").fetchone()[0],0)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM clip_candidates").fetchone()[0],0)
        with redirect_stdout(StringIO()) as out,redirect_stderr(StringIO()), \
             patch("cliplard.__main__.database",side_effect=AssertionError("no migration")):
            code=main(["--data-dir",str(self.data),"long-transcription-highlights",self.cid,rid,
                "--min-ms","1000","--target-ms","1000","--max-ms","2000","--keyword","keyword"])
        self.assertEqual(code,0)
        self.assertEqual(json.loads(out.getvalue()),result)
        with database(self.data) as conn:
            revoke_local_permission(conn,self.cid,self.path)
            with self.assertRaises(ValueError):
                preview_long_highlights(conn,self.cid,rid,clock=lambda:12,**settings)

    def test_long_proposal_preflight_rechecks_exact_review_without_writes(self):
        from cliplard.long_proposal_preflight import preview
        from cliplard.highlights import preview_long_highlights
        from cliplard.long_transcription import _encode,_hash
        from cliplard.__main__ import main
        from contextlib import redirect_stdout,redirect_stderr
        from io import StringIO
        import json
        settings={"min_ms":1000,"target_ms":1000,"max_ms":2000}
        with database(self.data) as conn:
            payload=_encode(Transcript("en",1000,(Segment(0,1000,"Synthetic."),)).to_dict())
            conn.execute("""UPDATE long_transcription_windows SET state='completed',attempts=1,
                payload_json=?,payload_sha256=? WHERE run_id=?""",(payload,_hash(payload),self.rid))
            conn.commit()
            review=preview_long_highlights(conn,self.cid,self.rid,clock=lambda:12,**settings)
            options={"expected_review_sha256":review["review_sha256"],
                     "proposal_sha256":review["candidates"][0]["proposal_sha256"],**settings}
            result=preview(conn,self.cid,self.rid,clock=lambda:12,**options)
            self.assertTrue(result["exact_review_matched"])
            self.assertTrue(result["proposal_range_compatible"])
            self.assertTrue(result["journal_payload_checks_passed"])
            self.assertEqual(result["proposal"],review["candidates"][0])
            self.assertEqual(result["blockers"],["simulated_run","attempt_evidence_incomplete",
                "runtime_not_verified","media_duration_not_verified","production_lineage_adapter_missing"])
            for flag in ("runtime_verified","media_duration_verified","production_lineage_verified",
                         "candidate_creation_authorized","publishing_enabled"):
                self.assertIs(result[flag],False)
            for overrides in ({"expected_review_sha256":"c"*64},{"proposal_sha256":"d"*64},
                              {"proposal_sha256":"bad"},{"target_ms":2000}):
                with self.assertRaises(ValueError):
                    preview(conn,self.cid,self.rid,clock=lambda:12,**{**options,**overrides})
            with self.assertRaises(ValueError):
                preview(conn,self.other,self.rid,clock=lambda:12,**options)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM transcripts").fetchone()[0],0)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM clip_candidates").fetchone()[0],0)
        db=self.data/"cliplard.sqlite3"
        before=db.read_bytes()
        with redirect_stdout(StringIO()) as out,redirect_stderr(StringIO()), \
             patch("cliplard.__main__.database",side_effect=AssertionError("no migration")):
            code=main(["--data-dir",str(self.data),"long-transcription-proposal-preflight",self.cid,self.rid,
                "--expected-review-sha256",options["expected_review_sha256"],"--proposal-sha256",options["proposal_sha256"],
                "--min-ms","1000","--target-ms","1000","--max-ms","2000"])
        self.assertEqual(code,0)
        self.assertEqual(json.loads(out.getvalue()),result)
        self.assertEqual(db.read_bytes(),before)
        with database(self.data) as conn:
            revoke_local_permission(conn,self.cid,self.path)
            with self.assertRaises(ValueError):
                preview(conn,self.cid,self.rid,clock=lambda:12,**options)

    def test_long_proposal_preflight_complete_recorded_evidence_remains_blocked(self):
        from cliplard.long_proposal_preflight import preview
        from cliplard.highlights import preview_long_highlights
        from cliplard.long_transcription import _encode,_hash
        settings={"min_ms":1000,"target_ms":1000,"max_ms":2000}
        with database(self.data) as conn:
            rid=create_run(conn,self.cid,self.sid,total_ms=601000,core_ms=300000,context_ms=0,
                provider="faster-whisper",model="synthetic-row",simulated=False,device="cpu",
                config_sha256="a"*64,confirmed=True,clock=lambda:10)["id"]
            for index,transcript in enumerate((Transcript("en",300000,()),Transcript("en",300000,()),
                    Transcript("en",1000,(Segment(0,1000,"Synthetic final."),)))):
                payload=_encode(transcript.to_dict())
                digest=_hash(payload)
                conn.execute("""UPDATE long_transcription_windows SET state='completed',attempts=1,
                    payload_json=?,payload_sha256=? WHERE run_id=? AND window_index=?""",(payload,digest,rid,index))
                conn.execute("INSERT INTO long_window_attempt_evidence VALUES (?,?,?,?,?,?,'completed',?,NULL)",
                    (rid,index,1,"a"*64,"b"*64,11,digest))
            conn.commit()
            review=preview_long_highlights(conn,self.cid,rid,clock=lambda:12,**settings)
            proposal=review["candidates"][0]
            self.assertEqual((proposal["start_ms"],proposal["end_ms"]),(600000,601000))
            result=preview(conn,self.cid,rid,clock=lambda:12,expected_review_sha256=review["review_sha256"],
                           proposal_sha256=proposal["proposal_sha256"],**settings)
            self.assertFalse(result["simulated"])
            self.assertTrue(result["all_completed_windows_have_evidence"])
            self.assertEqual(result["blockers"],["legacy_transcript_duration_exceeded",
                "runtime_not_verified","media_duration_not_verified","production_lineage_adapter_missing"])
            self.assertFalse(result["candidate_creation_authorized"])
            self.assertFalse(result["publishing_enabled"])
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM transcripts").fetchone()[0],0)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM clip_candidates").fetchone()[0],0)

    def test_recorded_provenance_inventory_remains_non_authorizing(self):
        from cliplard.long_provenance_review import preview,report
        from cliplard.long_transcription import _encode,_hash,merged_run
        from cliplard.eligibility import revoke_local_permission
        with database(self.data) as conn:
            rid=create_run(conn,self.cid,self.sid,total_ms=601000,core_ms=300000,context_ms=0,
                provider="faster-whisper",model="synthetic-row",simulated=False,device="cpu",
                config_sha256="a"*64,confirmed=True,clock=lambda:10)["id"]
            for index,transcript in enumerate((Transcript("en",300000,()),Transcript("en",300000,()),
                    Transcript("en",1000,(Segment(0,1000,"Private synthetic text."),)))):
                payload=_encode(transcript.to_dict())
                digest=_hash(payload)
                conn.execute("""UPDATE long_transcription_windows SET state='completed',attempts=1,
                    payload_json=?,payload_sha256=? WHERE run_id=? AND window_index=?""",(payload,digest,rid,index))
                conn.execute("INSERT INTO long_window_attempt_evidence VALUES (?,?,?,?,?,?,'completed',?,NULL)",
                    (rid,index,1,"a"*64,"b"*64,11,digest))
            conn.commit()
            def selection():
                merged=merged_run(conn,self.cid,rid,clock=lambda:12)
                return {"expected_journal_sha256":merged["journal_sha256"],
                        "expected_attempt_evidence_sha256":merged["attempt_evidence_sha256"]}
            options=selection()
            first=preview(conn,self.cid,rid,**options,clock=lambda:12)
            self.assertEqual(report(self.data,self.cid,rid,**options,clock=lambda:12),first)
            self.assertEqual((first["window_count"],first["recorded_final_attempt_count"],
                              first["missing_final_attempt_count"],first["distinct_recorded_runtime_reviews"]),(3,3,0,1))
            self.assertFalse(first["simulated"])
            self.assertNotIn("Private synthetic text.",_encode(first))
            self.assertNotIn(str(self.path),_encode(first))
            for flag in ("runtime_verified","inference_provenance_verified","media_duration_verified",
                         "native_seek_verified","admission_allowed","rendering_enabled","publishing_enabled"):
                self.assertIs(first[flag],False)
            self.assertIn("trusted_execution_receipts_missing",first["blockers"])
            self.assertEqual(preview(conn,self.cid,rid,**options,expected_inventory_sha256=first["inventory_sha256"],clock=lambda:12),
                             {**first,"expected_inventory_matched":True})
            with self.assertRaises(ValueError):
                preview(conn,self.other,rid,**options,clock=lambda:12)
            conn.execute("BEGIN")
            with self.assertRaises(ValueError):
                preview(conn,self.cid,rid,**options,clock=lambda:12)
            self.assertTrue(conn.in_transaction)
            conn.rollback()
            conn.execute("UPDATE long_window_attempt_evidence SET review_sha256=? WHERE run_id=? AND window_index=1",
                         ("c"*64,rid))
            conn.commit()
            with self.assertRaises(ValueError):
                preview(conn,self.cid,rid,**options,clock=lambda:12)
            mixed_options=selection()
            mixed=preview(conn,self.cid,rid,**mixed_options,clock=lambda:12)
            self.assertEqual(mixed["distinct_recorded_runtime_reviews"],2)
            self.assertIn("mixed_recorded_runtime_reviews",mixed["blockers"])
            self.assertNotEqual(first["window_inventory_sha256"],mixed["window_inventory_sha256"])
            with self.assertRaises(ValueError):
                preview(conn,self.cid,rid,**mixed_options,expected_inventory_sha256=first["inventory_sha256"],clock=lambda:12)
            conn.execute("DELETE FROM long_window_attempt_evidence WHERE run_id=? AND window_index=2",(rid,))
            conn.commit()
            partial_options=selection()
            partial=preview(conn,self.cid,rid,**partial_options,clock=lambda:12)
            self.assertEqual((partial["recorded_final_attempt_count"],partial["missing_final_attempt_count"],
                              partial["unrecorded_attempt_count"]),(2,1,1))
            self.assertIn("final_attempt_evidence_missing",partial["blockers"])
            self.assertIn("attempt_history_incomplete",partial["blockers"])
            self.assertFalse(partial["admission_allowed"])
            revoke_local_permission(conn,self.cid,self.path)
            conn.commit()
            with self.assertRaises(ValueError):
                report(self.data,self.cid,rid,**partial_options,clock=lambda:12)

    def test_long_clip_lineage_projection_preserves_source_origin(self):
        from cliplard.long_clip_lineage import preview,_project
        from cliplard.highlights import preview_long_highlights
        from cliplard.long_transcription import _encode,_hash
        from cliplard.transcription import Word
        from cliplard.segmented_audio import MergedAudio
        settings={"min_ms":1000,"target_ms":1000,"max_ms":2000}
        merged=MergedAudio("en",601000,(Segment(600000,601000,"Synthetic.",
            (Word(600100,600900,"Synthetic."),)),),0,0)
        clip,digest=_project(merged,600000,601000)
        self.assertEqual(clip.audio_ms,1000)
        self.assertEqual((clip.segments[0].start_ms,clip.segments[0].end_ms),(0,1000))
        self.assertEqual((clip.segments[0].words[0].start_ms,clip.segments[0].words[0].end_ms),(100,900))
        for start,end in ((599000,600500),(600001,601000),(0,1000),(600000,601001)):
            with self.assertRaises(ValueError):
                _project(merged,start,end)
        with database(self.data) as conn:
            rid=create_run(conn,self.cid,self.sid,total_ms=601000,core_ms=300000,context_ms=0,
                provider="fixture",model="synthetic",simulated=True,device="cpu",config_sha256="a"*64,
                confirmed=True,clock=lambda:10)["id"]
            for index,transcript in enumerate((Transcript("en",300000,()),Transcript("en",300000,()),clip)):
                payload=_encode(transcript.to_dict())
                conn.execute("""UPDATE long_transcription_windows SET state='completed',attempts=1,
                    payload_json=?,payload_sha256=? WHERE run_id=? AND window_index=?""",(payload,_hash(payload),rid,index))
            conn.commit()
            review=preview_long_highlights(conn,self.cid,rid,clock=lambda:12,**settings)
            options={"expected_review_sha256":review["review_sha256"],
                     "proposal_sha256":review["candidates"][0]["proposal_sha256"],**settings}
            result=preview(conn,self.cid,rid,clock=lambda:12,**options)
            self.assertEqual((result["source_start_ms"],result["source_end_ms"],result["clip_audio_ms"]),(600000,601000,1000))
            self.assertEqual(result["clip_transcript_sha256"],digest)
            self.assertEqual(result["journal_sha256"],review["journal_sha256"])
            self.assertEqual(result["config_sha256"],"a"*64)
            self.assertEqual(result["word_count"],1)
            self.assertEqual(preview(conn,self.cid,rid,clock=lambda:12,**options),result)
            self.assertNotIn("Synthetic.",_encode(result))
            for flag in ("runtime_verified","media_duration_verified","production_lineage_verified",
                         "legacy_insert_authorized","candidate_creation_authorized","publishing_enabled"):
                self.assertIs(result[flag],False)
            with self.assertRaises(ValueError):
                preview(conn,self.other,rid,clock=lambda:12,**options)
            with self.assertRaises(ValueError):
                preview(conn,self.cid,rid,clock=lambda:12,**{**options,"proposal_sha256":"d"*64})
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM transcripts").fetchone()[0],0)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM clip_candidates").fetchone()[0],0)
            revoke_local_permission(conn,self.cid,self.path)
            with self.assertRaises(ValueError):
                preview(conn,self.cid,rid,clock=lambda:12,**options)

    def test_advisory_caption_trim_preview_binds_lineage_and_source_origin(self):
        from cliplard.long_clip_lineage import preview as lineage_preview
        from cliplard.long_caption_compatibility import preview,report
        from cliplard.highlights import preview_long_highlights
        from cliplard.long_transcription import _encode,_hash
        from cliplard.transcription import Word
        settings={"min_ms":1000,"target_ms":3000,"max_ms":4000}
        with database(self.data) as conn:
            rid=create_run(conn,self.cid,self.sid,total_ms=603000,core_ms=300000,context_ms=0,
                provider="fixture",model="synthetic",simulated=True,device="cpu",config_sha256="a"*64,
                confirmed=True,clock=lambda:10)["id"]
            clip=Transcript("en",3000,(
                Segment(0,1000,"Private first.",(Word(100,900,"Private first."),)),
                Segment(1500,3000,"Private second.",(Word(1600,2900,"Private second."),))))
            for index,transcript in enumerate((Transcript("en",300000,()),Transcript("en",300000,()),clip)):
                payload=_encode(transcript.to_dict())
                conn.execute("""UPDATE long_transcription_windows SET state='completed',attempts=1,
                    payload_json=?,payload_sha256=? WHERE run_id=? AND window_index=?""",(payload,_hash(payload),rid,index))
            conn.commit()
            review=preview_long_highlights(conn,self.cid,rid,clock=lambda:12,**settings)
            options={"expected_review_sha256":review["review_sha256"],
                "proposal_sha256":review["candidates"][0]["proposal_sha256"],**settings}
            projection=lineage_preview(conn,self.cid,rid,clock=lambda:12,**options)
            self.assertEqual((projection["source_start_ms"],projection["source_end_ms"]),(600000,603000))
            options.update(expected_lineage_sha256=projection["lineage_sha256"],
                           trim_start_ms=1000,trim_end_ms=3000,mode="emphasis")
            result=preview(conn,self.cid,rid,clock=lambda:12,**options)
            self.assertEqual((result["source_start_ms"],result["source_end_ms"],result["duration_ms"]),(601000,603000,2000))
            self.assertEqual((result["cue_count"],result["cue_coverage_ms"]),(1,1300))
            self.assertEqual(result["cue_intervals_sha256"],_hash(_encode([[601600,602900]])))
            self.assertTrue(result["srt_compatible"])
            self.assertNotIn("Private",_encode(result))
            from cliplard.advisory_edit_recipe import build,decode,replay_options,match_report
            raw,draft_digest=build(result,**settings,limit=5)
            recipe=decode(raw,draft_digest)
            replay=preview(conn,self.cid,rid,clock=lambda:12,**replay_options(recipe))
            self.assertTrue(match_report(recipe,replay))
            self.assertEqual(replay,{**result,"expected_compatibility_matched":True})
            wrong_raw,wrong_digest=build(result,**settings,limit=6)
            with self.assertRaises(ValueError):
                preview(conn,self.cid,rid,clock=lambda:12,**replay_options(decode(wrong_raw,wrong_digest)))
            self.assertEqual(preview(conn,self.cid,rid,clock=lambda:12,**options,
                expected_compatibility_sha256=result["compatibility_sha256"]),{**result,"expected_compatibility_matched":True})
            empty=preview(conn,self.cid,rid,clock=lambda:12,**{**options,"trim_start_ms":500,"trim_end_ms":1500})
            self.assertEqual((empty["cue_count"],empty["cue_coverage_ms"],empty["srt_bytes"]),(0,0,0))
            self.assertIsNone(empty["srt_sha256"])
            self.assertFalse(empty["srt_compatible"])
            for flag in ("editing_authorized","caption_export_authorized","candidate_creation_authorized","rendering_enabled","publishing_enabled"):
                self.assertIs(result[flag],False)
            for overrides in ({"expected_lineage_sha256":None},{"expected_lineage_sha256":"0"*64},
                              {"expected_compatibility_sha256":"0"*64},{"trim_start_ms":True},
                              {"trim_start_ms":2001},{"trim_end_ms":3001},{"mode":"unknown"}):
                with self.subTest(overrides=overrides),self.assertRaises(ValueError):
                    preview(conn,self.cid,rid,clock=lambda:12,**{**options,**overrides})
            with self.assertRaises(ValueError):
                preview(conn,self.other,rid,clock=lambda:12,**options)
            for table in ("advisory_caption_revisions","advisory_edit_drafts","advisory_clip_lineage","transcripts","clip_candidates","caption_revisions","timeline_revisions"):
                self.assertEqual(conn.execute("SELECT COUNT(*) FROM "+table).fetchone()[0],0)
        db=self.data/"cliplard.sqlite3"
        before=db.read_bytes()
        self.assertEqual(report(self.data,self.cid,rid,clock=lambda:12,**options),result)
        self.assertEqual(db.read_bytes(),before)
        from cliplard.__main__ import main
        from contextlib import redirect_stdout,redirect_stderr
        from io import StringIO
        import json
        args=["--data-dir",str(self.data),"long-transcription-caption-compatibility",self.cid,rid,
              "--expected-review-sha256",options["expected_review_sha256"],"--proposal-sha256",options["proposal_sha256"],
              "--expected-lineage-sha256",options["expected_lineage_sha256"],"--trim-start-ms","1000","--trim-end-ms","3000",
              "--mode","emphasis","--min-ms","1000","--target-ms","3000","--max-ms","4000"]
        def fixed_report(*args,**kwargs):
            return report(*args,clock=lambda:12,**kwargs)
        with patch("cliplard.long_caption_compatibility.report",side_effect=fixed_report), \
             patch("cliplard.__main__.database",side_effect=AssertionError("no migration")):
            with redirect_stdout(StringIO()) as out,redirect_stderr(StringIO()):
                self.assertEqual(main(args),0)
            self.assertEqual(json.loads(out.getvalue()),result)
            with redirect_stdout(StringIO()) as out,redirect_stderr(StringIO()):
                self.assertEqual(main(args+["--expected-compatibility-sha256",result["compatibility_sha256"]]),0)
            self.assertEqual(json.loads(out.getvalue()),{**result,"expected_compatibility_matched":True})
            with redirect_stdout(StringIO()),redirect_stderr(StringIO()):
                self.assertNotEqual(main(args+["--expected-compatibility-sha256","0"*64]),0)
        self.assertEqual(db.read_bytes(),before)
        from cliplard.advisory_edit_drafts import (save as save_draft,save_report as save_draft_report,
            history as draft_history,lookup as draft_lookup,replay as draft_replay,
            history_report as draft_history_report,lookup_report as draft_lookup_report,replay_report as draft_replay_report,
            prepare_report as draft_prepare_report)
        from cliplard.long_clip_lineage import save as save_lineage
        draft_options={"expected_draft_sha256":draft_digest,"confirmed":True,"clock":lambda:13}
        with database(self.data) as conn:
            with self.assertRaisesRegex(ValueError,"parent"):
                save_draft(conn,self.cid,recipe,**draft_options)
            for overrides in ({"confirmed":False},{"confirmed":1},{"expected_draft_sha256":"0"*64}):
                with self.assertRaises(ValueError):
                    save_draft(conn,self.cid,recipe,**{**draft_options,**overrides})
            with self.assertRaises(ValueError):
                save_draft(conn,self.other,recipe,**draft_options)
            save_lineage(conn,self.cid,rid,confirmed=True,clock=lambda:12,**settings,
                expected_review_sha256=options["expected_review_sha256"],proposal_sha256=options["proposal_sha256"],
                expected_lineage_sha256=options["expected_lineage_sha256"])
            with self.assertRaises(ValueError):
                save_draft(conn,self.cid,decode(wrong_raw,wrong_digest),**{**draft_options,"expected_draft_sha256":wrong_digest})
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM advisory_edit_drafts").fetchone()[0],0)
            conn.execute("BEGIN")
            with self.assertRaises(ValueError):
                save_draft(conn,self.cid,recipe,**draft_options)
            self.assertTrue(conn.in_transaction)
            conn.rollback()
            with self.assertRaises(ValueError):
                save_draft(conn,self.cid,recipe,**{**draft_options,"clock":lambda:11})
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM advisory_edit_drafts").fetchone()[0],0)
        # Exercise the public preparation route without migration or storage.
        prepare_args=[*args[:2],"long-transcription-draft-prepare",*args[3:],
                      "--expected-compatibility-sha256",result["compatibility_sha256"]]
        def run_cli(argv):
            with redirect_stdout(StringIO()) as out,redirect_stderr(StringIO()):
                code=main(argv)
            return code,json.loads(out.getvalue()) if code==0 else None
        def fixed_prepare(*a,**kw):
            return draft_prepare_report(*a,clock=lambda:13,**kw)
        before=db.read_bytes()
        with patch("cliplard.advisory_edit_drafts.prepare_report",side_effect=fixed_prepare), \
             patch("cliplard.__main__.database",side_effect=AssertionError("no migration")):
            code,prepared=run_cli(prepare_args)
            self.assertEqual(code,0)
            self.assertEqual(prepared["recipe"],recipe)
            self.assertEqual(prepared["draft_sha256"],draft_digest)
            self.assertTrue(prepared["read_only"])
            self.assertNotEqual(run_cli(prepare_args[:-1]+["0"*64])[0],0)
        self.assertEqual(db.read_bytes(),before)
        save_args=["--data-dir",str(self.data),"long-transcription-draft-save",self.cid,
                   "--recipe-json",raw,"--expected-draft-sha256",draft_digest,"--confirm-advisory-draft-save"]
        def fixed_save(*a,**kw):
            return save_draft_report(*a,clock=lambda:13,**kw)
        with patch("cliplard.advisory_edit_drafts.save_report",side_effect=fixed_save), \
             patch("cliplard.__main__.database",side_effect=AssertionError("no migration")):
            with redirect_stdout(StringIO()),redirect_stderr(StringIO()),self.assertRaises(SystemExit):
                main(save_args[:-1])
            self.assertNotEqual(run_cli([*save_args[:5]," "+raw,*save_args[6:]])[0],0)
            code,receipt=run_cli(save_args)
            self.assertEqual(code,0)
            self.assertEqual(run_cli(save_args),(0,{**receipt,"created":False}))
        self.assertTrue(receipt["created"])
        self.assertEqual(receipt["draft_sha256"],draft_digest)
        self.assertEqual(receipt["recorded_at"],13)
        self.assertFalse(receipt["editing_authorized"])
        with database(self.data) as conn:
            self.assertEqual(save_draft(conn,self.cid,recipe,**{**draft_options,"clock":lambda:14}),
                             {**receipt,"created":False})
            self.assertEqual(conn.execute("SELECT recipe_json,draft_sha256 FROM advisory_edit_drafts").fetchall(),[(raw,draft_digest)])
            lineage_digest=recipe["lineage_sha256"]
            history=draft_history(conn,self.cid,lineage_digest,page=3)
            self.assertEqual((history["total"],history["page"],history["page_size"]),(1,0,25))
            item={"draft_sha256":draft_digest,"recorded_at":13,"recipe":recipe}
            self.assertEqual(history["items"],[item])
            self.assertTrue(history["historical_only"])
            self.assertFalse(history["current_permission_verified"])
            self.assertEqual(draft_lookup(conn,self.cid,lineage_digest,draft_digest)["item"],item)
            missing=draft_lookup(conn,self.cid,lineage_digest,"0"*64)
            self.assertFalse(missing["found"])
            self.assertIsNone(missing["item"])
            with self.assertRaises(ValueError):
                draft_replay(conn,self.cid,lineage_digest,"0"*64,clock=lambda:14)
            for page in (-1,4,True,0.5):
                with self.assertRaises(ValueError):
                    draft_history(conn,self.cid,lineage_digest,page=page)
            with self.assertRaises(ValueError):
                draft_lookup(conn,self.other,lineage_digest,draft_digest)
            conn.execute("BEGIN")
            with self.assertRaises(ValueError):
                draft_replay(conn,self.cid,lineage_digest,draft_digest,clock=lambda:14)
            self.assertTrue(conn.in_transaction)
            conn.rollback()
            restored=draft_replay(conn,self.cid,lineage_digest,draft_digest,clock=lambda:14)
            self.assertTrue(restored["exact_replay_matched"])
            self.assertTrue(restored["local_source_eligibility_checked"])
            self.assertFalse(restored["editing_authorized"])
            self.assertEqual(restored["compatibility"],{**result,"expected_compatibility_matched":True})
            self.assertEqual(restored["item"],item)
            from cliplard.advisory_caption_pages import read_page,page_report,correction_report,MAX_INPUT
            text_page=read_page(conn,self.cid,lineage_digest,draft_digest,clock=lambda:14)
            self.assertEqual((text_page["page"],text_page["page_size"],text_page["total"]),(0,8,1))
            self.assertTrue(text_page["current_eligibility_checked"])
            self.assertFalse(text_page["persisted"])
            self.assertEqual(text_page["cues"][0]["text"],"Private second.")
            self.assertEqual((text_page["cues"][0]["start_ms"],text_page["cues"][0]["end_ms"]),(600,1900))
            self.assertEqual((text_page["cues"][0]["source_start_ms"],text_page["cues"][0]["source_end_ms"]),(601600,602900))
            self.assertNotIn("Private first.",json.dumps(text_page))
            self.assertNotIn("Private",json.dumps(restored))
            self.assertNotIn("Private",json.dumps(history))
            for overrides in ({"page":1},{"page":250},{"page":True},{"expected_base_sha256":"0"*64}):
                with self.assertRaises(ValueError):
                    read_page(conn,self.cid,lineage_digest,draft_digest,clock=lambda:14,**overrides)
            self.assertEqual(read_page(conn,self.cid,lineage_digest,draft_digest,page=249,
                expected_base_sha256=text_page["base_sha256"],clock=lambda:14),text_page)
            with self.assertRaises(ValueError):
                read_page(conn,self.other,lineage_digest,draft_digest,clock=lambda:14)
            before=db.read_bytes()
            self.assertEqual(page_report(self.data,self.cid,lineage_digest,draft_digest,clock=lambda:14),text_page)
            correction={"page":0,"expected_base_sha256":text_page["base_sha256"],
                "replacements":[{"index":0,"expected_cue_sha256":text_page["cues"][0]["original_cue_sha256"],
                    "text":"Corrected café."}]}
            correction_raw=json.dumps(correction,ensure_ascii=False)
            corrected=correction_report(self.data,self.cid,lineage_digest,draft_digest,correction_raw,clock=lambda:14)
            self.assertEqual(corrected["changed_count"],1)
            self.assertEqual(corrected["base_sha256"],text_page["base_sha256"])
            self.assertNotEqual(corrected["revision_sha256"],text_page["revision_sha256"])
            self.assertEqual(corrected["cues"][0],{**text_page["cues"][0],"text":"Corrected café.","manually_changed":True})
            self.assertEqual(page_report(self.data,self.cid,lineage_digest,draft_digest,clock=lambda:14),text_page)
            self.assertEqual(correction_report(self.data,self.cid,lineage_digest,draft_digest,
                json.dumps({**correction,"page":249}),clock=lambda:14),corrected)
            from io import BytesIO
            from types import SimpleNamespace
            def fixed_page(*a,**kw):
                return page_report(*a,clock=lambda:14,**kw)
            def fixed_correction(*a,**kw):
                return correction_report(*a,clock=lambda:14,**kw)
            page_args=["--data-dir",str(self.data),"long-transcription-caption-page",self.cid,lineage_digest,draft_digest]
            correction_args=["--data-dir",str(self.data),"long-transcription-caption-correction-preview",
                self.cid,lineage_digest,draft_digest]
            with patch("cliplard.advisory_caption_pages.page_report",side_effect=fixed_page), \
                 patch("cliplard.advisory_caption_pages.correction_report",side_effect=fixed_correction), \
                 patch("cliplard.__main__.database",side_effect=AssertionError("no migration")):
                self.assertEqual(run_cli(page_args),(0,text_page))
                self.assertNotEqual(run_cli(page_args+["--page","1"])[0],0)
                with patch("cliplard.__main__.sys.stdin",SimpleNamespace(buffer=BytesIO(correction_raw.encode("utf-8")))):
                    self.assertEqual(run_cli(correction_args),(0,corrected))
                for invalid in (b"{}",b" "* (MAX_INPUT+1),bytes([255]),
                    json.dumps({**correction,"expected_base_sha256":"0"*64}).encode(),
                    json.dumps({**correction,"replacements":[{**correction["replacements"][0],"text":"Private rejected <tag>"}]}).encode()):
                    with patch("cliplard.__main__.sys.stdin",SimpleNamespace(buffer=BytesIO(invalid))), \
                         redirect_stdout(StringIO()) as out,redirect_stderr(StringIO()) as err:
                        self.assertNotEqual(main(correction_args),0)
                        self.assertNotIn("Private rejected",out.getvalue()+err.getvalue())
                        self.assertNotIn("Corrected",out.getvalue()+err.getvalue())
            self.assertEqual(db.read_bytes(),before)
            self.assertEqual(draft_history_report(self.data,self.cid,lineage_digest,page=3),history)
            self.assertEqual(draft_lookup_report(self.data,self.cid,lineage_digest,draft_digest)["item"],item)
            self.assertEqual(draft_replay_report(self.data,self.cid,lineage_digest,draft_digest,clock=lambda:14),restored)
            self.assertEqual(db.read_bytes(),before)
            def fixed_replay(*a,**kw):
                return draft_replay_report(*a,clock=lambda:14,**kw)
            prefix=["--data-dir",str(self.data)]
            with patch("cliplard.advisory_edit_drafts.replay_report",side_effect=fixed_replay), \
                 patch("cliplard.__main__.database",side_effect=AssertionError("no migration")):
                self.assertEqual(run_cli(prefix+["long-transcription-draft-history",self.cid,lineage_digest,"--page","3"]),(0,history))
                self.assertEqual(run_cli(prefix+["long-transcription-draft-lookup",self.cid,lineage_digest,draft_digest])[1]["item"],item)
                self.assertEqual(run_cli(prefix+["long-transcription-draft-replay",self.cid,lineage_digest,draft_digest]),(0,restored))
                self.assertNotEqual(run_cli(prefix+["long-transcription-draft-history",self.cid,lineage_digest,"--page","4"])[0],0)
            self.assertEqual(db.read_bytes(),before)
            conn.execute("UPDATE advisory_edit_drafts SET recipe_json=?",("{}",))
            conn.commit()
            for read in (lambda:draft_history(conn,self.cid,lineage_digest),
                         lambda:draft_lookup(conn,self.cid,lineage_digest,draft_digest),
                         lambda:draft_replay(conn,self.cid,lineage_digest,draft_digest,clock=lambda:14),
                         lambda:read_page(conn,self.cid,lineage_digest,draft_digest,clock=lambda:14)):
                with self.assertRaises(ValueError):
                    read()
            conn.execute("UPDATE advisory_edit_drafts SET recipe_json=?",(raw,))
            conn.commit()
            empty_raw,empty_digest=build(empty,**settings,limit=5)
            empty_recipe=decode(empty_raw,empty_digest)
            # Exercise quota rejection at a lowered test limit, with a distinct valid recipe.
            with patch("cliplard.advisory_edit_drafts.MAX_DRAFTS_PER_LINEAGE",1):
                with self.assertRaisesRegex(ValueError,"limit reached"):
                    save_draft(conn,self.cid,empty_recipe,**{**draft_options,"expected_draft_sha256":empty_digest})
                self.assertFalse(save_draft(conn,self.cid,recipe,**draft_options)["created"])
            conn.execute("UPDATE advisory_clip_lineage SET clip_transcript_sha256=?",("0"*64,))
            conn.commit()
            with self.assertRaisesRegex(ValueError,"digest mismatch"):
                save_draft(conn,self.cid,recipe,**draft_options)
            with self.assertRaisesRegex(ValueError,"digest mismatch"):
                draft_history(conn,self.cid,lineage_digest)
            conn.execute("UPDATE advisory_clip_lineage SET clip_transcript_sha256=?",(projection["clip_transcript_sha256"],))
            conn.commit()
            for table in ("transcripts","clip_candidates","caption_revisions","timeline_revisions"):
                self.assertEqual(conn.execute("SELECT COUNT(*) FROM "+table).fetchone()[0],0)
            from cliplard import advisory_caption_storage as revision_storage
            from cliplard.advisory_caption_revision import decode as decode_revision
            scope=(self.cid,lineage_digest,draft_digest)
            revision_options={"expected_base_sha256":text_page["base_sha256"],
                "expected_revision_sha256":corrected["revision_sha256"],"replacements":correction["replacements"]}
            before=db.read_bytes()
            prepared_revision=revision_storage.prepare_report(self.data,*scope,**revision_options,clock=lambda:14)
            self.assertEqual(revision_storage.prepare(conn,*scope,**revision_options,clock=lambda:14),prepared_revision)
            self.assertEqual(db.read_bytes(),before)
            self.assertFalse(prepared_revision["persisted"])
            self.assertNotIn("Corrected",json.dumps(prepared_revision))
            self.assertNotIn("replacements",prepared_revision)
            from cliplard import advisory_caption_generation as generation_fence
            self.assertEqual(prepared_revision["generation"],generation_fence.read_state(conn)[0])
            save_options={**revision_options,"expected_record_sha256":prepared_revision["record_sha256"],
                          "expected_generation":prepared_revision["generation"],"confirmed":True}
            with self.assertRaises(ValueError):
                revision_storage.save(conn,*scope,**{k:v for k,v in save_options.items() if k!="expected_generation"},clock=lambda:14)
            conn.execute("BEGIN IMMEDIATE")
            rotated=generation_fence.advance_locked(conn,prepared_revision["generation"])
            conn.commit()
            with self.assertRaisesRegex(ValueError,"generation changed"):
                revision_storage.save(conn,*scope,**save_options,clock=lambda:14)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM advisory_caption_revisions").fetchone()[0],0)
            fresh=revision_storage.prepare(conn,*scope,**revision_options,clock=lambda:14)
            self.assertEqual(fresh,{**prepared_revision,"generation":rotated})
            prepared_revision=fresh
            save_options={**save_options,"expected_generation":rotated}
            for change in ({"confirmed":False},{"confirmed":1},{"expected_record_sha256":"0"*64},{"expected_generation":"0"*64},{"expected_generation":None},
                           {"expected_revision_sha256":"0"*64},{"expected_base_sha256":"0"*64}):
                with self.subTest(change=change),self.assertRaises(ValueError):
                    revision_storage.save(conn,*scope,**{**save_options,**change},clock=lambda:14)
            with self.assertRaises(ValueError):
                revision_storage.save(conn,self.other,*scope[1:],**save_options,clock=lambda:14)
            with self.assertRaises(ValueError):
                revision_storage.save(conn,*scope,**save_options,clock=lambda:11)
            conn.execute("BEGIN")
            with self.assertRaises(ValueError):
                revision_storage.save(conn,*scope,**save_options,clock=lambda:14)
            self.assertTrue(conn.in_transaction)
            conn.rollback()
            with patch.object(revision_storage,"_eligible",side_effect=[None,ValueError("source changed")]):
                with self.assertRaises(ValueError):
                    revision_storage.save(conn,*scope,**save_options,clock=lambda:14)
            self.assertFalse(conn.in_transaction)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM advisory_caption_revisions").fetchone()[0],0)
            from cliplard import advisory_caption_history as revision_history
            empty_history=revision_history.history(conn,*scope,page=2)
            self.assertEqual((empty_history["total"],empty_history["page"],empty_history["items"]),(0,0,[]))
            missing_record=revision_history.lookup(conn,*scope,prepared_revision["record_sha256"])
            self.assertFalse(missing_record["found"])
            self.assertIsNone(missing_record["item"])
            saved_revision=revision_storage.save_report(self.data,*scope,**save_options,clock=lambda:14)
            self.assertTrue(saved_revision["created"])
            self.assertTrue(saved_revision["persisted"])
            self.assertFalse(saved_revision["caption_export_authorized"])
            self.assertNotIn("Corrected",json.dumps(saved_revision))
            self.assertEqual(revision_storage.save(conn,*scope,**save_options,clock=lambda:15),
                             {**saved_revision,"created":False})
            row=conn.execute("SELECT record_json,record_sha256,recorded_at FROM advisory_caption_revisions").fetchone()
            self.assertEqual(decode_revision(*row[:2])["replacements"],correction["replacements"])
            self.assertEqual(row[2],14)
            from cliplard import advisory_conversion_review as conversion
            original_options={"record_sha256":None,"expected_base_sha256":text_page["base_sha256"],
                "expected_revision_sha256":text_page["revision_sha256"]}
            conversion_options={"record_sha256":row[1],"expected_base_sha256":text_page["base_sha256"],
                "expected_revision_sha256":corrected["revision_sha256"]}
            before_conversion=db.read_bytes()
            original_review=conversion.review(conn,*scope,**original_options,clock=lambda:14)
            conversion_review=conversion.report(self.data,*scope,**conversion_options,clock=lambda:14)
            self.assertEqual(conversion.review(conn,*scope,**conversion_options,clock=lambda:14),conversion_review)
            self.assertEqual(db.read_bytes(),before_conversion)
            from cliplard import advisory_conversion_prerequisites as prerequisites
            from cliplard.long_provenance_review import preview as provenance_preview
            provenance=provenance_preview(conn,self.cid,rid,
                expected_journal_sha256=conversion_review["journal_sha256"],
                expected_attempt_evidence_sha256=conversion_review["attempt_evidence_sha256"],clock=lambda:14)
            combined_options={**conversion_options,"expected_review_sha256":conversion_review["review_sha256"]}
            combined=prerequisites.preview(conn,*scope,**combined_options,clock=lambda:14)
            self.assertEqual(combined,prerequisites.report(self.data,*scope,**combined_options,clock=lambda:14))
            self.assertEqual(combined["recorded_provenance"],provenance)
            self.assertEqual(combined["conversion_review"],{**conversion_review,"expected_review_matched":True})
            self.assertEqual(combined["generation"],conversion_review["generation"])
            self.assertTrue(combined["same_snapshot_checked"])
            self.assertIn("trusted_execution_receipts_missing",combined["recorded_provenance"]["blockers"])
            combined_identity={k:combined[k] for k in ("schema_version","kind","campaign_id","lineage_sha256",
                "draft_sha256","generation","review_sha256","inventory_sha256")}
            self.assertEqual(combined["prerequisites_sha256"],_hash(_encode(combined_identity)))
            for flag in ("trusted_runtime_verified","native_seek_verified","admission_allowed",
                         "rendering_enabled","publishing_enabled"):
                self.assertIs(combined[flag],False)
            self.assertNotIn("Corrected",json.dumps(combined))
            self.assertNotIn(str(self.path),json.dumps(combined))
            self.assertEqual(prerequisites.preview(conn,*scope,**combined_options,
                expected_prerequisites_sha256=combined["prerequisites_sha256"],clock=lambda:14),
                {**combined,"expected_prerequisites_matched":True})
            original_combined=prerequisites.preview(conn,*scope,**original_options,
                expected_review_sha256=original_review["review_sha256"],clock=lambda:14)
            self.assertEqual(original_combined["inventory_sha256"],combined["inventory_sha256"])
            self.assertNotEqual(original_combined["prerequisites_sha256"],combined["prerequisites_sha256"])
            for change in ({"expected_review_sha256":"0"*64},{"expected_review_sha256":None},
                           {"expected_prerequisites_sha256":"0"*64},{"record_sha256":None}):
                with self.subTest(change=change),self.assertRaises(ValueError):
                    prerequisites.preview(conn,*scope,**{**combined_options,**change},clock=lambda:14)
            conn.execute("BEGIN")
            with self.assertRaises(ValueError):
                prerequisites.preview(conn,*scope,**combined_options,clock=lambda:14)
            self.assertTrue(conn.in_transaction)
            conn.rollback()
            self.assertEqual(db.read_bytes(),before_conversion)
            self.assertEqual(original_review["caption_selection"],"original")
            self.assertEqual(original_review["changed_count"],0)
            self.assertIsNone(original_review["record_sha256"])
            self.assertEqual(conversion_review["caption_selection"],"saved_revision")
            self.assertEqual(conversion_review["record_sha256"],row[1])
            self.assertEqual(conversion_review["generation"],saved_revision["generation"])
            self.assertEqual((conversion_review["source_start_ms"],conversion_review["source_end_ms"],
                              conversion_review["duration_ms"]),(601000,603000,2000))
            self.assertEqual(conversion_review["srt_sha256"],corrected["srt_sha256"])
            self.assertNotEqual(original_review["review_sha256"],conversion_review["review_sha256"])
            self.assertEqual(conversion_review["schema_version"],2)
            self.assertEqual(conversion_review["kind"],"advisory-conversion-review-v2")
            self.assertNotEqual(original_review["coordinate_manifest_sha256"],conversion_review["coordinate_manifest_sha256"])
            for reviewed in (original_review,conversion_review):
                self.assertIs(reviewed["coordinate_arithmetic_checked"],True)
                self.assertEqual(reviewed["caption_time_basis"],"trim_relative_ms")
                coordinate={"schema_version":1,"kind":"advisory-coordinate-projection-v1",
                    **{k:reviewed[k] for k in ("campaign_id","run_id","lineage_sha256","draft_sha256","compatibility_sha256",
                        "caption_selection","record_sha256","base_sha256","revision_sha256","cue_count","changed_count",
                        "srt_sha256","srt_bytes","simulated","all_completed_windows_have_evidence")},
                    "recorded_source_coverage_ms":reviewed["source_audio_ms"],
                    "source_seek_ms":reviewed["source_start_ms"],"source_end_ms":reviewed["source_end_ms"],
                    "output_duration_ms":reviewed["duration_ms"],"caption_time_basis":"trim_relative_ms",
                    "source_intervals_sha256":restored["compatibility"]["cue_intervals_sha256"],
                    "advisory_only":True,"coordinate_arithmetic_checked":True,"current_eligibility_checked":False,
                    **{k:False for k in ("runtime_verified","media_duration_verified","production_lineage_verified",
                        "legacy_insert_authorized","candidate_creation_authorized","caption_export_authorized",
                        "rendering_enabled","publishing_enabled")}}
                self.assertEqual(reviewed["coordinate_manifest_sha256"],_hash(_encode(coordinate)))
                old_identity={k:v for k,v in reviewed.items() if k not in (
                    "review_sha256","expected_review_matched","blockers","read_only","advisory_only","exact_replay_matched",
                    "current_eligibility_checked","runtime_verified","media_duration_verified","production_lineage_verified",
                    "legacy_insert_authorized","candidate_creation_authorized","caption_export_authorized",
                    "rendering_enabled","publishing_enabled","conversion_ready","coordinate_manifest_sha256",
                    "caption_time_basis","coordinate_arithmetic_checked")}
                old_digest=_hash(_encode({**old_identity,"schema_version":1,"kind":"advisory-conversion-review-v1"}))
                self.assertNotEqual(reviewed["review_sha256"],old_digest)
            with self.assertRaises(ValueError):
                conversion.review(conn,*scope,**conversion_options,expected_review_sha256=old_digest,clock=lambda:14)
            from cliplard import production_admission as admission
            from cliplard.render_profiles import VERTICAL_CROP_CAPTIONS,VERTICAL_PAD_CAPTIONS
            for reviewed in (original_review,conversion_review):
                intent=admission.prepare(reviewed,expected_review_sha256=reviewed["review_sha256"],
                                         profile=VERTICAL_CROP_CAPTIONS)
                self.assertTrue(intent["review_digest_matched"])
                self.assertEqual(intent["coordinate_manifest_sha256"],reviewed["coordinate_manifest_sha256"])
                self.assertEqual(intent["review_sha256"],reviewed["review_sha256"])
                self.assertEqual(intent["record_sha256"],reviewed["record_sha256"])
                self.assertEqual(intent["generation"],reviewed["generation"])
                self.assertIn("simulated_run",intent["blockers"])
                self.assertIn("trusted_native_inference_provenance_bound_to_run_and_source",intent["requirements"])
                for flag in ("admission_allowed","fresh_eligibility_verified","trusted_runtime_verified",
                             "native_seek_verified","explicit_authorization_verified","worker_started",
                             "rendering_enabled","publishing_enabled","allow_cpu_fallback"):
                    self.assertIs(intent[flag],False)
                self.assertNotIn("Corrected",json.dumps(intent))
                self.assertEqual(intent,admission.prepare(reviewed,expected_review_sha256=reviewed["review_sha256"],
                                                          profile=VERTICAL_CROP_CAPTIONS))
                alternate=admission.prepare(reviewed,expected_review_sha256=reviewed["review_sha256"],
                                            profile=VERTICAL_PAD_CAPTIONS)
                self.assertNotEqual(alternate["intent_sha256"],intent["intent_sha256"])
                for change in ({"conversion_ready":True},{"runtime_verified":True},{"rendering_enabled":True},
                               {"blockers":[]},{"generation":"0"*64},{"caption_time_basis":"absolute_ms"},
                               {"source_start_ms":0},{"cue_count":True},{"record_sha256":"bad"},
                               {"explicit_authorization_verified":True}):
                    with self.subTest(change=change),self.assertRaises(ValueError):
                        admission.prepare({**reviewed,**change},expected_review_sha256=reviewed["review_sha256"],
                                          profile=VERTICAL_CROP_CAPTIONS)
                for profile in ("source-h264-aac-v1","arbitrary-filter","vertical-crop-outline-nvenc-aac-v1",None):
                    with self.assertRaises(ValueError):
                        admission.prepare(reviewed,expected_review_sha256=reviewed["review_sha256"],profile=profile)
                with self.assertRaises(ValueError):
                    admission.prepare(reviewed,expected_review_sha256="0"*64,profile=VERTICAL_CROP_CAPTIONS)
                # A correctly rehashed metadata report still cannot attest inference.
                fabricated={**reviewed,"simulated":False,"all_completed_windows_have_evidence":True,
                    "blockers":list(admission._BASE_BLOCKERS)}
                fabricated["review_sha256"]=_hash(_encode({k:fabricated[k] for k in admission._IDENTITY}))
                denied=admission.prepare(fabricated,expected_review_sha256=fabricated["review_sha256"],
                                         profile=VERTICAL_CROP_CAPTIONS)
                self.assertFalse(denied["admission_allowed"])
                self.assertFalse(denied["trusted_runtime_verified"])
            self.assertEqual(db.read_bytes(),before_conversion)
            self.assertIn("simulated_run",conversion_review["blockers"])
            self.assertIn("incomplete_recorded_attempt_evidence",conversion_review["blockers"])
            self.assertIn("native_runtime_provenance_unverified",conversion_review["blockers"])
            for flag in ("conversion_ready","runtime_verified","media_duration_verified",
                         "production_lineage_verified","legacy_insert_authorized","candidate_creation_authorized",
                         "caption_export_authorized","rendering_enabled","publishing_enabled"):
                self.assertFalse(conversion_review[flag])
            for private in ("Corrected","Private second","record_json","replacements"):
                self.assertNotIn(private,json.dumps(conversion_review))
            exact_conversion={**conversion_options,"expected_review_sha256":conversion_review["review_sha256"]}
            self.assertEqual(conversion.review(conn,*scope,**exact_conversion,clock=lambda:14),
                             {**conversion_review,"expected_review_matched":True})
            for change in ({"record_sha256":None},{"record_sha256":"0"*64},{"expected_base_sha256":"0"*64},
                           {"expected_revision_sha256":"0"*64},{"expected_review_sha256":"0"*64}):
                with self.subTest(change=change),self.assertRaises(ValueError):
                    conversion.review(conn,*scope,**{**conversion_options,**change},clock=lambda:14)
            with self.assertRaises(ValueError):
                conversion.review(conn,self.other,*scope[1:],**conversion_options,clock=lambda:14)
            conn.execute("BEGIN")
            with self.assertRaises(ValueError):
                conversion.review(conn,*scope,**conversion_options,clock=lambda:14)
            self.assertTrue(conn.in_transaction)
            conn.rollback()
            self.assertEqual(db.read_bytes(),before_conversion)
            from cliplard.__main__ import main as conversion_main
            from contextlib import redirect_stdout,redirect_stderr
            from io import StringIO
            real_report=conversion.report
            def fixed_conversion(*args,**kwargs):
                return real_report(*args,**kwargs,clock=lambda:14)
            def conversion_cli(args):
                with redirect_stdout(StringIO()) as out,redirect_stderr(StringIO()) as err,patch(
                        "cliplard.advisory_conversion_review.report",side_effect=fixed_conversion),patch(
                        "cliplard.__main__.database",side_effect=AssertionError("no implicit migration")):
                    code=conversion_main(["--data-dir",str(self.data),"long-transcription-conversion-review",*scope,*args])
                for private in ("Corrected","Private second","record_json","replacements"):
                    self.assertNotIn(private,out.getvalue()+err.getvalue())
                return code,json.loads(out.getvalue()) if code==0 else None
            orig_args=["--original-captions","--expected-base-sha256",original_options["expected_base_sha256"],
                       "--expected-revision-sha256",original_options["expected_revision_sha256"]]
            corrected_args=["--record-sha256",row[1],"--expected-base-sha256",conversion_options["expected_base_sha256"],
                            "--expected-revision-sha256",conversion_options["expected_revision_sha256"]]
            self.assertEqual(conversion_cli(orig_args),(0,original_review))
            self.assertEqual(conversion_cli(corrected_args),(0,conversion_review))
            self.assertEqual(conversion_cli(corrected_args+["--expected-review-sha256",conversion_review["review_sha256"]]),
                             (0,{**conversion_review,"expected_review_matched":True}))
            self.assertNotEqual(conversion_cli(corrected_args+["--expected-review-sha256","0"*64])[0],0)
            bad=corrected_args.copy()
            bad[1]="0"*64
            self.assertNotEqual(conversion_cli(bad)[0],0)
            for invalid in (orig_args[1:],corrected_args+["--original-captions"],corrected_args[:-2],
                            corrected_args+["--confirm-conversion"]):
                with self.assertRaises(SystemExit):
                    conversion_cli(invalid)
            self.assertEqual(db.read_bytes(),before_conversion)
            history_result=revision_history.history(conn,*scope,page=2)
            self.assertEqual((history_result["total"],history_result["page"],history_result["page_size"]),(1,0,10))
            expected_item={k:v for k,v in saved_revision.items() if k not in ("created","current_eligibility_checked","generation")}
            self.assertEqual(history_result["items"],[expected_item])
            self.assertTrue(history_result["historical_only"])
            self.assertFalse(history_result["current_eligibility_checked"])
            self.assertFalse(history_result["exact_replay_matched"])
            self.assertNotIn("Corrected",json.dumps(history_result))
            self.assertNotIn("replacements",json.dumps(history_result))
            self.assertNotIn("record_json",json.dumps(history_result))
            before_history=db.read_bytes()
            self.assertEqual(revision_history.history_report(self.data,*scope,page=2),history_result)
            looked=revision_history.lookup_report(self.data,*scope,row[1])
            self.assertTrue(looked["found"])
            self.assertEqual(looked["item"],expected_item)
            from cliplard import advisory_caption_retention as retention
            from cliplard.long_transcription import _encode,_hash
            disposal=retention.preview_report(self.data,*scope,row[1])
            self.assertEqual(retention.preview(conn,*scope,row[1]),disposal)
            self.assertTrue(disposal["found"])
            self.assertEqual(disposal["selected_row_count"],1)
            self.assertEqual(disposal["item"],expected_item)
            selection={k:disposal[k] for k in ("schema_version","kind","database_schema","campaign_id",
                "lineage_sha256","draft_sha256","record_sha256","parent_recorded_at","draft_recorded_at","item","generation")}
            self.assertEqual(disposal["generation"],prepared_revision["generation"])
            self.assertEqual(disposal["selection_sha256"],_hash(_encode(selection)))
            unknown_receipt=retention.receipt_report(self.data,disposal["generation"],disposal["selection_sha256"])
            self.assertEqual(unknown_receipt["status"],"unknown")
            self.assertFalse(unknown_receipt["latest_marker_matches"])
            self.assertFalse(unknown_receipt["generation_changed"])
            self.assertEqual(retention.receipt(conn,disposal["generation"],disposal["selection_sha256"]),unknown_receipt)
            for flag in ("deletion_performed","current_absence_verified","secure_erasure_verified","backup_contents_checked"):
                self.assertFalse(unknown_receipt[flag])
            self.assertNotIn("Corrected",json.dumps(unknown_receipt))
            for invalid in ((None,disposal["selection_sha256"]),(disposal["generation"],"bad")):
                with self.assertRaises(ValueError):
                    retention.receipt(conn,*invalid)
            for flag in ("deletion_performed","deletion_authorized","secure_erasure_verified",
                         "backup_contents_checked","current_permission_verified","automatic_eviction_enabled"):
                self.assertFalse(disposal[flag])
            self.assertNotIn("Corrected",json.dumps(disposal))
            self.assertNotIn("record_json",json.dumps(disposal))
            self.assertNotIn("replacements",json.dumps(disposal))
            absent=retention.preview(conn,*scope,"0"*64)
            self.assertFalse(absent["found"])
            self.assertEqual(absent["selected_row_count"],0)
            self.assertIsNone(absent["item"])
            self.assertIsNone(absent["selection_sha256"])
            with self.assertRaises(ValueError):
                retention.preview(conn,self.other,*scope[1:],row[1])
            with self.assertRaises(ValueError):
                retention.preview(conn,*scope,"bad")
            conn.execute("BEGIN")
            with self.assertRaises(ValueError):
                retention.preview(conn,*scope,row[1])
            self.assertTrue(conn.in_transaction)
            conn.rollback()
            self.assertEqual(db.read_bytes(),before_history)
            from cliplard import advisory_caption_recovery as recovery
            recovery_options={"expected_base_sha256":corrected["base_sha256"],
                              "expected_revision_sha256":corrected["revision_sha256"],"clock":lambda:15}
            recovered=recovery.replay_report(self.data,*scope,row[1],**recovery_options)
            self.assertEqual(recovered["record"],expected_item)
            self.assertEqual(recovered["caption_page"],corrected)
            self.assertTrue(recovered["exact_replay_matched"])
            self.assertFalse(recovered["caption_export_authorized"])
            self.assertNotIn("replacements",json.dumps(recovered))
            self.assertNotIn("record_json",json.dumps(recovered))
            self.assertEqual(recovery.replay_page(conn,*scope,row[1],page=249,**recovery_options),recovered)
            self.assertEqual(db.read_bytes(),before_history)
            revision_prefix=["--data-dir",str(self.data)]
            revision_command="long-transcription-caption-revision-"
            prepare_argv=revision_prefix+[revision_command+"prepare",*scope,
                "--expected-revision-sha256",corrected["revision_sha256"]]
            save_argv=revision_prefix+[revision_command+"save",*scope,
                "--expected-revision-sha256",corrected["revision_sha256"],
                "--expected-record-sha256",row[1],"--expected-generation",prepared_revision["generation"],"--confirm-private-caption-storage"]
            history_argv=revision_prefix+[revision_command+"history",*scope,"--page","2"]
            lookup_argv=revision_prefix+[revision_command+"lookup",*scope,row[1]]
            replay_argv=revision_prefix+[revision_command+"replay",*scope,row[1],
                "--expected-base-sha256",corrected["base_sha256"],
                "--expected-revision-sha256",corrected["revision_sha256"],"--page","249"]
            real_prepare=revision_storage.prepare_report
            real_save=revision_storage.save_report
            real_replay=recovery.replay_report
            def revision_cli(argv,body=None):
                stream=SimpleNamespace(buffer=BytesIO(body if body is not None else b""))
                with patch("cliplard.__main__.sys.stdin",stream),redirect_stdout(StringIO()) as out,redirect_stderr(StringIO()) as err:
                    code=main(argv)
                if code!=0:
                    self.assertNotIn("Corrected",out.getvalue()+err.getvalue())
                    self.assertNotIn("PRIVATE_REJECTED",out.getvalue()+err.getvalue())
                    return code,None
                return code,json.loads(out.getvalue())
            with patch.object(revision_storage,"prepare_report",side_effect=lambda *a,**kw:real_prepare(*a,clock=lambda:15,**kw)), \
                 patch.object(revision_storage,"save_report",side_effect=lambda *a,**kw:real_save(*a,clock=lambda:15,**kw)), \
                 patch.object(recovery,"replay_report",side_effect=lambda *a,**kw:real_replay(*a,clock=lambda:15,**kw)), \
                 patch("cliplard.__main__.database",side_effect=AssertionError("no implicit migration")):
                body=correction_raw.encode("utf-8")
                self.assertEqual(revision_cli(prepare_argv,body),(0,prepared_revision))
                self.assertEqual(revision_cli(save_argv,body),(0,{**saved_revision,"created":False}))
                self.assertEqual(revision_cli(history_argv),(0,history_result))
                self.assertEqual(revision_cli(lookup_argv),(0,looked))
                self.assertEqual(revision_cli(replay_argv),(0,recovered))
                with self.assertRaises(SystemExit):
                    revision_cli(save_argv[:-1],body)
                for invalid_body in (b"{}",b" "*(MAX_INPUT+1),bytes([255]),
                    json.dumps({**correction,"page":1}).encode(),
                    json.dumps({**correction,"replacements":[{**correction["replacements"][0],"text":"PRIVATE_REJECTED <tag>"}]}).encode()):
                    self.assertNotEqual(revision_cli(prepare_argv,invalid_body)[0],0)
                    self.assertNotEqual(revision_cli(save_argv,invalid_body)[0],0)
                wrong_record=save_argv.copy()
                wrong_record[wrong_record.index("--expected-record-sha256")+1]="0"*64
                self.assertNotEqual(revision_cli(wrong_record,body)[0],0)
                stale=save_argv.copy()
                stale[stale.index("--expected-generation")+1]="0"*64
                self.assertNotEqual(revision_cli(stale,body)[0],0)
                i=save_argv.index("--expected-generation")
                with self.assertRaises(SystemExit):
                    revision_cli(save_argv[:i]+save_argv[i+2:],body)
                self.assertNotEqual(revision_cli(replay_argv[:-1]+["250"])[0],0)
            self.assertEqual(db.read_bytes(),before_history)

            for invalid in ({"page":True},{"page":250},{"expected_base_sha256":"0"*64},
                            {"expected_revision_sha256":"0"*64}):
                with self.subTest(invalid=invalid),self.assertRaises(ValueError):
                    recovery.replay_page(conn,*scope,row[1],**{**recovery_options,**invalid})
            with self.assertRaises(ValueError):
                recovery.replay_page(conn,*scope,"0"*64,**recovery_options)
            with self.assertRaises(ValueError):
                recovery.replay_page(conn,self.other,*scope[1:],row[1],**recovery_options)
            with patch.object(recovery,"_eligible",side_effect=[None,ValueError("source changed")]):
                with self.assertRaises(ValueError):
                    recovery.replay_page(conn,*scope,row[1],**recovery_options)
            self.assertFalse(conn.in_transaction)
            self.assertEqual(db.read_bytes(),before_history)
            for invalid in (-1,3,True,0.5):
                with self.assertRaises(ValueError):
                    revision_history.history(conn,*scope,page=invalid)
            with self.assertRaises(ValueError):
                revision_history.history(conn,self.other,*scope[1:])
            with self.assertRaises(ValueError):
                revision_history.history(conn,*scope[:2],"0"*64)
            with self.assertRaises(ValueError):
                revision_history.lookup(conn,*scope,"invalid")
            conn.execute("BEGIN")
            with self.assertRaises(ValueError):
                revision_history.history(conn,*scope)
            self.assertTrue(conn.in_transaction)
            conn.rollback()
            another={**correction,"replacements":[{**correction["replacements"][0],"text":"Another correction."}]}
            other_preview=correction_report(self.data,*scope,json.dumps(another),clock=lambda:15)
            other_options={**revision_options,"replacements":another["replacements"],
                           "expected_revision_sha256":other_preview["revision_sha256"]}
            other_record=revision_storage.prepare(conn,*scope,**other_options,clock=lambda:15)
            for quota in ("MAX_REVISIONS_PER_DRAFT","MAX_REVISIONS_PER_LINEAGE"):
                with patch.object(revision_storage,quota,1):
                    with self.assertRaisesRegex(ValueError,"limit reached"):
                        revision_storage.save(conn,*scope,**other_options,expected_record_sha256=other_record["record_sha256"],
                                              expected_generation=other_record["generation"],confirmed=True,clock=lambda:15)
                    self.assertFalse(revision_storage.save(conn,*scope,**save_options,clock=lambda:15)["created"])
            conn.execute("UPDATE advisory_caption_revisions SET record_json='{}'")
            conn.commit()
            for read in (lambda:revision_history.history(conn,*scope),
                         lambda:revision_history.lookup(conn,*scope,row[1]),
                         lambda:retention.preview(conn,*scope,row[1]),
                         lambda:recovery.replay_page(conn,*scope,row[1],**recovery_options)):
                with self.assertRaises(ValueError):
                    read()
            with self.assertRaisesRegex(ValueError,"Conflicting"):
                revision_storage.save(conn,*scope,**save_options,clock=lambda:15)
            conn.execute("UPDATE advisory_caption_revisions SET record_json=?",(row[0],))
            conn.commit()
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM advisory_caption_revisions").fetchone()[0],1)
            with patch.object(revision_history,"MAX_REVISIONS_PER_DRAFT",0):
                with self.assertRaisesRegex(ValueError,"quota"):
                    revision_history.history(conn,*scope)
            # Populate two pages with genuine independently reviewed revisions.
            for i in range(10):
                request={**correction,"replacements":[{**correction["replacements"][0],"text":f"Fixture correction {i}."}]}
                previewed=correction_report(self.data,*scope,json.dumps(request),clock=lambda:15)
                opts={**revision_options,"replacements":request["replacements"],
                      "expected_revision_sha256":previewed["revision_sha256"]}
                prepared=revision_storage.prepare(conn,*scope,**opts,clock=lambda:15)
                revision_storage.save(conn,*scope,**opts,expected_record_sha256=prepared["record_sha256"],
                                      expected_generation=prepared["generation"],confirmed=True,clock=lambda:15)
            first_page=revision_history.history(conn,*scope)
            last_page=revision_history.history(conn,*scope,page=2)
            self.assertEqual((first_page["total"],len(first_page["items"]),last_page["page"],len(last_page["items"])),(11,10,1,1))
            self.assertEqual(last_page["items"],[expected_item])
            keys=[(v["recorded_at"],v["record_sha256"]) for v in first_page["items"]]
            self.assertEqual(keys,sorted(keys,reverse=True))
            self.assertNotIn("Fixture correction",json.dumps(first_page))
            conn.execute("BEGIN IMMEDIATE")
            # Synthetic marker only: deliberately leave the selected row intact
            # to demonstrate that receipt lookup is not an absence assertion.
            fresh_generation=generation_fence.advance_locked(conn,save_options["expected_generation"],
                removed_selection_sha256=disposal["selection_sha256"])
            conn.commit()
            latest=retention.receipt_report(self.data,disposal["generation"],disposal["selection_sha256"])
            self.assertEqual(latest["status"],"latest_marker_matched")
            self.assertTrue(latest["latest_marker_matches"])
            self.assertTrue(latest["generation_changed"])
            self.assertFalse(latest["current_absence_verified"])
            self.assertFalse(latest["deletion_performed"])
            self.assertTrue(revision_history.lookup(conn,*scope,row[1])["found"])
            self.assertEqual(retention.receipt(conn,disposal["generation"],"0"*64)["status"],"unknown")
            self.assertEqual(retention.receipt(conn,"0"*64,disposal["selection_sha256"])["status"],"unknown")
            current_disposal=retention.preview(conn,*scope,row[1])
            self.assertEqual(current_disposal["generation"],fresh_generation)
            self.assertEqual(current_disposal["item"],disposal["item"])
            self.assertNotEqual(current_disposal["selection_sha256"],disposal["selection_sha256"])
            with self.assertRaisesRegex(ValueError,"conversion review changed"):
                conversion.review(conn,*scope,**exact_conversion,clock=lambda:15)
            fresh_conversion=conversion.review(conn,*scope,**conversion_options,clock=lambda:15)
            self.assertEqual(fresh_conversion["generation"],fresh_generation)
            self.assertNotEqual(fresh_conversion["review_sha256"],conversion_review["review_sha256"])
            self.assertEqual(fresh_conversion["coordinate_manifest_sha256"],conversion_review["coordinate_manifest_sha256"])
            with self.assertRaises(ValueError):
                prerequisites.preview(conn,*scope,**combined_options,clock=lambda:15)
            fresh_combined=prerequisites.preview(conn,*scope,**conversion_options,
                expected_review_sha256=fresh_conversion["review_sha256"],clock=lambda:15)
            self.assertEqual(fresh_combined["inventory_sha256"],combined["inventory_sha256"])
            self.assertNotEqual(fresh_combined["prerequisites_sha256"],combined["prerequisites_sha256"])
            with self.assertRaisesRegex(ValueError,"generation changed"):
                revision_storage.save(conn,*scope,**save_options,clock=lambda:15)
            fresh=revision_storage.prepare(conn,*scope,**revision_options,clock=lambda:15)
            self.assertEqual(fresh,{**prepared_revision,"generation":fresh_generation})
            save_options={**save_options,"expected_generation":fresh_generation}
            self.assertEqual(revision_storage.save(conn,*scope,**save_options,clock=lambda:15),
                             {**saved_revision,"generation":fresh_generation,"created":False})
            self.assertEqual(revision_history.history(conn,*scope),first_page)
            revoke_local_permission(conn,self.cid,self.path)
            conn.commit()
            with self.assertRaises(ValueError):
                conversion.report(self.data,*scope,**conversion_options,clock=lambda:15)
            with self.assertRaises(ValueError):
                prerequisites.report(self.data,*scope,**conversion_options,
                    expected_review_sha256=fresh_conversion["review_sha256"],clock=lambda:15)
            with self.assertRaises(ValueError):
                revision_storage.save(conn,*scope,**save_options,clock=lambda:15)
            self.assertEqual(conn.execute("SELECT record_json,record_sha256,recorded_at FROM advisory_caption_revisions WHERE record_sha256=?",(row[1],)).fetchone(),row)
            self.assertEqual(revision_history.history(conn,*scope),first_page)
            self.assertEqual(revision_history.lookup(conn,*scope,row[1]),looked)
            self.assertEqual(retention.preview_report(self.data,*scope,row[1]),current_disposal)
            self.assertEqual(retention.receipt(conn,disposal["generation"],disposal["selection_sha256"]),latest)
            conn.execute("BEGIN IMMEDIATE")
            generation_fence.advance_locked(conn,fresh_generation)
            conn.commit()
            superseded=retention.receipt(conn,disposal["generation"],disposal["selection_sha256"])
            self.assertEqual(superseded["status"],"unknown")
            self.assertTrue(superseded["generation_changed"])
            self.assertFalse(superseded["current_absence_verified"])
            with self.assertRaises(ValueError):
                recovery.replay_report(self.data,*scope,row[1],**recovery_options)
            with self.assertRaises(ValueError):
                preview(conn,self.cid,rid,clock=lambda:12,**options)
            with self.assertRaises(ValueError):
                save_draft(conn,self.cid,recipe,**draft_options)
            self.assertEqual(conn.execute("SELECT recipe_json,draft_sha256 FROM advisory_edit_drafts").fetchall(),[(raw,draft_digest)])
            self.assertEqual(draft_history(conn,self.cid,lineage_digest)["items"],[item])
            self.assertTrue(draft_lookup(conn,self.cid,lineage_digest,draft_digest)["found"])
            with self.assertRaises(ValueError):
                draft_replay(conn,self.cid,lineage_digest,draft_digest,clock=lambda:14)
            with self.assertRaises(ValueError):
                read_page(conn,self.cid,lineage_digest,draft_digest,clock=lambda:14)
            with self.assertRaises(ValueError):
                page_report(self.data,self.cid,lineage_digest,draft_digest,clock=lambda:14)
            with self.assertRaises(ValueError):
                correction_report(self.data,self.cid,lineage_digest,draft_digest,correction_raw,clock=lambda:14)

    def test_long_clip_lineage_cli_is_read_only_and_digest_fenced(self):
        from cliplard.long_clip_lineage import preview
        from cliplard.highlights import preview_long_highlights
        from cliplard.long_transcription import _encode,_hash
        from cliplard.__main__ import main
        from contextlib import redirect_stdout,redirect_stderr
        from io import StringIO
        import json
        settings={"min_ms":1000,"target_ms":1000,"max_ms":2000}
        with database(self.data) as conn:
            payload=_encode(Transcript("en",1000,(Segment(0,1000,"Synthetic."),)).to_dict())
            conn.execute("""UPDATE long_transcription_windows SET state='completed',attempts=1,
                payload_json=?,payload_sha256=? WHERE run_id=?""",(payload,_hash(payload),self.rid))
            conn.commit()
            review=preview_long_highlights(conn,self.cid,self.rid,clock=lambda:12,**settings)
            options={"expected_review_sha256":review["review_sha256"],
                     "proposal_sha256":review["candidates"][0]["proposal_sha256"],**settings}
            result=preview(conn,self.cid,self.rid,clock=lambda:12,**options)
            digest=result["lineage_sha256"]
            self.assertFalse(result["expected_lineage_matched"])
            self.assertEqual(preview(conn,self.cid,self.rid,clock=lambda:12,expected_lineage_sha256=digest,**options),
                {**result,"expected_lineage_matched":True})
            for invalid in ("bad","a"*64,"a"*63+"\\n"):
                with self.assertRaises(ValueError):
                    preview(conn,self.cid,self.rid,clock=lambda:12,expected_lineage_sha256=invalid,**options)
        args=["--data-dir",str(self.data),"long-transcription-clip-lineage",self.cid,self.rid,
              "--expected-review-sha256",options["expected_review_sha256"],"--proposal-sha256",options["proposal_sha256"],
              "--min-ms","1000","--target-ms","1000","--max-ms","2000"]
        db=self.data/"cliplard.sqlite3"
        before=db.read_bytes()
        with redirect_stdout(StringIO()) as out,redirect_stderr(StringIO()), \
             patch("cliplard.__main__.database",side_effect=AssertionError("no migration")):
            self.assertEqual(main(args+["--expected-lineage-sha256",digest]),0)
        self.assertEqual(json.loads(out.getvalue()),{**result,"expected_lineage_matched":True})
        self.assertEqual(db.read_bytes(),before)
        with redirect_stdout(StringIO()),redirect_stderr(StringIO()), \
             patch("cliplard.__main__.database",side_effect=AssertionError("no migration")):
            self.assertNotEqual(main(args+["--expected-lineage-sha256","a"*64]),0)
        self.assertEqual(db.read_bytes(),before)
        with database(self.data) as conn:
            changed=_encode(Transcript("en",1000,(Segment(0,1000,"Changed."),)).to_dict())
            conn.execute("UPDATE long_transcription_windows SET payload_json=?,payload_sha256=? WHERE run_id=?",
                (changed,_hash(changed),self.rid))
            conn.commit()
            with self.assertRaisesRegex(ValueError,"Long highlight review changed"):
                preview(conn,self.cid,self.rid,clock=lambda:12,expected_lineage_sha256=digest,**options)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM transcripts").fetchone()[0],0)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM clip_candidates").fetchone()[0],0)

    def test_advisory_lineage_save_is_exact_idempotent_and_isolated(self):
        from cliplard.long_clip_lineage import preview,save
        from cliplard.highlights import preview_long_highlights
        from cliplard.long_transcription import _encode,_hash
        settings={"min_ms":1000,"target_ms":1000,"max_ms":2000}
        with database(self.data) as conn:
            payload=_encode(Transcript("en",1000,(Segment(0,1000,"Synthetic."),)).to_dict())
            conn.execute("""UPDATE long_transcription_windows SET state='completed',attempts=1,
                payload_json=?,payload_sha256=? WHERE run_id=?""",(payload,_hash(payload),self.rid))
            conn.commit()
            review=preview_long_highlights(conn,self.cid,self.rid,clock=lambda:12,**settings)
            options={"expected_review_sha256":review["review_sha256"],
                     "proposal_sha256":review["candidates"][0]["proposal_sha256"],**settings}
            projection=preview(conn,self.cid,self.rid,clock=lambda:12,**options)
            options["expected_lineage_sha256"]=projection["lineage_sha256"]
            for overrides in ({"confirmed":False},{"confirmed":1},{"expected_lineage_sha256":None},
                              {"expected_lineage_sha256":"a"*64},{"expected_review_sha256":"b"*64},
                              {"proposal_sha256":"c"*64}):
                with self.assertRaises(ValueError):
                    save(conn,self.cid,self.rid,clock=lambda:12,**{**options,"confirmed":True,**overrides})
                self.assertFalse(conn.in_transaction)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM advisory_clip_lineage").fetchone()[0],0)
            first=save(conn,self.cid,self.rid,clock=lambda:12,confirmed=True,**options)
            self.assertTrue(first["created"])
            self.assertTrue(first["advisory_only"])
            self.assertFalse(first["candidate_creation_authorized"])
            self.assertFalse(first["publishing_enabled"])
            self.assertEqual(save(conn,self.cid,self.rid,clock=lambda:13,confirmed=True,**options),
                             {**first,"created":False})
            self.assertEqual(conn.execute("SELECT simulated,recorded_at,clip_transcript_sha256 FROM advisory_clip_lineage").fetchone(),
                             (1,12,projection["clip_transcript_sha256"]))
            conn.execute("BEGIN")
            with self.assertRaises(ValueError):
                save(conn,self.cid,self.rid,clock=lambda:12,confirmed=True,**options)
            self.assertTrue(conn.in_transaction)
            conn.rollback()
            # A syntactically valid conflicting row must not be overwritten.
            conn.execute("UPDATE advisory_clip_lineage SET clip_transcript_sha256=?",("e"*64,))
            conn.commit()
            with self.assertRaisesRegex(ValueError,"Conflicting advisory lineage"):
                save(conn,self.cid,self.rid,clock=lambda:12,confirmed=True,**options)
            self.assertFalse(conn.in_transaction)
            self.assertEqual(conn.execute("SELECT clip_transcript_sha256 FROM advisory_clip_lineage").fetchone(),("e"*64,))
            changed=_encode(Transcript("en",1000,(Segment(0,1000,"Changed."),)).to_dict())
            conn.execute("UPDATE long_transcription_windows SET payload_json=?,payload_sha256=? WHERE run_id=?",
                         (changed,_hash(changed),self.rid))
            conn.commit()
            with self.assertRaisesRegex(ValueError,"Long highlight review changed"):
                save(conn,self.cid,self.rid,clock=lambda:12,confirmed=True,**options)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM advisory_clip_lineage").fetchone()[0],1)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM transcripts").fetchone()[0],0)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM clip_candidates").fetchone()[0],0)
            revoke_local_permission(conn,self.cid,self.path)
            conn.commit()
            with self.assertRaises(ValueError):
                save(conn,self.cid,self.rid,clock=lambda:12,confirmed=True,**options)

    def test_advisory_lineage_cli_save_and_historical_read(self):
        from cliplard.long_clip_lineage import preview
        from cliplard.highlights import preview_long_highlights
        from cliplard.long_transcription import _encode,_hash
        from cliplard.long_lineage_history import history,history_report,lookup,lookup_report
        from cliplard.__main__ import main
        from contextlib import redirect_stdout,redirect_stderr
        from io import StringIO
        import json
        settings={"min_ms":1000,"target_ms":1000,"max_ms":2000}
        with database(self.data) as conn:
            payload=_encode(Transcript("en",1000,(Segment(0,1000,"Synthetic."),)).to_dict())
            conn.execute("""UPDATE long_transcription_windows SET state='completed',attempts=1,
                payload_json=?,payload_sha256=? WHERE run_id=?""",(payload,_hash(payload),self.rid))
            conn.commit()
            review=preview_long_highlights(conn,self.cid,self.rid,clock=lambda:12,**settings)
            proposal=review["candidates"][0]["proposal_sha256"]
            projection=preview(conn,self.cid,self.rid,clock=lambda:12,
                expected_review_sha256=review["review_sha256"],proposal_sha256=proposal,**settings)
        args=["--data-dir",str(self.data),"long-transcription-lineage-save",self.cid,self.rid,
              "--expected-review-sha256",review["review_sha256"],"--proposal-sha256",proposal,
              "--expected-lineage-sha256",projection["lineage_sha256"],"--min-ms","1000","--target-ms","1000","--max-ms","2000"]
        # Use deterministic time for the synthetic permission fixture.
        from cliplard.long_clip_lineage import save as actual_save
        def fixed_save(*args,**kwargs):
            return actual_save(*args,clock=lambda:12,**kwargs)
        with patch("cliplard.long_lineage_history.save",side_effect=fixed_save), \
             patch("cliplard.__main__.database",side_effect=AssertionError("no migration")):
            for created in (True,False):
                with redirect_stdout(StringIO()) as out,redirect_stderr(StringIO()):
                    self.assertEqual(main(args+["--confirm-advisory-save"]),0)
                self.assertIs(json.loads(out.getvalue())["created"],created)
        db=self.data/"cliplard.sqlite3"
        before=db.read_bytes()
        with redirect_stdout(StringIO()) as out,redirect_stderr(StringIO()), \
             patch("cliplard.__main__.database",side_effect=AssertionError("no migration")):
            self.assertEqual(main(["--data-dir",str(self.data),"long-transcription-lineage-history",self.cid]),0)
        result=json.loads(out.getvalue())
        self.assertEqual(result["total"],1)
        self.assertEqual(result["items"][0]["lineage_sha256"],projection["lineage_sha256"])
        self.assertTrue(result["manifest_digests_checked"])
        self.assertFalse(result["current_permission_verified"])
        self.assertFalse(result["candidate_creation_authorized"])
        self.assertEqual(db.read_bytes(),before)
        self.assertEqual(history_report(self.data,self.other)["total"],0)
        self.assertEqual(history_report(self.data,self.cid,page=40000)["page"],0)
        digest=projection["lineage_sha256"]
        with redirect_stdout(StringIO()) as out,redirect_stderr(StringIO()), \
             patch("cliplard.__main__.database",side_effect=AssertionError("no migration")):
            self.assertEqual(main(["--data-dir",str(self.data),"long-transcription-lineage-lookup",self.cid,digest]),0)
        found=json.loads(out.getvalue())
        self.assertTrue(found["found"])
        self.assertTrue(found["manifest_digest_checked"])
        self.assertEqual(found["item"],result["items"][0])
        self.assertFalse(found["current_permission_verified"])
        self.assertFalse(found["candidate_creation_authorized"])
        for cid,key in ((self.other,digest),(self.cid,"0"*64)):
            missing=lookup_report(self.data,cid,key)
            self.assertFalse(missing["found"])
            self.assertIsNone(missing["item"])
            self.assertFalse(missing["manifest_digest_checked"])
        self.assertEqual(db.read_bytes(),before)
        with self.assertRaises(ValueError):
            lookup_report(self.data,self.cid,"bad")
        with database(self.data) as conn:
            revoke_local_permission(conn,self.cid,self.path)
            conn.commit()
            self.assertEqual(history(conn,self.cid)["items"],result["items"])
            self.assertEqual(lookup(conn,self.cid,digest),found)
            conn.execute("UPDATE advisory_clip_lineage SET clip_transcript_sha256=?",("e"*64,))
            conn.commit()
            with self.assertRaisesRegex(ValueError,"digest mismatch"):
                history(conn,self.cid)
            with self.assertRaisesRegex(ValueError,"digest mismatch"):
                lookup(conn,self.cid,digest)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM transcripts").fetchone()[0],0)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM clip_candidates").fetchone()[0],0)

    def test_advisory_lineage_concurrent_save_and_history_paging(self):
        import sqlite3
        from concurrent.futures import ThreadPoolExecutor
        from threading import Barrier
        from contextlib import closing
        from cliplard.long_clip_lineage import preview,save
        from cliplard.highlights import preview_long_highlights
        from cliplard.long_transcription import _encode,_hash
        from cliplard.long_lineage_history import history
        settings={"min_ms":1000,"target_ms":1000,"max_ms":2000}
        def selection(conn,limit):
            opts={**settings,"limit":limit}
            review=preview_long_highlights(conn,self.cid,self.rid,clock=lambda:12,**opts)
            opts.update(expected_review_sha256=review["review_sha256"],
                        proposal_sha256=review["candidates"][0]["proposal_sha256"])
            projection=preview(conn,self.cid,self.rid,clock=lambda:12,**opts)
            return {**opts,"expected_lineage_sha256":projection["lineage_sha256"]}
        with database(self.data) as conn:
            payload=_encode(Transcript("en",1000,(Segment(0,1000,"Synthetic."),)).to_dict())
            conn.execute("""UPDATE long_transcription_windows SET state='completed',attempts=1,
                payload_json=?,payload_sha256=? WHERE run_id=?""",(payload,_hash(payload),self.rid))
            conn.commit()
            options=selection(conn,1)
        barrier=Barrier(2)
        def concurrent_save():
            with closing(sqlite3.connect(self.data/"cliplard.sqlite3",timeout=10)) as conn:
                conn.execute("PRAGMA foreign_keys=ON")
                barrier.wait(timeout=10)
                return save(conn,self.cid,self.rid,confirmed=True,clock=lambda:12,**options)
        with ThreadPoolExecutor(max_workers=2) as workers:
            futures=[workers.submit(concurrent_save) for _ in range(2)]
            results=[f.result(timeout=20) for f in futures]
        self.assertEqual(sorted(r["created"] for r in results),[False,True])
        self.assertEqual({r["lineage_sha256"] for r in results},{options["expected_lineage_sha256"]})
        with database(self.data) as conn:
            for limit in range(2,27):
                save(conn,self.cid,self.rid,confirmed=True,clock=lambda:12,**selection(conn,limit))
            first=history(conn,self.cid)
            second=history(conn,self.cid,page=1)
            self.assertEqual((first["total"],len(first["items"]),len(second["items"])),(26,25,1))
            ids=[item["lineage_sha256"] for item in first["items"]+second["items"]]
            self.assertEqual(ids,sorted(set(ids),reverse=True))
            self.assertEqual(history(conn,self.cid,page=40000),second)
            self.assertEqual(history(conn,self.other)["total"],0)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM transcripts").fetchone()[0],0)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM clip_candidates").fetchone()[0],0)

    def test_advisory_draft_concurrent_saves_and_full_quota_paging(self):
        import sqlite3
        from concurrent.futures import ThreadPoolExecutor
        from contextlib import closing
        from threading import Barrier
        from cliplard.advisory_edit_drafts import save,history,lookup,replay,MAX_DRAFTS_PER_LINEAGE
        from cliplard.advisory_edit_recipe import build,decode
        from cliplard.long_clip_lineage import preview as lineage_preview,save as save_lineage
        from cliplard.long_caption_compatibility import preview
        from cliplard.highlights import preview_long_highlights
        from cliplard.long_transcription import _encode,_hash
        from cliplard.transcription import Word
        self.assertEqual(MAX_DRAFTS_PER_LINEAGE,100)
        settings={"min_ms":1000,"target_ms":3000,"max_ms":4000,"limit":5}
        with database(self.data) as conn:
            rid=create_run(conn,self.cid,self.sid,total_ms=603000,core_ms=300000,context_ms=0,
                provider="fixture",model="synthetic",simulated=True,device="cpu",config_sha256="a"*64,
                confirmed=True,clock=lambda:10)["id"]
            clip=Transcript("en",3000,(
                Segment(0,1000,"Synthetic first.",(Word(100,900,"Synthetic first."),)),
                Segment(1500,3000,"Synthetic second.",(Word(1600,2900,"Synthetic second."),))))
            for index,transcript in enumerate((Transcript("en",300000,()),Transcript("en",300000,()),clip)):
                raw=_encode(transcript.to_dict())
                conn.execute("""UPDATE long_transcription_windows SET state='completed',attempts=1,
                    payload_json=?,payload_sha256=? WHERE run_id=? AND window_index=?""",(raw,_hash(raw),rid,index))
            conn.commit()
            review=preview_long_highlights(conn,self.cid,rid,clock=lambda:12,**settings)
            selection={**settings,"expected_review_sha256":review["review_sha256"],
                "proposal_sha256":review["candidates"][0]["proposal_sha256"]}
            projection=lineage_preview(conn,self.cid,rid,clock=lambda:12,**selection)
            self.assertEqual((projection["source_start_ms"],projection["source_end_ms"]),(600000,603000))
            lineage_digest=projection["lineage_sha256"]
            selection["expected_lineage_sha256"]=lineage_digest
            save_lineage(conn,self.cid,rid,confirmed=True,clock=lambda:12,**selection)
            self.assertEqual(history(conn,self.cid,lineage_digest,page=3)["items"],[])
            recipes=[]
            for start in range(101):
                report=preview(conn,self.cid,rid,clock=lambda:12,**selection,
                    trim_start_ms=start,trim_end_ms=3000,mode="emphasis")
                raw,digest=build(report,**settings)
                recipes.append((decode(raw,digest),digest))
            self.assertEqual(len({digest for _,digest in recipes}),101)

        def persist(conn,pair,now=13):
            recipe,digest=pair
            return save(conn,self.cid,recipe,expected_draft_sha256=digest,
                        confirmed=True,clock=lambda:now)

        def race(pairs):
            barrier=Barrier(2)
            def worker(pair):
                with closing(sqlite3.connect(self.data/"cliplard.sqlite3",timeout=10)) as conn:
                    conn.execute("PRAGMA foreign_keys=ON")
                    conn.execute("PRAGMA trusted_schema=OFF")
                    barrier.wait(timeout=10)
                    try:
                        return persist(conn,pair)
                    except ValueError as exc:
                        if str(exc)!="Advisory draft limit reached":
                            raise
                        self.assertFalse(conn.in_transaction)
                        return None
            with ThreadPoolExecutor(max_workers=2) as workers:
                futures=[workers.submit(worker,pair) for pair in pairs]
                return [future.result(timeout=25) for future in futures]

        duplicate=race((recipes[0],recipes[0]))
        self.assertTrue(all(receipt is not None for receipt in duplicate))
        self.assertEqual(sorted(receipt["created"] for receipt in duplicate),[False,True])
        self.assertEqual({receipt["recorded_at"] for receipt in duplicate},{13})
        with database(self.data) as conn:
            for pair in recipes[1:99]:
                self.assertTrue(persist(conn,pair)["created"])
            self.assertEqual(history(conn,self.cid,lineage_digest)["total"],99)
        # Two distinct valid recipes compete for one remaining slot.
        boundary=race(recipes[99:])
        winners=[receipt for receipt in boundary if receipt is not None]
        self.assertEqual(len(winners),1)
        self.assertTrue(winners[0]["created"])
        winner=winners[0]["draft_sha256"]
        expected={digest for _,digest in recipes[:99]}|{winner}
        loser=next(pair for pair in recipes[99:] if pair[1]!=winner)
        with database(self.data) as conn:
            pages=[history(conn,self.cid,lineage_digest,page=page) for page in range(4)]
            for page,report in enumerate(pages):
                self.assertEqual((report["page"],report["total"],len(report["items"])),(page,100,25))
                # Default CLI JSON includes spaces; keep the actual envelope below
                # the existing native subprocess stdout cap even at full pages.
                import json
                self.assertLessEqual(len((json.dumps(report)+"\n").encode("utf-8")),65536)
            items=[item for report in pages for item in report["items"]]
            self.assertEqual([item["draft_sha256"] for item in items],sorted(expected,reverse=True))
            self.assertEqual({item["recorded_at"] for item in items},{13})
            self.assertFalse(persist(conn,recipes[0],now=14)["created"])
            self.assertEqual(persist(conn,recipes[0],now=14)["recorded_at"],13)
            with self.assertRaisesRegex(ValueError,"limit reached"):
                persist(conn,loser,now=14)
            self.assertFalse(lookup(conn,self.cid,lineage_digest,loser[1])["found"])
            restored=replay(conn,self.cid,lineage_digest,winner,clock=lambda:14)
            self.assertTrue(restored["exact_replay_matched"])
            self.assertEqual(restored["item"]["draft_sha256"],winner)
            self.assertEqual(conn.execute("PRAGMA foreign_key_check").fetchall(),[])
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM advisory_edit_drafts").fetchone()[0],100)
            for table in ("transcripts","clip_candidates","caption_revisions","timeline_revisions"):
                self.assertEqual(conn.execute("SELECT COUNT(*) FROM "+table).fetchone()[0],0)

    def test_caption_revision_concurrent_capacity_and_mult_page_recovery(self):
        import json
        import sqlite3
        from concurrent.futures import ThreadPoolExecutor
        from contextlib import closing
        from threading import Barrier
        from unittest.mock import patch
        from cliplard import advisory_caption_removal as removal,advisory_caption_retention as retention
        from cliplard import advisory_caption_generation as fence
        from cliplard.advisory_edit_drafts import save as save_draft
        from cliplard.advisory_edit_recipe import build,decode
        from cliplard.long_clip_lineage import preview as lineage_preview,save as save_lineage
        from cliplard.long_caption_compatibility import preview
        from cliplard.highlights import preview_long_highlights
        from cliplard.long_transcription import _encode,_hash
        from cliplard.transcription import Word
        from cliplard.advisory_caption_pages import read_page,correction_report
        from cliplard.advisory_caption_schema import MAX_REVISIONS_PER_DRAFT,MAX_REVISIONS_PER_LINEAGE
        from cliplard import advisory_caption_storage as storage,advisory_caption_history as history
        from cliplard.advisory_caption_recovery import replay_page
        self.assertEqual((MAX_REVISIONS_PER_DRAFT,MAX_REVISIONS_PER_LINEAGE),(25,100))
        settings={"min_ms":1000,"target_ms":3000,"max_ms":4000,"limit":5}
        with database(self.data) as conn:
            rid=create_run(conn,self.cid,self.sid,total_ms=603000,core_ms=300000,context_ms=0,
                provider="fixture",model="synthetic",simulated=True,device="cpu",config_sha256="a"*64,
                confirmed=True,clock=lambda:10)["id"]
            words=tuple(Word(50+i*160,150+i*160,f"Word{i}.") for i in range(18))
            clip=Transcript("en",3000,(Segment(0,3000," ".join(w.text for w in words),words),))
            for index,transcript in enumerate((Transcript("en",300000,()),Transcript("en",300000,()),clip)):
                raw=_encode(transcript.to_dict())
                conn.execute("""UPDATE long_transcription_windows SET state='completed',attempts=1,
                    payload_json=?,payload_sha256=? WHERE run_id=? AND window_index=?""",(raw,_hash(raw),rid,index))
            conn.commit()
            review=preview_long_highlights(conn,self.cid,rid,clock=lambda:12,**settings)
            selection={**settings,"expected_review_sha256":review["review_sha256"],
                "proposal_sha256":review["candidates"][0]["proposal_sha256"]}
            projection=lineage_preview(conn,self.cid,rid,clock=lambda:12,**selection)
            self.assertEqual((projection["source_start_ms"],projection["source_end_ms"]),(600000,603000))
            lineage=projection["lineage_sha256"]
            selection["expected_lineage_sha256"]=lineage
            save_lineage(conn,self.cid,rid,confirmed=True,clock=lambda:12,**selection)
            scopes=[]
            originals=[]
            for start in range(5):
                compat=preview(conn,self.cid,rid,clock=lambda:12,**selection,
                    trim_start_ms=start,trim_end_ms=3000,mode="emphasis")
                raw,digest=build(compat,**settings)
                save_draft(conn,self.cid,decode(raw,digest),expected_draft_sha256=digest,confirmed=True,clock=lambda:13)
                scope=(self.cid,lineage,digest)
                first=read_page(conn,*scope,clock=lambda:14)
                pages=[first]+[read_page(conn,*scope,page=p,expected_base_sha256=first["base_sha256"],clock=lambda:14) for p in (1,2)]
                self.assertEqual([len(p["cues"]) for p in pages],[8,8,2])
                originals.append(pages)
                scopes.append(scope)

        def options(conn,draft_index,revision_index):
            scope=scopes[draft_index]
            pages=originals[draft_index]
            base=pages[0]["base_sha256"]
            patches=[{"index":cue["index"],"expected_cue_sha256":cue["original_cue_sha256"],
                      "text":f"Fixture {draft_index}-{revision_index}-{cue['index']} 😀."}
                     for cue in (pages[0]["cues"][0],pages[1]["cues"][0],pages[2]["cues"][1])]
            revision=_hash(_encode({"schema_version":1,"kind":"advisory-caption-text-revision-v1",
                                   "base_sha256":base,"replacements":patches}))
            opts={"expected_base_sha256":base,"expected_revision_sha256":revision,"replacements":patches}
            receipt=storage.prepare(conn,*scope,**opts,clock=lambda:14)
            return scope,{**opts,"expected_record_sha256":receipt["record_sha256"],"expected_generation":receipt["generation"],"confirmed":True}

        def persist(conn,prepared,now=14):
            scope,opts=prepared
            return storage.save(conn,*scope,**opts,clock=lambda:now)

        def race(prepared):
            barrier=Barrier(2)
            def worker(pair):
                with closing(sqlite3.connect(self.data/"cliplard.sqlite3",timeout=10)) as conn:
                    conn.execute("PRAGMA foreign_keys=ON")
                    conn.execute("PRAGMA trusted_schema=OFF")
                    barrier.wait(timeout=10)
                    try:
                        return persist(conn,pair)
                    except ValueError as exc:
                        if str(exc)!="Caption revision storage limit reached":
                            raise
                        self.assertFalse(conn.in_transaction)
                        return None
            with ThreadPoolExecutor(max_workers=2) as workers:
                futures=[workers.submit(worker,pair) for pair in prepared]
                return [future.result(timeout=25) for future in futures]

        with database(self.data) as conn:
            first=options(conn,0,0)
        duplicates=race((first,first))
        self.assertEqual(sorted(v["created"] for v in duplicates),[False,True])
        self.assertEqual({v["recorded_at"] for v in duplicates},{14})
        with database(self.data) as conn:
            for i in range(1,24):
                self.assertTrue(persist(conn,options(conn,0,i))["created"])
            draft_boundary=[options(conn,0,i) for i in (24,25)]
        draft_race=race(draft_boundary)
        self.assertEqual(sum(v is not None for v in draft_race),1)
        with database(self.data) as conn:
            self.assertEqual(history.history(conn,*scopes[0])["total"],25)
            for draft_index,count in ((1,25),(2,25),(3,24)):
                for i in range(count):
                    self.assertTrue(persist(conn,options(conn,draft_index,i))["created"])
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM advisory_caption_revisions").fetchone()[0],99)
            lineage_boundary=[options(conn,3,24),options(conn,4,0)]
        lineage_race=race(lineage_boundary)
        self.assertEqual(sum(v is not None for v in lineage_race),1)
        with database(self.data) as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM advisory_caption_revisions").fetchone()[0],100)
            self.assertFalse(persist(conn,first,now=15)["created"])
            for boundary,outcomes in ((draft_boundary,draft_race),(lineage_boundary,lineage_race)):
                for prepared,outcome in zip(boundary,outcomes):
                    scope,opts=prepared
                    found=history.lookup(conn,*scope,opts["expected_record_sha256"])
                    self.assertEqual(found["found"],outcome is not None)
                    if outcome is None:
                        with self.assertRaisesRegex(ValueError,"limit reached"):
                            persist(conn,prepared,now=15)
            full_history=[history.history(conn,*scopes[0],page=p) for p in range(3)]
            self.assertEqual([len(p["items"]) for p in full_history],[10,10,5])
            keys=[(item["recorded_at"],item["record_sha256"]) for p in full_history for item in p["items"]]
            self.assertEqual(keys,sorted(set(keys),reverse=True))
            scope,opts=first
            recovered=[]
            for p in range(3):
                request={"page":p,"expected_base_sha256":opts["expected_base_sha256"],"replacements":opts["replacements"]}
                fresh=correction_report(self.data,*scope,json.dumps(request,ensure_ascii=False),clock=lambda:15)
                report=replay_page(conn,*scope,opts["expected_record_sha256"],page=p,
                    expected_base_sha256=opts["expected_base_sha256"],
                    expected_revision_sha256=opts["expected_revision_sha256"],clock=lambda:15)
                self.assertEqual(report["caption_page"],fresh)
                self.assertLessEqual(len((json.dumps(report)+"\n").encode("utf-8")),65536)
                self.assertNotIn("replacements",json.dumps(report))
                recovered.extend(report["caption_page"]["cues"])
            self.assertEqual([cue["index"] for cue in recovered],list(range(18)))
            self.assertEqual([cue["index"] for cue in recovered if cue["manually_changed"]],[0,8,17])
            self.assertEqual([(c["source_start_ms"],c["source_end_ms"]) for c in recovered],
                             [(c["source_start_ms"],c["source_end_ms"]) for p in originals[0] for c in p["cues"]])
            self.assertEqual(conn.execute("PRAGMA foreign_key_check").fetchall(),[])
            for table in ("transcripts","clip_candidates","caption_revisions","timeline_revisions"):
                self.assertEqual(conn.execute("SELECT COUNT(*) FROM "+table).fetchone()[0],0)
            digest=opts["expected_record_sha256"]
            selected=retention.preview(conn,*scope,digest)
            remove_opts={"expected_generation":selected["generation"],
                         "expected_selection_sha256":selected["selection_sha256"],"confirmed":True}
            def remove_selected(connection,**overrides):
                return removal.remove(connection,*scope,digest,**{**remove_opts,**overrides})
            def rows(connection):
                return connection.execute("SELECT * FROM advisory_caption_revisions ORDER BY record_sha256").fetchall()
            before=rows(conn)
            prior=fence.read_state(conn)
            parent_rows=conn.execute("SELECT * FROM advisory_edit_drafts ORDER BY draft_sha256").fetchall()
            for change in ({"confirmed":False},{"confirmed":1},{"expected_generation":"0"*64},
                           {"expected_generation":None},{"expected_selection_sha256":"0"*64},
                           {"expected_selection_sha256":None}):
                with self.subTest(change=change),self.assertRaises(ValueError):
                    remove_selected(conn,**change)
            conn.execute("BEGIN")
            with self.assertRaises(ValueError):
                remove_selected(conn)
            self.assertTrue(conn.in_transaction)
            conn.rollback()
            with self.assertRaises(ValueError):
                removal.remove(conn,self.other,*scope[1:],digest,**remove_opts)
            with self.assertRaises(ValueError):
                removal.remove(conn,*scope,"0"*64,**remove_opts)
            conn.execute("PRAGMA foreign_keys=OFF")
            with self.assertRaises(ValueError):
                remove_selected(conn)
            conn.execute("PRAGMA foreign_keys=ON")
            conn.execute("CREATE TEMP TABLE fixture_shadow(value TEXT)")
            with self.assertRaisesRegex(ValueError,"Unexpected"):
                remove_selected(conn)
            conn.execute("DROP TABLE fixture_shadow")
            conn.execute("CREATE TRIGGER fixture_trigger AFTER DELETE ON advisory_caption_revisions BEGIN SELECT 1; END")
            with self.assertRaisesRegex(ValueError,"Unexpected"):
                remove_selected(conn)
            conn.execute("DROP TRIGGER fixture_trigger")
            with patch.object(removal,"advance_locked",side_effect=ValueError("synthetic rotation failure")):
                with self.assertRaisesRegex(ValueError,"synthetic rotation failure"):
                    remove_selected(conn)
            self.assertFalse(conn.in_transaction)
            self.assertEqual(rows(conn),before)
            self.assertEqual(fence.read_state(conn),prior)
            self.assertEqual(retention.receipt(conn,selected["generation"],selected["selection_sha256"])["status"],"unknown")
            # Fail after a real rotation; both the delete and marker must roll back.
            original_advance=removal.advance_locked
            def fail_after_rotation(*args,**kwargs):
                original_advance(*args,**kwargs)
                raise ValueError("synthetic post-rotation failure")
            with patch.object(removal,"advance_locked",side_effect=fail_after_rotation):
                with self.assertRaisesRegex(ValueError,"post-rotation"):
                    remove_selected(conn)
            self.assertEqual(rows(conn),before)
            self.assertEqual(fence.read_state(conn),prior)
            self.assertFalse(conn.in_transaction)

        # Race a duplicate save against removal on separate writer connections.
        # Either ordering is legal, but the old request cannot resurrect the row.
        barrier=Barrier(2)
        def competing_writer(operation):
            with closing(sqlite3.connect(self.data/"cliplard.sqlite3",timeout=10)) as connection:
                connection.execute("PRAGMA foreign_keys=ON")
                connection.execute("PRAGMA trusted_schema=OFF")
                barrier.wait(timeout=10)
                if operation=="remove":
                    return remove_selected(connection)
                try:
                    return persist(connection,first,now=14)
                except ValueError as exc:
                    if str(exc)!="Caption generation changed":
                        raise
                    self.assertFalse(connection.in_transaction)
                    return None
        with ThreadPoolExecutor(max_workers=2) as workers:
            futures=[workers.submit(competing_writer,operation) for operation in ("remove","save")]
            removed,competing_save=[future.result(timeout=25) for future in futures]
        self.assertTrue(removed["deletion_performed"])
        self.assertEqual(removed["removed_row_count"],1)
        self.assertFalse(removed["secure_erasure_verified"])
        if competing_save is not None:
            self.assertFalse(competing_save["created"])
        self.assertNotIn("Fixture 0-0",json.dumps(removed))
        with database(self.data) as conn:
            self.assertEqual(rows(conn),[row for row in before if row[0]!=digest])
            self.assertEqual(conn.execute("SELECT * FROM advisory_edit_drafts ORDER BY draft_sha256").fetchall(),parent_rows)
            self.assertFalse(history.lookup(conn,*scope,digest)["found"])
            self.assertEqual(history.history(conn,*scope)["total"],24)
            self.assertEqual(retention.receipt(conn,selected["generation"],selected["selection_sha256"])["status"],"latest_marker_matched")
            with self.assertRaisesRegex(ValueError,"generation changed"):
                persist(conn,first,now=14)
            with self.assertRaisesRegex(ValueError,"generation changed"):
                remove_selected(conn)
            # Newly prepared identical content can intentionally reuse the same
            # recording timestamp; stale selection must still fail (ABA).
            fresh_first=options(conn,0,0)
            recreated=persist(conn,fresh_first,now=14)
            self.assertTrue(recreated["created"])
            self.assertEqual(recreated["recorded_at"],14)
            self.assertEqual(recreated["record_sha256"],digest)
            self.assertEqual(rows(conn),before)
            self.assertNotEqual(recreated["generation"],selected["generation"])
            with self.assertRaisesRegex(ValueError,"generation changed"):
                remove_selected(conn)
            new_selection=retention.preview(conn,*scope,digest)
            self.assertNotEqual(new_selection["selection_sha256"],selected["selection_sha256"])
            self.assertEqual(new_selection["item"],selected["item"])
            # Revocation blocks replay and save, not logical removal of stored text.
            revoke_local_permission(conn,self.cid,self.path)
            conn.commit()
            self.assertEqual(history.history(conn,*scope)["total"],25)
            with self.assertRaises(ValueError):
                replay_page(conn,*scope,digest,expected_base_sha256=opts["expected_base_sha256"],
                    expected_revision_sha256=opts["expected_revision_sha256"],clock=lambda:15)
            from cliplard.__main__ import main
            from contextlib import redirect_stdout,redirect_stderr
            from io import StringIO
            prefix=["--data-dir",str(self.data),"long-transcription-caption-removal-"]
            def cli(command,args):
                with redirect_stdout(StringIO()) as out,redirect_stderr(StringIO()) as err,patch(
                        "cliplard.__main__.database",side_effect=AssertionError("no implicit migration")):
                    code=main(prefix[:2]+[prefix[2]+command]+args)
                self.assertNotIn("Fixture 0-0",out.getvalue()+err.getvalue())
                self.assertNotIn("record_json",out.getvalue()+err.getvalue())
                return code,json.loads(out.getvalue()) if code==0 else None
            identity=["--expected-generation",new_selection["generation"],
                      "--expected-selection-sha256",new_selection["selection_sha256"]]
            args=[*scope,digest,*identity,"--confirm-logical-removal"]
            before_cli=rows(conn)
            self.assertEqual(cli("preview",[*scope,digest]),(0,new_selection))
            self.assertEqual(cli("receipt",identity)[1]["status"],"unknown")
            with self.assertRaises(SystemExit):
                cli("confirmed",args[:-1])
            with self.assertRaises(SystemExit):
                cli("confirmed",args[:4]+args[6:])
            with self.assertRaises(SystemExit):
                cli("confirmed",args+["--all"])
            stale=args.copy()
            stale[stale.index("--expected-generation")+1]=selected["generation"]
            self.assertNotEqual(cli("confirmed",stale)[0],0)
            wrong=args.copy()
            wrong[wrong.index("--expected-selection-sha256")+1]="0"*64
            self.assertNotEqual(cli("confirmed",wrong)[0],0)
            self.assertEqual(rows(conn),before_cli)
            self.assertEqual(retention.preview(conn,*scope,digest),new_selection)
            code,second=cli("confirmed",args)
            self.assertEqual(code,0)
            self.assertTrue(second["deletion_performed"])
            self.assertFalse(second["secure_erasure_verified"])
            self.assertEqual(second["selection_sha256"],new_selection["selection_sha256"])
            self.assertEqual(cli("receipt",identity),(0,retention.receipt(conn,new_selection["generation"],new_selection["selection_sha256"])))
            self.assertEqual(cli("preview",[*scope,digest])[1]["found"],False)
            self.assertNotEqual(cli("confirmed",args)[0],0)
            self.assertEqual(rows(conn),[row for row in before if row[0]!=digest])
            self.assertEqual(retention.receipt(conn,selected["generation"],selected["selection_sha256"])["status"],"unknown")
            self.assertEqual(retention.receipt(conn,new_selection["generation"],new_selection["selection_sha256"])["status"],"latest_marker_matched")
            self.assertEqual(conn.execute("PRAGMA foreign_key_check").fetchall(),[])
            self.assertEqual(conn.execute("SELECT * FROM advisory_edit_drafts ORDER BY draft_sha256").fetchall(),parent_rows)

    def test_long_highlight_review_binds_journal_settings_and_proposals(self):
        from cliplard.highlights import preview_long_highlights
        from cliplard.long_transcription import _encode,_hash
        settings={"min_ms":1000,"target_ms":1000,"max_ms":2000,"limit":5}
        with database(self.data) as conn:
            # Synthetic payloads only; no actual inference or production eligibility.
            t=Transcript("en",1000,(Segment(0,1000,"Synthetic example."),))
            payload=_encode(t.to_dict())
            conn.execute("""UPDATE long_transcription_windows SET state='completed',attempts=1,
                payload_json=?,payload_sha256=? WHERE run_id=?""",(payload,_hash(payload),self.rid))
            conn.commit()
            def review(**opts):
                return preview_long_highlights(conn,self.cid,self.rid,clock=lambda:12,**{**settings,**opts})
            before=review()
            self.assertTrue(before["simulated"])
            self.assertTrue(before["proposal_ids_are_advisory"])
            self.assertFalse(before["candidate_creation_authorized"])
            digest=before["review_sha256"]
            self.assertEqual(review()["review_sha256"],digest)
            self.assertTrue(review(expected_review_sha256=digest)["expected_review_matched"])
            self.assertEqual(review()["candidates"],before["candidates"])
            changed=review(keywords=("missing",))
            self.assertEqual(changed["journal_sha256"],before["journal_sha256"])
            self.assertNotEqual(changed["review_sha256"],digest)
            with self.assertRaisesRegex(ValueError,"Long highlight review changed"):
                review(keywords=("missing",),expected_review_sha256=digest)
            # Change text while keeping timing and score constant. The exact
            # journal fingerprint must still invalidate prior proposals.
            payload=_encode(Transcript("en",1000,(Segment(0,1000,"Different example."),)).to_dict())
            conn.execute("""UPDATE long_transcription_windows SET payload_json=?,payload_sha256=?
                WHERE run_id=? AND window_index=0""",(payload,_hash(payload),self.rid))
            conn.commit()
            after=review()
            self.assertNotEqual(after["journal_sha256"],before["journal_sha256"])
            self.assertNotEqual(after["review_sha256"],digest)
            self.assertNotEqual(after["candidates"][0]["proposal_sha256"],before["candidates"][0]["proposal_sha256"])
            with self.assertRaisesRegex(ValueError,"Long highlight review changed"):
                review(expected_review_sha256=digest)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM clip_candidates").fetchone()[0],0)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM transcripts").fetchone()[0],0)
            self.assertEqual(conn.execute("SELECT window_index FROM long_window_execution_observations WHERE run_id=?",(self.rid,)).fetchall(),[])

    def test_configured_observation_mismatch_fails_without_payload(self):
        from cliplard import long_transcription as long
        from cliplard.long_configured_worker import work_configured
        from cliplard.local_models import register_model,set_preference
        from cliplard.whisper_adapter import _REQUIRED
        from cliplard.media_tools import MediaInfo
        directory=self.path.parent/"observation-model"
        directory.mkdir()
        for name in _REQUIRED:
            (directory/name).write_bytes(b"synthetic model")
        with database(self.data) as conn:
            model=register_model(conn,directory,"observation-test",confirmed=True)
            digest=set_preference(conn,self.cid,model["id"],
                {"device":"cpu","compute_type":"int8","cpu_threads":2,"language":"en","beam_size":5},
                confirmed=True)["preference"]["config_sha256"]
            rid=long.create_configured_run(conn,self.cid,self.sid,total_ms=2000,core_ms=1000,
                context_ms=0,expected_config_sha256=digest,confirmed=True,clock=lambda:10)["id"]
            capture=long._capture_configured_payload
            for index,field in enumerate(("source_sha256","payload_sha256")):
                def tamper(*args,**kwargs):
                    payload,fields,_=capture(*args,**kwargs)
                    fields[field]="c"*64
                    # Even a freshly recomputed, internally consistent digest cannot
                    # override the independent permission or payload context.
                    return payload,fields,long.observation_sha256(fields)
                with patch("cliplard.long_configured_worker.review_runtime",return_value={"package_metadata_complete":True}), \
                     patch("cliplard.long_configured_worker.probe_snapshot",return_value=MediaInfo(2.0,1920,1080,30.0,True)), \
                     patch("cliplard.segmented_audio._run",return_value=bytes(32000)), \
                     patch("cliplard.whisper_adapter.LocalWhisper.transcribe",return_value=self.provider.transcript), \
                     patch.object(long,"_capture_configured_payload",side_effect=tamper):
                    result=work_configured(conn,self.cid,rid,index,self.tool,self.tool,self.sample,
                        expected_attempts=0,expected_config_sha256=digest,expected_review_sha256="b"*64,
                        ram_bytes=GIB,vram_bytes=0,confirmed=True,clock=lambda:11)
                self.assertEqual(result["windows"][index]["state"],"failed")
            self.assertEqual(conn.execute("SELECT state,payload_json,payload_sha256 FROM long_transcription_windows WHERE run_id=? ORDER BY window_index",
                (rid,)).fetchall(),[("failed",None,None)]*2)
            self.assertEqual(conn.execute("SELECT state,payload_sha256,error_code FROM long_window_attempt_evidence WHERE run_id=? ORDER BY window_index",
                (rid,)).fetchall(),[("failed",None,"window_failed")]*2)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM media_slots").fetchone()[0],0)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM long_window_execution_observations").fetchone()[0],0)

    def test_configured_receipt_insert_failure_retains_recoverable_attempt(self):
        import sqlite3
        from cliplard.long_configured_worker import work_configured
        from cliplard.long_transcription import create_configured_run,control_window
        from cliplard.local_models import register_model,set_preference
        from cliplard.whisper_adapter import _REQUIRED
        from cliplard.media_tools import MediaInfo
        directory=self.path.parent/"receipt-failure-model"
        directory.mkdir()
        for name in _REQUIRED:
            (directory/name).write_bytes(b"synthetic model")
        with database(self.data) as conn:
            model=register_model(conn,directory,"receipt-failure-test",confirmed=True)
            digest=set_preference(conn,self.cid,model["id"],
                {"device":"cpu","compute_type":"int8","cpu_threads":2,"language":"en","beam_size":5},
                confirmed=True)["preference"]["config_sha256"]
            rid=create_configured_run(conn,self.cid,self.sid,total_ms=1000,core_ms=1000,
                context_ms=0,expected_config_sha256=digest,confirmed=True,clock=lambda:10)["id"]
            conn.execute("""CREATE TRIGGER synthetic_receipt_failure BEFORE INSERT ON long_window_execution_observations
                BEGIN SELECT RAISE(ABORT,'synthetic insert failure'); END""")
            conn.commit()
            def work(attempt):
                return work_configured(conn,self.cid,rid,0,self.tool,self.tool,self.sample,
                    expected_attempts=attempt,expected_config_sha256=digest,expected_review_sha256="b"*64,
                    ram_bytes=GIB,vram_bytes=0,confirmed=True,clock=lambda:11)
            with patch("cliplard.long_configured_worker.review_runtime",return_value={"package_metadata_complete":True}), \
                 patch("cliplard.long_configured_worker.probe_snapshot",return_value=MediaInfo(1.0,1920,1080,30.0,True)), \
                 patch("cliplard.segmented_audio._run",return_value=bytes(32000)), \
                 patch("cliplard.whisper_adapter.LocalWhisper.transcribe",return_value=self.provider.transcript):
                with self.assertRaises(sqlite3.IntegrityError):
                    work(0)
                self.assertFalse(conn.in_transaction)
                row=conn.execute("SELECT state,attempts,slot_id,payload_json,payload_sha256 FROM long_transcription_windows WHERE run_id=?",(rid,)).fetchone()
                self.assertEqual(row[:2],("running",1))
                self.assertIsNotNone(row[2])
                self.assertEqual(row[3:],(None,None))
                self.assertEqual(conn.execute("SELECT state,payload_sha256 FROM long_window_attempt_evidence WHERE run_id=?",(rid,)).fetchone(),("running",None))
                self.assertEqual(conn.execute("SELECT COUNT(*) FROM media_slots WHERE id=?",(row[2],)).fetchone()[0],1)
                self.assertEqual(conn.execute("SELECT COUNT(*) FROM long_window_execution_observations").fetchone()[0],0)
                conn.execute("DROP TRIGGER synthetic_receipt_failure")
                conn.commit()
                control_window(conn,self.cid,rid,0,"recover_stopped",expected_attempts=1,confirmed=True,clock=lambda:12)
                control_window(conn,self.cid,rid,0,"retry",expected_attempts=1,confirmed=True,clock=lambda:12)
                self.assertEqual(work(1)["windows"][0]["state"],"completed")
            self.assertEqual(conn.execute("SELECT attempt FROM long_window_execution_observations WHERE run_id=?",(rid,)).fetchall(),[(2,)])
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM media_slots").fetchone()[0],0)

    def test_experimental_attempt_evidence_recovery_and_legacy_absence(self):
        from cliplard.long_configured_worker import work_configured
        from cliplard.long_transcription import create_configured_run,control_window
        from cliplard.local_models import register_model,set_preference
        from cliplard.whisper_adapter import _REQUIRED
        from cliplard.media_tools import MediaInfo
        directory=self.path.parent/"interrupted-worker-model"
        directory.mkdir()
        for name in _REQUIRED:
            (directory/name).write_bytes(b"synthetic model")
        with database(self.data) as conn:
            model=register_model(conn,directory,"interrupted-test",confirmed=True)
            digest=set_preference(conn,self.cid,model["id"],
                {"device":"cpu","compute_type":"int8","cpu_threads":2,"language":"en","beam_size":5},
                confirmed=True)["preference"]["config_sha256"]
            rid=create_configured_run(conn,self.cid,self.sid,total_ms=2000,core_ms=1000,
                context_ms=0,expected_config_sha256=digest,confirmed=True,clock=lambda:10)["id"]
            def work(attempt):
                return work_configured(conn,self.cid,rid,0,self.tool,self.tool,self.sample,
                    expected_attempts=attempt,expected_config_sha256=digest,expected_review_sha256="b"*64,
                    ram_bytes=GIB,vram_bytes=0,confirmed=True,clock=lambda:11)
            with patch("cliplard.long_configured_worker.review_runtime",return_value={"package_metadata_complete":True}), \
                 patch("cliplard.long_configured_worker.probe_snapshot",return_value=MediaInfo(2.0,1920,1080,30.0,True)), \
                 patch("cliplard.segmented_audio._run",return_value=bytes(32000)), \
                 patch("cliplard.whisper_adapter.LocalWhisper.transcribe",side_effect=KeyboardInterrupt):
                with self.assertRaises(KeyboardInterrupt):
                    work(0)
            self.assertEqual(conn.execute("SELECT attempt,state FROM long_window_attempt_evidence WHERE run_id=?",(rid,)).fetchall(),[(1,"running")])
            control_window(conn,self.cid,rid,0,"recover_stopped",expected_attempts=1,confirmed=True,clock=lambda:12)
            self.assertEqual(conn.execute("SELECT state,error_code,payload_sha256 FROM long_window_attempt_evidence WHERE run_id=?",(rid,)).fetchone(),
                             ("interrupted","interrupted",None))
            control_window(conn,self.cid,rid,0,"retry",expected_attempts=1,confirmed=True,clock=lambda:12)
            with patch("cliplard.long_configured_worker.review_runtime",return_value={"package_metadata_complete":True}), \
                 patch("cliplard.long_configured_worker.probe_snapshot",return_value=MediaInfo(2.0,1920,1080,30.0,True)), \
                 patch("cliplard.segmented_audio._run",return_value=bytes(32000)), \
                 patch("cliplard.whisper_adapter.LocalWhisper.transcribe",return_value=self.provider.transcript):
                self.assertEqual(work(1)["windows"][0]["state"],"completed")
            self.assertEqual(conn.execute("SELECT attempt,state FROM long_window_attempt_evidence WHERE run_id=? ORDER BY attempt",(rid,)).fetchall(),
                             [(1,"interrupted"),(2,"completed")])
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM long_window_attempt_evidence WHERE run_id=?",(self.rid,)).fetchone()[0],0)
            self.assertEqual(conn.execute("SELECT run_id,attempt FROM long_window_execution_observations").fetchall(),[(rid,2)])
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM media_slots").fetchone()[0],0)

    def test_schema_39_upgrade_preserves_windows_without_inventing_evidence(self):
        with database(self.data) as conn:
            self.work(conn,0)
            before=conn.execute("SELECT * FROM long_transcription_windows WHERE run_id=? ORDER BY window_index",(self.rid,)).fetchall()
            conn.execute("DROP TABLE local_write_recovery")
            conn.execute("DROP TABLE long_window_execution_observations")
            conn.execute("DROP TABLE advisory_caption_generation")
            conn.execute("DROP TABLE advisory_caption_revisions")
            conn.execute("DROP INDEX advisory_draft_campaign_identity")
            conn.execute("DROP TABLE advisory_edit_drafts")
            conn.execute("DROP TABLE advisory_clip_lineage")
            conn.execute("DROP INDEX long_run_campaign_identity")
            conn.execute("DROP TABLE long_window_attempt_evidence")
            conn.execute("PRAGMA user_version=39")
        with database(self.data) as conn:
            self.assertEqual(conn.execute("PRAGMA user_version").fetchone()[0],SCHEMA_VERSION)
            self.assertEqual(conn.execute("SELECT * FROM long_transcription_windows WHERE run_id=? ORDER BY window_index",(self.rid,)).fetchall(),before)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM long_window_attempt_evidence").fetchone()[0],0)
            self.assertEqual(conn.execute("PRAGMA foreign_key_check").fetchall(),[])

    def test_attempt_evidence_pages_are_bounded_and_digest_fenced(self):
        from cliplard.long_attempt_evidence import preview,page_preview
        from cliplard.__main__ import main
        from contextlib import redirect_stdout,redirect_stderr
        from io import StringIO
        import json
        with database(self.data) as conn:
            rid=create_run(conn,self.cid,self.sid,total_ms=26000,core_ms=1000,context_ms=0,
                provider="faster-whisper",model="synthetic-row",simulated=False,device="cpu",
                config_sha256="a"*64,confirmed=True,clock=lambda:10)["id"]
            conn.execute("UPDATE long_transcription_windows SET attempts=1 WHERE run_id=?",(rid,))
            for index in range(26):
                conn.execute("INSERT INTO long_window_attempt_evidence VALUES (?,?,?,?,?,?,'failed',NULL,'window_failed')",
                    (rid,index,1,"a"*64,"b"*64,11))
            conn.commit()
            full=preview(conn,self.cid,rid)
            first=page_preview(conn,self.cid,rid)
            digest=first["attempt_evidence_sha256"]
            snapshot=first["snapshot_sha256"]
            self.assertEqual(first["schema_version"],2)
            self.assertNotIn("snapshot_sha256",full)
            second=page_preview(conn,self.cid,rid,page=1,expected_snapshot_sha256=snapshot)
            self.assertEqual(second["snapshot_sha256"],snapshot)
            self.assertEqual(page_preview(conn,self.cid,rid,page=1,expected_evidence_sha256=digest),second)
            self.assertEqual((first["page"],second["page"]),(0,1))
            self.assertEqual((len(first["attempts"]),len(second["attempts"])),(25,1))
            self.assertEqual(first["attempts"]+second["attempts"],full["attempts"])
            self.assertEqual(first["recorded_attempts"],26)
            self.assertEqual(second["recorded_attempts"],26)
            self.assertEqual(second["attempt_evidence_sha256"],digest)
            self.assertLess(len(json.dumps(first).encode("utf-8")),65536)
            self.assertEqual(page_preview(conn,self.cid,rid,page=30,expected_evidence_sha256=digest),second)
            for options in ({"page":1},{"page":True},{"page":31},{"page":-1},
                            {"expected_evidence_sha256":"bad"},{"expected_evidence_sha256":"c"*64},
                            {"expected_snapshot_sha256":"bad"},{"expected_snapshot_sha256":"c"*64}):
                with self.assertRaises(ValueError):
                    page_preview(conn,self.cid,rid,**options)
            with self.assertRaises(ValueError):
                page_preview(conn,self.other,rid)
            empty=page_preview(conn,self.cid,self.rid)
            self.assertEqual((empty["page"],empty["recorded_attempts"],empty["attempts"]),(0,0,[]))
        db=self.data/"cliplard.sqlite3"
        before=db.read_bytes()
        with redirect_stdout(StringIO()) as out,redirect_stderr(StringIO()), \
             patch("cliplard.__main__.database",side_effect=AssertionError("no migration")):
            self.assertEqual(main(["--data-dir",str(self.data),"long-transcription-evidence-page",
                self.cid,rid,"--page","1","--expected-snapshot-sha256",snapshot]),0)
        self.assertEqual(json.loads(out.getvalue()),second)
        self.assertEqual(db.read_bytes(),before)
        with database(self.data) as conn:
            # Change metadata without changing attempt rows or aggregate counters.
            conn.execute("UPDATE long_transcription_windows SET state='failed',error_code='window_failed' WHERE run_id=? AND window_index=0",(rid,))
            conn.commit()
            changed=page_preview(conn,self.cid,rid)
            self.assertEqual(changed["attempt_evidence_sha256"],digest)
            self.assertEqual(changed["unrecorded_attempts"],first["unrecorded_attempts"])
            self.assertNotEqual(changed["snapshot_sha256"],snapshot)
            with self.assertRaisesRegex(ValueError,"snapshot changed"):
                page_preview(conn,self.cid,rid,page=1,expected_snapshot_sha256=snapshot)
            # Legacy callers can still use the attempt-only digest, explicitly weaker.
            self.assertEqual(page_preview(conn,self.cid,rid,page=1,expected_evidence_sha256=digest)["snapshot_sha256"],changed["snapshot_sha256"])
            conn.execute("UPDATE long_transcription_windows SET attempts=2 WHERE run_id=? AND window_index=1",(rid,))
            conn.commit()
            newer=page_preview(conn,self.cid,rid)
            self.assertEqual(newer["attempt_evidence_sha256"],digest)
            self.assertEqual(newer["unrecorded_attempts"],1)
            self.assertNotEqual(newer["snapshot_sha256"],changed["snapshot_sha256"])
            with self.assertRaisesRegex(ValueError,"snapshot changed"):
                page_preview(conn,self.cid,rid,page=1,expected_snapshot_sha256=changed["snapshot_sha256"])
            conn.execute("UPDATE long_window_attempt_evidence SET review_sha256=? WHERE run_id=? AND window_index=0",
                         ("d"*64,rid))
            conn.commit()
            with self.assertRaisesRegex(ValueError,"Attempt evidence changed"):
                page_preview(conn,self.cid,rid,page=1,expected_evidence_sha256=digest)
            self.assertNotEqual(page_preview(conn,self.cid,rid)["attempt_evidence_sha256"],digest)

    def test_attempt_evidence_review_and_highlight_digest_binding(self):
        from cliplard.long_attempt_evidence import preview
        from cliplard.highlights import preview_long_highlights
        from cliplard.long_transcription import _encode,_hash
        from cliplard.__main__ import main
        from contextlib import redirect_stdout,redirect_stderr
        from io import StringIO
        import json
        settings={"min_ms":1000,"target_ms":1000,"max_ms":2000}
        with database(self.data) as conn:
            rid=create_run(conn,self.cid,self.sid,total_ms=2000,core_ms=1000,context_ms=0,
                provider="faster-whisper",model="synthetic-row",simulated=False,device="cpu",
                config_sha256="a"*64,confirmed=True,clock=lambda:10)["id"]
            payload=_encode(Transcript("en",1000,(Segment(0,1000,"Synthetic."),)).to_dict())
            conn.execute("""UPDATE long_transcription_windows SET state='completed',attempts=1,
                payload_json=?,payload_sha256=? WHERE run_id=?""",(payload,_hash(payload),rid))
            conn.commit()
            old=preview_long_highlights(conn,self.cid,rid,clock=lambda:12,**settings)
            self.assertFalse(old["all_completed_windows_have_evidence"])
            empty=preview(conn,self.cid,rid)
            self.assertEqual(empty["unrecorded_attempts"],2)
            self.assertEqual(empty["recorded_attempts"],0)
            for index in (0,1):
                conn.execute("INSERT INTO long_window_attempt_evidence VALUES (?,?,?,?,?,?,'completed',?,NULL)",
                    (rid,index,1,"a"*64,"b"*64,11,_hash(payload)))
            conn.commit()
            report=preview(conn,self.cid,rid)
            self.assertTrue(report["all_completed_windows_have_evidence"])
            self.assertEqual(report["recorded_attempts"],2)
            self.assertEqual(report["unrecorded_attempts"],0)
            self.assertFalse(report["runtime_verified"])
            self.assertFalse(report["candidate_creation_authorized"])
            new=preview_long_highlights(conn,self.cid,rid,clock=lambda:12,**settings)
            self.assertNotEqual(new["journal_sha256"],old["journal_sha256"])
            self.assertEqual(new["attempt_evidence_sha256"],report["attempt_evidence_sha256"])
            with self.assertRaises(ValueError):
                preview(conn,self.other,rid)
            with self.assertRaisesRegex(ValueError,"Long highlight review changed"):
                preview_long_highlights(conn,self.cid,rid,clock=lambda:12,
                    expected_review_sha256=old["review_sha256"],**settings)
        with redirect_stdout(StringIO()) as out,redirect_stderr(StringIO()), \
             patch("cliplard.__main__.database",side_effect=AssertionError("no migration")):
            self.assertEqual(main(["--data-dir",str(self.data),"long-transcription-evidence",self.cid,rid]),0)
        self.assertEqual(json.loads(out.getvalue()),report)
        with database(self.data) as conn:
            conn.execute("UPDATE long_window_attempt_evidence SET payload_sha256=? WHERE run_id=? AND window_index=0",
                ("c"*64,rid))
            conn.commit()
            with self.assertRaisesRegex(ValueError,"Attempt evidence conflicts"):
                preview(conn,self.cid,rid)
            with self.assertRaisesRegex(ValueError,"Attempt evidence conflicts"):
                preview_long_highlights(conn,self.cid,rid,clock=lambda:12,**settings)

    def test_desktop_long_quality_actual_recorded_merge_roundtrip(self):
        import contextlib
        import io
        import json
        from cliplard.__main__ import main
        from cliplard.desktop_transcript_quality import report
        from cliplard.desktop_transcript_inventory import report as inventory
        from cliplard.transcription import Word
        request={"mode":"long_run","campaign_id":self.cid,"record_id":self.rid}
        listing={"mode":"long_run","campaign_id":self.cid,"page":0}
        def quality():
            return report(self.data,json.dumps(request),clock=lambda:12)
        def records():
            return inventory(self.data,json.dumps(listing),clock=lambda:12)
        self.assertEqual(records()["total"],0)
        with self.assertRaises(ValueError):
            quality()
        # Only the audio provider is simulated. Window recording, merge,
        # evidence hashing, permission checks and desktop projection are real.
        fixture=Transcript("en",1000,(Segment(100,900,"Private synthetic sentence.",
            (Word(100,130,"Private"),Word(200,800,"synthetic"))),))
        with database(self.data) as conn:
            with patch("cliplard.long_transcription.transcribe_window",return_value=fixture):
                self.assertFalse(self.work(conn,1)["complete"])
        self.assertEqual(records()["total"],0)
        with self.assertRaises(ValueError):
            quality()
        with database(self.data) as conn:
            with patch("cliplard.long_transcription.transcribe_window",return_value=fixture):
                self.assertTrue(self.work(conn,0)["complete"])
            merged=merged_run(conn,self.cid,self.rid,clock=lambda:12)
        before=(self.data/"cliplard.sqlite3").read_bytes()
        page=records()
        self.assertEqual(page["items"],[{"id":self.rid,"duration_ms":2000,"created_at":10,
                                         "simulated":True,"recorded_completed_windows":2}])
        result=quality()
        self.assertEqual(result["journal_sha256"],merged["journal_sha256"])
        self.assertEqual(result["quality"]["audio_ms"],2000)
        self.assertEqual(result["quality"]["segment_coverage_ms"],1600)
        self.assertEqual(result["quality"]["segment_coverage_ratio"],0.8)
        self.assertEqual(result["quality"]["word_coverage_ms"],1260)
        self.assertEqual(result["quality"]["largest_untranscribed_gap_ms"],200)
        self.assertEqual(result["quality"]["segments"],2)
        self.assertEqual(result["quality"]["segments_with_word_timing"],2)
        self.assertEqual(result["quality"]["words"],4)
        self.assertEqual(result["quality"]["review_counts"]["short_word"],2)
        self.assertEqual(result["quality"]["review_indicators"],[
            {"code":"short_word","start_ms":100,"end_ms":130},
            {"code":"short_word","start_ms":1100,"end_ms":1130}])
        self.assertTrue(result["simulated"])
        self.assertFalse(result["speech_accuracy_verified"])
        self.assertFalse(result["model_inference_performed"])
        self.assertNotIn("Private synthetic sentence.",json.dumps(result))
        self.assertNotIn(str(self.path),json.dumps(result))
        self.assertEqual(quality(),result)
        with patch("cliplard.__main__.sys.stdin") as stdin,contextlib.redirect_stdout(io.StringIO()) as out:
            stdin.buffer=io.BytesIO(json.dumps(request).encode())
            self.assertEqual(main(["--data-dir",str(self.data),"desktop-transcript-quality"]),0)
        cli=json.loads(out.getvalue())
        self.assertEqual(cli["quality"],result["quality"])
        self.assertEqual(cli["journal_sha256"],result["journal_sha256"])
        self.assertEqual((self.data/"cliplard.sqlite3").read_bytes(),before)
        with self.assertRaises(ValueError):
            report(self.data,json.dumps({**request,"campaign_id":self.other}),clock=lambda:12)
        with database(self.data) as conn:
            revoke_local_permission(conn,self.cid,self.path)
            conn.commit()
        # Metadata can remain discoverable; the full review must fail.
        self.assertEqual(records()["total"],1)
        with self.assertRaises(ValueError):
            quality()

    def test_desktop_long_quality_refuses_tampered_payload_and_source(self):
        import json
        from cliplard.desktop_transcript_quality import report
        from cliplard.desktop_transcript_inventory import report as inventory
        request={"mode":"long_run","campaign_id":self.cid,"record_id":self.rid}
        listing={"mode":"long_run","campaign_id":self.cid,"page":0}
        with database(self.data) as conn:
            with patch("cliplard.long_transcription.transcribe_window",return_value=self.provider.transcript):
                self.work(conn,0)
                self.work(conn,1)
            conn.execute("UPDATE long_transcription_windows SET payload_json='{}' WHERE run_id=? AND window_index=0",(self.rid,))
            conn.commit()
        self.assertEqual(inventory(self.data,json.dumps(listing),clock=lambda:12)["total"],1)
        with self.assertRaises(ValueError):
            report(self.data,json.dumps(request),clock=lambda:12)
        # Use a separate valid run to isolate source-byte changes from payload tampering.
        with database(self.data) as conn:
            self.rid=self.new_run(conn)
            with patch("cliplard.long_transcription.transcribe_window",return_value=self.provider.transcript):
                self.work(conn,0)
                self.work(conn,1)
        request["record_id"]=self.rid
        self.assertTrue(report(self.data,json.dumps(request),clock=lambda:12)["simulated"])
        self.path.write_bytes(b"changed fixture bytes")
        with self.assertRaises(ValueError):
            report(self.data,json.dumps(request),clock=lambda:12)
