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
