import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from cliplard.migrations import SCHEMA_VERSION
from cliplard.campaigns import create_campaign,set_paused
from cliplard.clip_candidates import generate_candidates,review_candidate,_row
from cliplard.crop_generation import enqueue,work,list_tasks,change_task
from cliplard.eligibility import record_local_permission,revoke_local_permission
from cliplard.media_slots import list_slots,clear_stopped_slot,ResourceDeferred
from cliplard.resources import Resources,GIB
from cliplard.storage import database,register_candidate
from cliplard.subject_detector import LocalCascade
from cliplard.transcription import Transcript,Segment


class CropGenerationTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root=Path(tmp.name).resolve()
        self.data=root/"db"
        self.source=root/"source.mp4"
        self.source.write_bytes(b"synthetic")
        self.model=root/"model.xml"
        self.model.write_bytes(b"synthetic asset")
        self.digest=hashlib.sha256(self.model.read_bytes()).hexdigest()
        self.good=Resources(30*GIB,8*GIB,10)
        self.clock=lambda:20
        with database(self.data) as conn:
            self.cid=create_campaign(conn,"Crop").id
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

    def queue(self,conn):
        return enqueue(conn,self.cid,self.candidate,model_sha256=self.digest,clock=self.clock)

    def plan(self,conn):
        r=_row(conn,self.cid,self.candidate)
        return {"candidate_id":self.candidate,"source_sha256":r["source_sha256"],
                "transcript_sha256":r["transcript_sha256"],"reviewed_at":r["reviewed_at"],
                "method":"cascade-crop-preview-v1","model_sha256":self.digest,
                "interval_ms":2000,"source_width":1920,"source_height":1080,
                "duration_ms":4000,"sample_count":2,"samples_with_subject":0,
                "points":[{"time_ms":t,"x":662,"y":12,"width":594,"height":1056}
                          for t in (0,2000)]}

    def run_work(self,conn,task):
        return work(conn,self.cid,task["id"],self.good,None,None,self.model,clock=self.clock)

    def test_persistent_dedup_and_atomic_plan_completion(self):
        with database(self.data) as conn:
            task=self.queue(conn)
            self.assertEqual(self.queue(conn),task)
        with database(self.data) as conn:
            with patch("cliplard.crop_generation.preview_crop",return_value=self.plan(conn)) as preview:
                done=self.run_work(conn,task)
                self.assertEqual(preview.call_args.args[5].expected_sha256,self.digest)
            self.assertEqual(done["state"],"completed")
            self.assertEqual(done["attempts"],1)
            self.assertEqual(self.queue(conn),done)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM crop_plans").fetchone()[0],1)
            self.assertEqual(list_slots(conn),[])

    def test_invalid_model_result_fails_without_persisting(self):
        with database(self.data) as conn:
            task=self.queue(conn)
            plan=self.plan(conn)
            plan["model_sha256"]="a"*64
            with patch("cliplard.crop_generation.preview_crop",return_value=plan):
                self.assertEqual(self.run_work(conn,task)["state"],"failed")
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM crop_plans").fetchone()[0],0)
            self.assertEqual(list_slots(conn),[])
            self.assertEqual(change_task(conn,self.cid,task["id"],"retry")["state"],"queued")

    def test_interrupted_worker_retains_slot_until_confirmed_recovery(self):
        with database(self.data) as conn:
            task=self.queue(conn)
            with patch("cliplard.crop_generation.preview_crop",side_effect=KeyboardInterrupt):
                with self.assertRaises(KeyboardInterrupt):
                    self.run_work(conn,task)
            self.assertEqual(list_tasks(conn,self.cid)[0]["state"],"running")
            slot=list_slots(conn)[0]["id"]
            with self.assertRaises(ValueError):
                clear_stopped_slot(conn,slot,confirmed=True)
            with self.assertRaises(ValueError):
                change_task(conn,self.cid,task["id"],"recover-stopped")
            self.assertEqual(change_task(conn,self.cid,task["id"],"recover-stopped",
                                         confirmed=True)["state"],"failed")
            self.assertEqual(list_slots(conn),[])

    def test_resource_denial_and_revocation_prevent_work(self):
        with database(self.data) as conn:
            task=self.queue(conn)
            with patch("cliplard.crop_generation.preview_crop") as preview:
                with self.assertRaises(ResourceDeferred):
                    work(conn,self.cid,task["id"],Resources(),None,None,self.model,clock=self.clock)
                revoke_local_permission(conn,self.cid,self.source)
                conn.commit()
                with self.assertRaises(ValueError):
                    self.run_work(conn,task)
                preview.assert_not_called()
            self.assertEqual(list_tasks(conn,self.cid)[0]["state"],"queued")
            self.assertEqual(list_slots(conn),[])

    def test_changed_model_bytes_rejected_before_detector_init(self):
        detector=LocalCascade(self.model,expected_sha256=self.digest)
        self.model.write_bytes(b"changed")
        with patch.dict("sys.modules",{"cv2":None,"numpy":None}):
            with self.assertRaises(ValueError) as caught:
                detector.detect(bytes(32*32),32,32)
        self.assertEqual(str(caught.exception.__cause__),"Cascade asset changed")
        self.assertIsNone(detector.model_sha256)

    def test_plan_and_completion_rollback_together(self):
        with database(self.data) as conn:
            task=self.queue(conn)
            from cliplard.crop_generation import _finish
            def fail_completion(*args,**kwargs):
                if args[4]=="completed":
                    raise ValueError("synthetic journal failure")
                return _finish(*args,**kwargs)
            with patch("cliplard.crop_generation.preview_crop",return_value=self.plan(conn)), \
                 patch("cliplard.crop_generation._finish",side_effect=fail_completion):
                self.assertEqual(self.run_work(conn,task)["state"],"failed")
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM crop_plans").fetchone()[0],0)
            self.assertEqual(list_slots(conn),[])

    def test_v21_upgrade_and_cancel(self):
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
            conn.execute("DROP TABLE IF EXISTS synthetic_learning_revisions")
            conn.execute("PRAGMA user_version=21")
        with database(self.data) as conn:
            self.assertEqual(conn.execute("PRAGMA user_version").fetchone()[0],SCHEMA_VERSION)
            task=self.queue(conn)
            self.assertEqual(change_task(conn,self.cid,task["id"],"cancel")["state"],"cancelled")
            self.assertNotEqual(self.queue(conn)["id"],task["id"])

    def enable_automatic(self,conn):
        from cliplard.campaigns import update_campaign
        from cliplard.crop_generation import configure
        update_campaign(conn,self.cid,automation_mode="semi_automatic")
        set_paused(conn,self.cid,False)
        conn.commit()
        configure(conn,self.cid,enabled=True,model_sha256=self.digest)

    def test_automatic_policy_disabled_by_default_and_requires_approval(self):
        from cliplard.crop_generation import policy,configure,tick
        with database(self.data) as conn:
            self.assertFalse(policy(conn,self.cid)["enabled"])
            with self.assertRaises(ResourceDeferred):
                tick(conn,self.cid,self.good,clock=self.clock)
            with self.assertRaises(ValueError):
                configure(conn,self.cid,enabled=True)
            configure(conn,self.cid,enabled=True,model_sha256=self.digest)
            with self.assertRaises(ResourceDeferred):
                tick(conn,self.cid,self.good,clock=self.clock)
            self.enable_automatic(conn)
            review_candidate(conn,self.cid,self.candidate,"rejected",clock=lambda:14)
            conn.commit()
            self.assertIsNone(tick(conn,self.cid,self.good,clock=self.clock)["task"])

    def test_automatic_queue_and_explicit_failure_recovery(self):
        from cliplard.crop_generation import tick,next_automatic_task
        with database(self.data) as conn:
            self.enable_automatic(conn)
            task=tick(conn,self.cid,self.good,clock=self.clock)["task"]
            self.assertIsNone(tick(conn,self.cid,self.good,clock=self.clock)["task"])
            self.assertEqual(next_automatic_task(conn,self.cid),task["id"])
            with patch("cliplard.crop_generation.preview_crop",side_effect=ValueError("fixture")):
                self.assertEqual(self.run_work(conn,task)["state"],"failed")
            self.assertIsNone(tick(conn,self.cid,self.good,clock=self.clock)["task"])
            self.assertEqual(len(list_tasks(conn,self.cid)),1)
            change_task(conn,self.cid,task["id"],"retry")
            self.assertEqual(next_automatic_task(conn,self.cid),task["id"])

    def test_automatic_policy_changes_fence_crop_worker(self):
        from cliplard.crop_generation import configure,tick,next_automatic_task
        with database(self.data) as conn:
            self.enable_automatic(conn)
            task=tick(conn,self.cid,self.good,clock=self.clock)["task"]
            configure(conn,self.cid,enabled=False)
            with self.assertRaises(ResourceDeferred):
                self.run_work(conn,task)
            configure(conn,self.cid,enabled=True,model_sha256="b"*64)
            self.assertIsNone(next_automatic_task(conn,self.cid))
            with self.assertRaises(ResourceDeferred):
                self.run_work(conn,task)
            configure(conn,self.cid,enabled=True,model_sha256=self.digest)
            plan=self.plan(conn)
            def disable(*args,**kwargs):
                configure(conn,self.cid,enabled=False)
                return plan
            with patch("cliplard.crop_generation.preview_crop",side_effect=disable):
                self.assertEqual(self.run_work(conn,task)["state"],"failed")
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM crop_plans").fetchone()[0],0)
            self.assertEqual(list_slots(conn),[])

    def test_unified_crop_worker_then_dynamic_render_queue(self):
        from cliplard.automation import tick as advance
        from cliplard.crop_generation import configure
        from cliplard.render_workflow import configure as render_configure
        from cliplard.render_profiles import DYNAMIC
        from cliplard.media_tasks import request,next_task,claim_task
        with database(self.data) as conn:
            self.enable_automatic(conn)
            render_configure(conn,self.cid,enabled=True,folder=self.source.parent,
                             profile=DYNAMIC,use_existing_crop_plan=True)
            with patch("cliplard.crop_generation.preview_crop",return_value=self.plan(conn)):
                first=advance(conn,self.cid,lambda dest:self.good,work="crop",
                              ffmpeg=self.model,ffprobe=self.model,cascade=self.model,clock=self.clock)
            self.assertEqual(first["worker"]["state"],"completed")
            self.assertEqual(first["progress"]["crop_tasks"]["completed"],1)
            self.assertEqual(first["progress"]["media_tasks"]["render"]["queued"],0)
            second=advance(conn,self.cid,lambda dest:self.good,clock=self.clock)
            self.assertEqual(second["stages"]["render"]["state"],"advanced")
            task=second["stages"]["render"]["result"]
            data=request(conn,task["id"])
            self.assertEqual(data["crop_plan_id"],first["worker"]["result_id"])
            configure(conn,self.cid,enabled=True,model_sha256="b"*64)
            self.assertIsNone(next_task(conn,kind="render"))
            with self.assertRaises(ResourceDeferred):
                claim_task(conn,task["id"],self.good,clock=self.clock)

    def test_cli_policy_and_task_history(self):
        from cliplard.__main__ import main
        import io
        from contextlib import redirect_stdout
        prefix=["--data-dir",str(self.data)]
        with redirect_stdout(io.StringIO()) as out:
            self.assertEqual(main(prefix+["crop-workflow-configure",self.cid,"enabled",
                             "--model-sha256",self.digest]),0)
            self.assertTrue(json.loads(out.getvalue())["enabled"])
        with redirect_stdout(io.StringIO()) as out:
            self.assertEqual(main(prefix+["crop-tasks-list",self.cid]),0)
            self.assertEqual(json.loads(out.getvalue()),{"tasks":[]})

    def test_crop_selection_validates_rows_and_ambiguous_automatic_hints(self):
        from cliplard.crop_generation import tick,next_automatic_task
        from cliplard.crop_plans import _payload,_digest
        with database(self.data) as conn:
            self.enable_automatic(conn)
            task=tick(conn,self.cid,self.good,clock=self.clock)["task"]
            tid=task["id"]
            original=conn.execute("SELECT request_json FROM crop_generation_tasks WHERE id=?",(tid,)).fetchone()[0]
            for raw,expected in (
                    ("{",None),("[]",None),
                    (_payload({**json.loads(original),"automatic":1}),None),
                    (_payload({**json.loads(original),"automatic":False}),None),
                    ('{"automatic":false,'+original[1:],tid),
                    ('{"automatic":true,'+_payload({**json.loads(original),"automatic":False})[1:],None),
                    (original,tid)):
                conn.execute("UPDATE crop_generation_tasks SET request_json=?,request_sha256=? WHERE id=?",
                             (raw,_digest(raw),tid))
                conn.commit()
                statements=[]
                before=conn.total_changes
                conn.set_trace_callback(statements.append)
                try:
                    self.assertEqual(next_automatic_task(conn,self.cid),expected)
                finally:
                    conn.set_trace_callback(None)
                self.assertFalse(any(s.startswith("SELECT * FROM crop_generation_tasks WHERE campaign_id=")
                                     and " AND id=" in s for s in statements))
                self.assertEqual(conn.total_changes,before)
                self.assertEqual(list_slots(conn),[])
            conn.execute("UPDATE crop_generation_tasks SET attempts=3 WHERE id=?",(tid,))
            conn.commit()
            self.assertIsNone(next_automatic_task(conn,self.cid))

    def test_crop_selector_requires_current_approval_even_for_matching_request(self):
        from cliplard.crop_generation import tick,next_automatic_task
        from cliplard.crop_plans import _payload,_digest
        with database(self.data) as conn:
            self.enable_automatic(conn)
            task=tick(conn,self.cid,self.good,clock=self.clock)["task"]
            identifier=task["id"]
            original=json.loads(conn.execute("SELECT request_json FROM crop_generation_tasks WHERE id=?",
                                             (identifier,)).fetchone()[0])
            self.assertEqual(next_automatic_task(conn,self.cid),identifier)
            review_candidate(conn,self.cid,self.candidate,"rejected",clock=lambda:21)
            conn.commit()
            self.assertIsNone(next_automatic_task(conn,self.cid))
            # A digest is integrity evidence, not approval. Even an internally
            # consistent request copied from a rejected row is not selectable.
            raw=_payload({**original,"candidate":_row(conn,self.cid,self.candidate)})
            conn.execute("UPDATE crop_generation_tasks SET request_json=?,request_sha256=? WHERE id=?",
                         (raw,_digest(raw),identifier))
            conn.commit()
            before=conn.total_changes
            self.assertIsNone(next_automatic_task(conn,self.cid))
            self.assertEqual(conn.total_changes,before)
            self.assertEqual(list_slots(conn),[])
            self.assertEqual(conn.execute("SELECT attempts FROM crop_generation_tasks WHERE id=?",
                                         (identifier,)).fetchone()[0],0)
