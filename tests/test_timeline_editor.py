import json
from pathlib import Path
import tempfile
import unittest

from cliplard.migrations import SCHEMA_VERSION
from cliplard.campaigns import create_campaign,set_paused
from cliplard.clip_candidates import generate_candidates,review_candidate,_row
from cliplard.crop_plans import _payload,_digest
from cliplard.eligibility import record_local_permission,revoke_local_permission
from cliplard.storage import database,register_candidate
from cliplard.timeline_editor import open_editor,save_edit,history
from cliplard.transcription import Transcript,Segment


class TimelineTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root=Path(tmp.name).resolve()
        self.data=root/"db"
        self.source=root/"source.mp4"
        self.source.write_bytes(b"synthetic")
        self.clock=lambda:20
        with database(self.data) as conn:
            self.cid=create_campaign(conn,"Timeline").id
            set_paused(conn,self.cid,False)
            register_candidate(conn,self.source)
            conn.execute("INSERT INTO campaign_candidates VALUES (?,?)",(self.cid,str(self.source)))
            record_local_permission(conn,self.cid,self.source,"Synthetic",now=10)
            sha=conn.execute("SELECT sha256 FROM local_permissions").fetchone()[0]
            t=Transcript("en",6000,(Segment(1000,5000,"Example."),))
            conn.execute("INSERT INTO transcripts VALUES (?,?,?,?,?,?,?,?,?,?)",
                ("t",self.cid,str(self.source),sha,"fixture-test","test",0,6000,11,json.dumps(t.to_dict())))
        with database(self.data) as conn:
            self.candidate=generate_candidates(conn,self.cid,"t",clock=lambda:12,
                min_ms=1000,max_ms=6000,target_ms=4000)[0]["id"]
        with database(self.data) as conn:
            review_candidate(conn,self.cid,self.candidate,"approved",clock=lambda:13)

    def open(self,conn):
        return open_editor(conn,self.cid,self.candidate,clock=self.clock)

    def save(self,conn,session,decision):
        return save_edit(conn,self.cid,self.candidate,decision,
                         expected_revision=session["revision"],
                         expected_base_sha256=session["base_sha256"],clock=self.clock)

    def crop(self,conn):
        row=_row(conn,self.cid,self.candidate)
        plan={"candidate_id":self.candidate,"source_sha256":row["source_sha256"],
              "transcript_sha256":row["transcript_sha256"],"reviewed_at":row["reviewed_at"],
              "method":"cascade-crop-preview-v1","model_sha256":"a"*64,
              "interval_ms":2000,"source_width":1920,"source_height":1080,
              "duration_ms":4000,"sample_count":2,"samples_with_subject":2,
              "points":[{"time_ms":t,"x":662,"y":12,"width":594,"height":1056} for t in (0,2000)]}
        raw=_payload(plan)
        digest=_digest(raw)
        conn.execute("INSERT INTO crop_plans VALUES (?,?,?,?,?)",
                     ("plan",self.candidate,digest,raw,15))
        conn.commit()
        return digest

    def test_non_destructive_revision_history_and_reopen(self):
        with database(self.data) as conn:
            before=_row(conn,self.cid,self.candidate)
            session=self.open(conn)
            self.assertEqual(session["status"],"new")
            first=self.save(conn,session,{**session["decision"],"start_ms":1500})
            second=self.save(conn,first,{**first["decision"],"end_ms":4000})
            self.assertEqual(second["revision"],2)
            self.assertEqual(self.open(conn),second)
            self.assertEqual([r["revision"] for r in history(conn,self.cid,self.candidate)],[2,1])
            self.assertEqual(_row(conn,self.cid,self.candidate),before)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM rendered_clips").fetchone()[0],0)
        self.assertEqual(self.source.read_bytes(),b"synthetic")
        with database(self.data) as conn:
            self.assertEqual(self.open(conn),second)

    def test_stale_concurrent_save_rejected(self):
        with database(self.data) as conn:
            session=self.open(conn)
        with database(self.data) as conn:
            first=self.save(conn,session,session["decision"])
        with database(self.data) as conn:
            with self.assertRaisesRegex(ValueError,"refresh"):
                self.save(conn,session,session["decision"])
            self.assertEqual(self.open(conn),first)

    def test_trim_bounds_and_types(self):
        with database(self.data) as conn:
            s=self.open(conn)
            for changes in ({"start_ms":999},{"end_ms":5001},{"start_ms":4500},
                            {"start_ms":True},{"start_ms":1000.0},{"keyframes":[{"time_ms":0,"x":0,"y":0}]}):
                with self.subTest(changes=changes),self.assertRaises(ValueError):
                    self.save(conn,s,{**s["decision"],**changes})
            self.assertEqual(history(conn,self.cid,self.candidate),[])

    def test_crop_keyframe_bounds_and_order(self):
        with database(self.data) as conn:
            digest=self.crop(conn)
            s=self.open(conn)
            frames=[{"time_ms":0,"x":0,"y":0},{"time_ms":2999,"x":1326,"y":24}]
            valid={**s["decision"],"start_ms":2000,"crop_plan_id":"plan",
                   "crop_plan_sha256":digest,"keyframes":frames}
            for bad in ([{"time_ms":1,"x":0,"y":0}],
                        [{"time_ms":0,"x":1,"y":0}],
                        [{"time_ms":0,"x":1328,"y":0}],
                        [{"time_ms":0,"x":0,"y":26}],
                        frames+[{"time_ms":3000,"x":0,"y":0}],
                        frames+[{"time_ms":2999,"x":0,"y":0}]):
                with self.assertRaises(ValueError):
                    self.save(conn,s,{**valid,"keyframes":bad})
            self.assertEqual(self.save(conn,s,valid)["decision"],valid)

    def test_crop_plan_tampering_marks_draft_stale(self):
        with database(self.data) as conn:
            digest=self.crop(conn)
            s=self.open(conn)
            decision={**s["decision"],"crop_plan_id":"plan","crop_plan_sha256":digest,
                      "keyframes":[{"time_ms":0,"x":0,"y":0}]}
            first=self.save(conn,s,decision)
            conn.execute("UPDATE crop_plans SET payload_json='{}'")
            conn.commit()
            self.assertEqual(self.open(conn)["status"],"stale")
            with self.assertRaises(ValueError):
                self.save(conn,first,decision)

    def test_review_and_permission_changes_fence_edits(self):
        with database(self.data) as conn:
            s=self.open(conn)
            first=self.save(conn,s,s["decision"])
            review_candidate(conn,self.cid,self.candidate,"approved",clock=lambda:21)
            conn.commit()
            self.clock=lambda:22
            self.assertEqual(self.open(conn)["status"],"stale")
            with self.assertRaises(ValueError):
                self.save(conn,first,first["decision"])
            revoke_local_permission(conn,self.cid,self.source)
            conn.commit()
            with self.assertRaises(ValueError):
                self.open(conn)

    def test_tampered_revision_and_campaign_scope(self):
        with database(self.data) as conn:
            s=self.open(conn)
            self.save(conn,s,s["decision"])
            other=create_campaign(conn,"Other").id
            conn.execute("UPDATE timeline_revisions SET payload_json='{}'")
            conn.commit()
            with self.assertRaises(ValueError):
                self.open(conn)
            with self.assertRaises(ValueError):
                history(conn,other,self.candidate)

    def test_schema23_upgrade(self):
        with database(self.data) as conn:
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
            conn.execute("DROP TABLE IF EXISTS synthetic_learning_revisions")
            conn.execute("PRAGMA user_version=23")
        with database(self.data) as conn:
            self.assertEqual(conn.execute("PRAGMA user_version").fetchone()[0],SCHEMA_VERSION)
            self.assertEqual(self.open(conn)["revision"],0)

    def preflight(self,conn,session,profile="source-h264-aac-v1",**options):
        from cliplard.timeline_preflight import preview
        return preview(conn,self.cid,self.candidate,**{
            "revision":session["revision"],"revision_sha256":session["revision_sha256"],
            "profile":profile,"clock":self.clock,**options})

    def test_preflight_binds_trim_and_profile_without_rendering(self):
        from unittest.mock import patch
        with database(self.data) as conn:
            session=self.open(conn)
            saved=self.save(conn,session,{**session["decision"],"start_ms":1500,"end_ms":4500})
            before=conn.total_changes
            with patch("subprocess.Popen",side_effect=AssertionError("no native execution")):
                result=self.preflight(conn,saved)
                self.assertEqual(result,self.preflight(conn,saved))
                alternate=self.preflight(conn,saved,"vertical-pad-h264-aac-v1")
            self.assertEqual(result["duration_ms"],3000)
            self.assertEqual((result["start_ms"],result["end_ms"]),(1500,4500))
            self.assertNotEqual(result["review_sha256"],alternate["review_sha256"])
            self.assertTrue(result["source_bytes_checked"])
            self.assertFalse(result["launch_authorized"])
            self.assertFalse(result["publishing_enabled"])
            self.assertEqual(conn.total_changes,before)
            for table in ("rendered_clips","media_tasks","media_slots"):
                self.assertEqual(conn.execute("SELECT COUNT(*) FROM "+table).fetchone()[0],0)

    def test_preflight_crop_and_profile_compatibility(self):
        with database(self.data) as conn:
            digest=self.crop(conn)
            session=self.open(conn)
            saved=self.save(conn,session,{**session["decision"],"start_ms":2000,
                "crop_plan_id":"plan","crop_plan_sha256":digest,
                "keyframes":[{"time_ms":0,"x":0,"y":0},{"time_ms":2999,"x":1326,"y":24}]})
            with self.assertRaises(ValueError):
                self.preflight(conn,saved)
            result=self.preflight(conn,saved,"vertical-subject-outline-h264-aac-v1")
            self.assertEqual(result["crop"]["time_basis"],"trim_relative_ms")
            self.assertEqual(result["crop"]["width"],594)
            self.assertIn("manual_keyframe_render_semantics_unverified",result["blockers"])
            self.assertIn("trim_relative_caption_compatibility_unverified",result["blockers"])
            conn.execute("UPDATE crop_plans SET payload_json='{}'")
            conn.commit()
            with self.assertRaises(ValueError):
                self.preflight(conn,saved,"vertical-subject-outline-h264-aac-v1")

    def test_preflight_stale_revision_permission_and_scope(self):
        from cliplard.timeline_preflight import preview
        with database(self.data) as conn:
            session=self.open(conn)
            first=self.save(conn,session,session["decision"])
            second=self.save(conn,first,{**first["decision"],"start_ms":2000})
            with self.assertRaises(ValueError):
                self.preflight(conn,first)
            with self.assertRaises(ValueError):
                self.preflight(conn,second,revision_sha256="a"*64)
            other=create_campaign(conn,"Other").id
            conn.commit()
            with self.assertRaises(ValueError):
                preview(conn,other,self.candidate,revision=second["revision"],
                        revision_sha256=second["revision_sha256"],profile="source-h264-aac-v1",clock=self.clock)
            revoke_local_permission(conn,self.cid,self.source)
            conn.commit()
            with self.assertRaises(ValueError):
                self.preflight(conn,second)

    def test_preflight_cli_does_not_initialize_or_mutate(self):
        from cliplard.__main__ import main
        from contextlib import redirect_stdout,redirect_stderr
        from io import StringIO
        with database(self.data) as conn:
            session=self.open(conn)
            saved=self.save(conn,session,session["decision"])
        missing=self.data.parent/"absent"
        args=["timeline-render-preflight",self.cid,self.candidate,"--revision",str(saved["revision"]),
              "--revision-sha256",saved["revision_sha256"],"--profile","source-h264-aac-v1"]
        with redirect_stdout(StringIO()),redirect_stderr(StringIO()):
            self.assertEqual(main(["--data-dir",str(missing),*args]),1)
        self.assertFalse(missing.exists())
        before=(self.data/"cliplard.sqlite3").read_bytes()
        with redirect_stdout(StringIO()) as out,redirect_stderr(StringIO()):
            self.assertEqual(main(["--data-dir",str(self.data),*args]),0)
        result=json.loads(out.getvalue())
        self.assertFalse(result["rendering_enabled"])
        self.assertEqual((self.data/"cliplard.sqlite3").read_bytes(),before)

    def test_desktop_clip_review_exact_timeline_and_stale(self):
        from cliplard.desktop_clip_review import report
        with database(self.data) as conn:
            current=self.open(conn)
            saved=self.save(conn,current,current["decision"])
        path=self.data/"cliplard.sqlite3"
        before=path.read_bytes()
        req={"mode":"timeline","campaign_id":self.cid,"target_id":self.candidate,
             "options":{"revision":saved["revision"],"revision_sha256":saved["revision_sha256"],"profile":"source-h264-aac-v1"}}
        result=report(self.data,json.dumps(req),clock=self.clock)
        self.assertEqual(result["selection"],req)
        self.assertEqual(result["summary"]["duration_ms"],4000)
        self.assertFalse(result["launch_authorized"])
        self.assertEqual(path.read_bytes(),before)
        req["options"]["revision_sha256"]="a"*64
        with self.assertRaises(ValueError):
            report(self.data,json.dumps(req),clock=self.clock)
