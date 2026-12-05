import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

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
            conn.execute("DROP TABLE crop_generation_tasks")
            conn.execute("PRAGMA user_version=21")
        with database(self.data) as conn:
            self.assertEqual(conn.execute("PRAGMA user_version").fetchone()[0],22)
            task=self.queue(conn)
            self.assertEqual(change_task(conn,self.cid,task["id"],"cancel")["state"],"cancelled")
            self.assertNotEqual(self.queue(conn)["id"],task["id"])
