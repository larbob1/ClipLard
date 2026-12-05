import hashlib
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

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
            conn.execute("DROP TABLE campaign_model_preferences")
            conn.execute("DROP TABLE local_models")
            conn.execute("DROP TABLE long_transcription_windows")
            conn.execute("DROP TABLE long_transcription_runs")
            conn.execute("PRAGMA user_version=18")
        with database(self.data) as conn:
            self.assertEqual(conn.execute("PRAGMA user_version").fetchone()[0],20)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM local_permissions").fetchone()[0],1)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM long_transcription_runs").fetchone()[0],0)
