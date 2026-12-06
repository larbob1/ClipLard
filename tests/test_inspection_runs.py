import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from cliplard.migrations import SCHEMA_VERSION
from cliplard.campaigns import create_campaign,set_paused
from cliplard.storage import database,register_candidate
from cliplard.eligibility import record_local_permission,revoke_local_permission
from cliplard.media_tools import MediaInfo
from cliplard.resources import Resources,GIB
from cliplard.media_slots import ResourceDeferred
from cliplard.inspection_runs import inspect_registered,inspection_history


class InspectionTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root=Path(tmp.name).resolve()
        self.data=root/"db"
        self.path=root/"source.mp4"
        self.path.write_bytes(b"fixture")
        self.tool=root/"ffprobe.exe"
        self.tool.touch()
        self.sample=Resources(30*GIB,8*GIB,10)
        with database(self.data) as conn:
            self.cid=create_campaign(conn,"Alpha").id
            self.other=create_campaign(conn,"Other").id
            set_paused(conn,self.cid,False)
            register_candidate(conn,self.path)
            conn.execute("INSERT INTO campaign_candidates VALUES (?,?)",(self.cid,str(self.path)))
            record_local_permission(conn,self.cid,self.path,"private evidence",now=1)
        self.sid=hashlib.sha256((self.cid+"\0"+str(self.path)).encode()).hexdigest()

    def run_probe(self,conn,**kwargs):
        opts={"confirmed":True,"clock":lambda:10,**kwargs}
        return inspect_registered(conn,self.cid,self.sid,self.tool,opts.pop("sample",self.sample),**opts)

    def test_completed_result_persists_and_is_private(self):
        with database(self.data) as conn:
            with patch("cliplard.inspection_runs.inspect_media",return_value=MediaInfo(30,1920,1080,29.97,True)):
                r=self.run_probe(conn)["run"]
            self.assertEqual(r["state"],"completed")
            self.assertEqual(r["width"],1920)
            self.assertTrue(r["has_audio"])
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM media_slots").fetchone()[0],0)
        with database(self.data) as conn:
            h=inspection_history(conn,self.cid,self.sid)
            self.assertEqual(h["items"],[r])
            self.assertTrue(h["historical_only"])
            self.assertNotIn(str(self.path),json.dumps(h))
            self.assertNotIn("private evidence",json.dumps(h))

    def test_failure_is_sanitized(self):
        with database(self.data) as conn:
            with patch("cliplard.inspection_runs.inspect_media",side_effect=ValueError("private path")):
                r=self.run_probe(conn)["run"]
            self.assertEqual(r["state"],"failed")
            self.assertEqual(r["error_code"],"inspection_failed")
            self.assertIsNone(r["duration_seconds"])
            self.assertNotIn("private path",json.dumps(r))

    def test_revocation_during_inspection(self):
        def revoke(*args,**kwargs):
            with database(self.data) as other:
                revoke_local_permission(other,self.cid,self.path)
            return MediaInfo(30,320,180,25,False)
        with database(self.data) as conn:
            with patch("cliplard.inspection_runs.inspect_media",side_effect=revoke):
                r=self.run_probe(conn)["run"]
            self.assertEqual(r["error_code"],"source_changed")
            self.assertIsNone(r["width"])

    def test_invalid_probe_result(self):
        with database(self.data) as conn:
            with patch("cliplard.inspection_runs.inspect_media",return_value=MediaInfo(float("nan"),320,180,25,True)):
                self.assertEqual(self.run_probe(conn)["run"]["error_code"],"invalid_result")

    def test_admission_and_permission_gate(self):
        with database(self.data) as conn:
            with patch("cliplard.inspection_runs.inspect_media") as probe:
                with self.assertRaises(ResourceDeferred):
                    self.run_probe(conn,sample=Resources())
                with self.assertRaises(ValueError):
                    self.run_probe(conn,confirmed=False)
                revoke_local_permission(conn,self.cid,self.path)
                conn.commit()
                with self.assertRaises(ValueError):
                    self.run_probe(conn)
                probe.assert_not_called()
            self.assertEqual(inspection_history(conn,self.cid,self.sid)["total"],0)

    def test_scope_and_v17_upgrade(self):
        with database(self.data) as conn:
            with self.assertRaises(ValueError):
                inspection_history(conn,self.other,self.sid)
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
            conn.execute("DROP TABLE inspection_runs")
            conn.execute("DROP TABLE IF EXISTS synthetic_learning_revisions")
            conn.execute("PRAGMA user_version=17")
        with database(self.data) as conn:
            self.assertEqual(conn.execute("PRAGMA user_version").fetchone()[0],SCHEMA_VERSION)
            self.assertEqual(inspection_history(conn,self.cid,self.sid)["total"],0)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM local_permissions").fetchone()[0],1)

    def test_cli_history(self):
        from cliplard.__main__ import main
        from contextlib import redirect_stdout,redirect_stderr
        from io import StringIO
        out=StringIO()
        with redirect_stdout(out),redirect_stderr(StringIO()):
            code=main(["--data-dir",str(self.data),"media-inspection-history",self.cid,self.sid])
        self.assertEqual(code,0)
        self.assertEqual(json.loads(out.getvalue())["total"],0)

    def test_history_pagination_stable_and_scoped(self):
        with database(self.data) as conn:
            digest=hashlib.sha256(self.path.read_bytes()).hexdigest()
            for i in range(30):
                conn.execute("""INSERT INTO inspection_runs
                    (id,campaign_id,path,source_sha256,permission_sha256,started_at,finished_at,state,error_code)
                    VALUES (?,?,?,?,?,10,11,'failed','inspection_failed')""",
                    (f"{i:032x}",self.cid,str(self.path),digest,"a"*64))
            conn.commit()
            first=inspection_history(conn,self.cid,self.sid)
            second=inspection_history(conn,self.cid,self.sid,page=99)
            self.assertEqual(first["total"],30)
            self.assertEqual(len(first["items"]),25)
            self.assertEqual(second["page"],1)
            self.assertEqual(len(second["items"]),5)
            self.assertEqual([r["id"] for r in first["items"]+second["items"]],
                             [f"{i:032x}" for i in range(30)])
            for page in (-1,True,40001):
                with self.assertRaises(ValueError):
                    inspection_history(conn,self.cid,self.sid,page=page)

    def test_history_remains_read_only_after_revocation_and_missing_file(self):
        with database(self.data) as conn:
            with patch("cliplard.inspection_runs.inspect_media",return_value=MediaInfo(30,320,180,None,False)):
                run=self.run_probe(conn)["run"]
            revoke_local_permission(conn,self.cid,self.path)
            conn.commit()
            self.path.unlink()
            with patch("cliplard.inspection_runs.inspect_media") as probe:
                h=inspection_history(conn,self.cid,self.sid)
                probe.assert_not_called()
            self.assertEqual(h["items"],[run])
            self.assertIsNone(h["items"][0]["frame_rate"])
            self.assertFalse(h["items"][0]["has_audio"])
            self.assertTrue(h["historical_only"])
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM media_slots").fetchone()[0],0)

    def test_interrupted_record_is_not_recovered_by_listing(self):
        with database(self.data) as conn:
            conn.execute("""INSERT INTO inspection_runs
                (id,campaign_id,path,source_sha256,permission_sha256,started_at,state)
                VALUES (?,?,?,?,?,10,'running')""",
                ("a"*32,self.cid,str(self.path),"b"*64,"c"*64))
            conn.commit()
            result=inspection_history(conn,self.cid,self.sid)["items"][0]
            self.assertEqual(result["state"],"running")
            self.assertIsNone(result["finished_at"])
            self.assertIsNone(result["duration_seconds"])
            self.assertEqual(conn.execute("SELECT state FROM inspection_runs").fetchone()[0],"running")

    def test_state_totals_cover_all_pages_without_probe_or_recovery(self):
        with database(self.data) as conn:
            with patch("cliplard.inspection_runs.inspect_media",return_value=MediaInfo(30,320,180,25,True)):
                self.run_probe(conn)
            for i in range(26):
                conn.execute("""INSERT INTO inspection_runs
                    (id,campaign_id,path,source_sha256,permission_sha256,started_at,finished_at,state,error_code)
                    VALUES (?,?,?,?,?,10,11,'failed','inspection_failed')""",
                    (f"{i:032x}",self.cid,str(self.path),"b"*64,"c"*64))
            conn.execute("""INSERT INTO inspection_runs
                (id,campaign_id,path,source_sha256,permission_sha256,started_at,state)
                VALUES (?,?,?,?,?,12,'running')""",("f"*32,self.cid,str(self.path),"b"*64,"c"*64))
            conn.commit()
            changes=conn.total_changes
            with patch("cliplard.inspection_runs.inspect_media",side_effect=AssertionError("no probe")):
                for page in (0,1):
                    result=inspection_history(conn,self.cid,self.sid,page=page)
                    self.assertEqual(result["state_counts"],{"running":1,"completed":1,"failed":26})
                    self.assertEqual(result["total"],28)
            self.assertEqual(conn.total_changes,changes)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM media_slots").fetchone()[0],0)
