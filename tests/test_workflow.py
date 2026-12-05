import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from cliplard.storage import database,register_candidate
from cliplard.campaigns import create_campaign,set_paused,update_campaign
from cliplard.eligibility import record_local_permission,revoke_local_permission
from cliplard.media_tasks import enqueue_transcribe
from cliplard.media_slots import list_slots,ResourceDeferred
from cliplard.resources import Resources,GIB
from cliplard.transcription import Transcript,Segment
from cliplard.workflow import policy,set_policy,tick,list_runs


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root=Path(tmp.name).resolve()
        self.data=root/"db"
        self.source=root/"source.mp4"
        self.source.write_bytes(b"synthetic")
        self.good=Resources(30*GIB,8*GIB,10)
        with database(self.data) as conn:
            self.campaign=create_campaign(conn,"Workflow").id
            set_paused(conn,self.campaign,False)
            register_candidate(conn,self.source)
            conn.execute("INSERT INTO campaign_candidates VALUES (?,?)",(self.campaign,str(self.source)))
            record_local_permission(conn,self.campaign,self.source,"Synthetic",now=10)

    def enable(self,conn):
        update_campaign(conn,self.campaign,automation_mode="semi_automatic")
        set_paused(conn,self.campaign,False)
        conn.commit()
        set_policy(conn,self.campaign,enabled=True,min_ms=1000,target_ms=4000,max_ms=10000)

    def completed(self,conn,*,empty=False,simulated=0,seconds=60,identifier="transcript"):
        task=enqueue_transcribe(conn,self.campaign,self.source,seconds=seconds,clock=lambda:11)
        digest=conn.execute("SELECT sha256 FROM local_permissions").fetchone()[0]
        transcript=Transcript("en",6000,() if empty else (Segment(1000,5000,"Synthetic example."),))
        conn.execute("INSERT INTO transcripts VALUES (?,?,?,?,?,?,?,?,?,?)",
            (identifier,self.campaign,str(self.source),digest,"test-provider","test",simulated,6000,12,
             json.dumps(transcript.to_dict())))
        conn.execute("UPDATE media_tasks SET state='completed',result_id=? WHERE id=?",(identifier,task["id"]))
        conn.commit()
        return task["id"]

    def run_tick(self,conn):
        return tick(conn,self.campaign,self.good,clock=lambda:14)

    def test_defaults_manual_and_pause_gate(self):
        with database(self.data) as conn:
            self.assertFalse(policy(conn,self.campaign)["enabled"])
            self.completed(conn)
            with self.assertRaises(ResourceDeferred):
                self.run_tick(conn)
            set_policy(conn,self.campaign,enabled=True)
            with self.assertRaises(ResourceDeferred):
                self.run_tick(conn)
            self.enable(conn)
            set_paused(conn,self.campaign,True)
            conn.commit()
            with self.assertRaises(ResourceDeferred):
                self.run_tick(conn)
            self.assertEqual(list_runs(conn,self.campaign),[])

    def test_atomic_stage_completion_and_idempotence(self):
        with database(self.data) as conn:
            self.enable(conn)
            task=self.completed(conn)
            result=self.run_tick(conn)
            self.assertEqual(result["run"]["task_id"],task)
            self.assertEqual(result["run"]["candidate_count"],1)
            self.assertEqual(conn.execute("SELECT state FROM clip_candidates").fetchone()[0],"pending")
            self.assertEqual(list_slots(conn),[])
        with database(self.data) as conn:
            self.assertIsNone(self.run_tick(conn)["run"])
            self.assertEqual(len(list_runs(conn,self.campaign)),1)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM clip_candidates").fetchone()[0],1)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM media_tasks WHERE kind='render'").fetchone()[0],0)

    def test_empty_result_is_journaled(self):
        with database(self.data) as conn:
            self.enable(conn)
            self.completed(conn,empty=True)
            self.assertEqual(self.run_tick(conn)["run"]["candidate_count"],0)
            self.assertIsNone(self.run_tick(conn)["run"])
            self.assertEqual(len(list_runs(conn,self.campaign)),1)

    def test_simulated_and_revoked_inputs_blocked(self):
        with database(self.data) as conn:
            self.enable(conn)
            self.completed(conn,simulated=1)
            self.completed(conn,seconds=120,identifier="real")
            revoke_local_permission(conn,self.campaign,self.source)
            conn.commit()
            result=self.run_tick(conn)
            self.assertEqual(result["blocked"],2)
            self.assertEqual(list_runs(conn,self.campaign),[])
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM clip_candidates").fetchone()[0],0)

    def test_blocked_task_does_not_prevent_later_valid_task(self):
        with database(self.data) as conn:
            self.enable(conn)
            bad=self.completed(conn,simulated=1)
            good=self.completed(conn,seconds=120,identifier="valid")
            conn.execute("UPDATE media_tasks SET priority=100 WHERE id=?",(bad,))
            conn.commit()
            result=self.run_tick(conn)
            self.assertEqual(result["blocked"],1)
            self.assertEqual(result["run"]["task_id"],good)

    def test_resource_denial_and_stage_failure_are_retryable(self):
        with database(self.data) as conn:
            self.enable(conn)
            self.completed(conn)
            with self.assertRaises(ResourceDeferred):
                tick(conn,self.campaign,Resources(),clock=lambda:14)
            from cliplard.clip_candidates import generate_candidates
            def fail(*args,**kwargs):
                generate_candidates(*args,**kwargs)
                raise ValueError("synthetic failure")
            with patch("cliplard.workflow.generate_candidates",side_effect=fail):
                self.assertEqual(self.run_tick(conn)["blocked"],1)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM clip_candidates").fetchone()[0],0)
            self.assertEqual(list_slots(conn),[])
            self.assertEqual(self.run_tick(conn)["run"]["candidate_count"],1)

    def test_invalid_settings_and_campaign_isolation(self):
        with database(self.data) as conn:
            self.enable(conn)
            with self.assertRaises(ValueError):
                set_policy(conn,self.campaign,enabled=True,min_ms=10000,target_ms=5000)
            other=create_campaign(conn,"Other").id
            conn.commit()
            self.assertFalse(policy(conn,other)["enabled"])
            self.assertEqual(list_runs(conn,other),[])


    def approved_candidate(self,conn):
        from cliplard.clip_candidates import review_candidate
        self.enable(conn)
        self.completed(conn)
        identifier=self.run_tick(conn)["run"]["candidate_ids"][0]
        review_candidate(conn,self.campaign,identifier,"approved",clock=lambda:15)
        conn.commit()
        return identifier

    def test_render_workflow_opt_in_and_review_gate(self):
        from cliplard.render_workflow import configure,tick as schedule,policy as render_policy
        with database(self.data) as conn:
            self.enable(conn)
            self.completed(conn)
            self.run_tick(conn)
            self.assertFalse(render_policy(conn,self.campaign)["enabled"])
            with self.assertRaises(ResourceDeferred):
                schedule(conn,self.campaign,self.good,clock=lambda:15)
            configure(conn,self.campaign,enabled=True,folder=self.source.parent)
            self.assertIsNone(schedule(conn,self.campaign,self.good,clock=lambda:15)["task"])

    def test_approved_render_schedule_and_dedup(self):
        from cliplard.render_workflow import configure,tick as schedule,list_runs
        from cliplard.media_tasks import request
        with database(self.data) as conn:
            identifier=self.approved_candidate(conn)
            configure(conn,self.campaign,enabled=True,folder=self.source.parent)
            result=schedule(conn,self.campaign,self.good,clock=lambda:16)
            task=result["task"]
            self.assertEqual(task["state"],"queued")
            self.assertEqual(request(conn,task["id"])["destination"],str(self.source.parent/(identifier+".mp4")))
            self.assertEqual(request(conn,task["id"])["profile"],"vertical-crop-outline-h264-aac-v1")
        with database(self.data) as conn:
            self.assertIsNone(schedule(conn,self.campaign,self.good,clock=lambda:17)["task"])
            self.assertEqual(list_runs(conn,self.campaign)[0]["task_id"],task["id"])

    def test_disabled_render_policy_blocks_queued_dispatch(self):
        from cliplard.render_workflow import configure,tick as schedule
        from cliplard.media_tasks import claim_task,next_task
        with database(self.data) as conn:
            self.approved_candidate(conn)
            configure(conn,self.campaign,enabled=True,folder=self.source.parent)
            task=schedule(conn,self.campaign,self.good,clock=lambda:16)["task"]
            configure(conn,self.campaign,enabled=False)
            self.assertIsNone(next_task(conn,kind="render"))
            with self.assertRaises(ResourceDeferred):
                claim_task(conn,task["id"],self.good,clock=lambda:17)
            configure(conn,self.campaign,enabled=True,folder=self.source.parent)
            self.assertEqual(next_task(conn,kind="render"),task["id"])

    def test_existing_output_is_never_overwritten(self):
        from cliplard.render_workflow import configure,tick as schedule
        with database(self.data) as conn:
            identifier=self.approved_candidate(conn)
            configure(conn,self.campaign,enabled=True,folder=self.source.parent)
            output=self.source.parent/(identifier+".mp4")
            output.write_bytes(b"existing")
            result=schedule(conn,self.campaign,self.good,clock=lambda:16)
            self.assertIsNone(result["task"])
            self.assertEqual(result["blocked"],1)
            self.assertEqual(output.read_bytes(),b"existing")

    def test_manual_render_task_blocks_automatic_duplicate(self):
        from cliplard.render_workflow import configure,tick as schedule
        from cliplard.media_tasks import enqueue_render
        with database(self.data) as conn:
            identifier=self.approved_candidate(conn)
            enqueue_render(conn,self.campaign,identifier,self.source.parent/"manual.mp4",clock=lambda:16)
            configure(conn,self.campaign,enabled=True,folder=self.source.parent)
            self.assertIsNone(schedule(conn,self.campaign,self.good,clock=lambda:17)["task"])
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM media_tasks WHERE kind='render'").fetchone()[0],1)

    def test_render_policy_rejects_dynamic_and_missing_folder(self):
        from cliplard.render_workflow import configure
        from cliplard.render_profiles import DYNAMIC
        with database(self.data) as conn:
            with self.assertRaises(ValueError):
                configure(conn,self.campaign,enabled=True)
            with self.assertRaises(ValueError):
                configure(conn,self.campaign,enabled=True,folder=self.source.parent,profile=DYNAMIC)


    def test_transcription_workflow_opt_in_and_dedup(self):
        from cliplard.transcription_workflow import configure,tick as schedule,list_runs
        from cliplard.media_tasks import request
        with database(self.data) as conn:
            self.enable(conn)
            with self.assertRaises(ResourceDeferred):
                schedule(conn,self.campaign,self.good,clock=lambda:14)
            configure(conn,self.campaign,enabled=True,seconds=90)
            task=schedule(conn,self.campaign,self.good,clock=lambda:14)["task"]
            self.assertEqual(task["state"],"queued")
            self.assertEqual(request(conn,task["id"])["seconds"],90)
        with database(self.data) as conn:
            self.assertIsNone(schedule(conn,self.campaign,self.good,clock=lambda:15)["task"])
            self.assertEqual(list_runs(conn,self.campaign)[0]["task_id"],task["id"])

    def test_unverified_and_revoked_discovery_not_scheduled(self):
        from cliplard.transcription_workflow import configure,tick as schedule
        with database(self.data) as conn:
            self.enable(conn)
            other=self.source.parent/"unknown.mp4"
            other.write_bytes(b"unknown")
            register_candidate(conn,other)
            conn.execute("INSERT INTO campaign_candidates VALUES (?,?)",(self.campaign,str(other)))
            revoke_local_permission(conn,self.campaign,self.source)
            conn.commit()
            configure(conn,self.campaign,enabled=True)
            self.assertIsNone(schedule(conn,self.campaign,self.good,clock=lambda:14)["task"])
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM media_tasks").fetchone()[0],0)

    def test_transcription_workflow_respects_manual_queue(self):
        from cliplard.transcription_workflow import configure,tick as schedule
        with database(self.data) as conn:
            self.enable(conn)
            enqueue_transcribe(conn,self.campaign,self.source,seconds=30,clock=lambda:11)
            configure(conn,self.campaign,enabled=True)
            self.assertIsNone(schedule(conn,self.campaign,self.good,clock=lambda:14)["task"])
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM media_tasks").fetchone()[0],1)

    def test_transcription_disabled_blocks_automatic_claim(self):
        from cliplard.transcription_workflow import configure,tick as schedule
        from cliplard.media_tasks import claim_task,next_task
        with database(self.data) as conn:
            self.enable(conn)
            configure(conn,self.campaign,enabled=True)
            task=schedule(conn,self.campaign,self.good,clock=lambda:14)["task"]
            configure(conn,self.campaign,enabled=False)
            self.assertIsNone(next_task(conn,kind="transcribe"))
            with self.assertRaises(ResourceDeferred):
                claim_task(conn,task["id"],self.good,clock=lambda:15)
            configure(conn,self.campaign,enabled=True)
            self.assertEqual(next_task(conn,kind="transcribe"),task["id"])

    def test_transcription_renewed_permission_allows_new_task_after_cancel(self):
        from cliplard.transcription_workflow import configure,tick as schedule
        from cliplard.media_tasks import change_task
        with database(self.data) as conn:
            self.enable(conn)
            configure(conn,self.campaign,enabled=True)
            first=schedule(conn,self.campaign,self.good,clock=lambda:14)["task"]
            change_task(conn,first["id"],"cancel")
            self.assertIsNone(schedule(conn,self.campaign,self.good,clock=lambda:15)["task"])
            record_local_permission(conn,self.campaign,self.source,"Reviewed again",now=16)
            conn.commit()
            second=schedule(conn,self.campaign,self.good,clock=lambda:17)["task"]
            self.assertNotEqual(first["id"],second["id"])

    def test_changed_source_cannot_enter_automatic_queue(self):
        from cliplard.transcription_workflow import configure,tick as schedule
        with database(self.data) as conn:
            self.enable(conn)
            configure(conn,self.campaign,enabled=True)
            self.source.write_bytes(b"changed media")
            self.assertIsNone(schedule(conn,self.campaign,self.good,clock=lambda:14)["task"])
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM media_tasks").fetchone()[0],0)

    def test_highlight_scan_rotates_past_twenty_blocked_items(self):
        with database(self.data) as conn:
            self.enable(conn)
            for i in range(20):
                task=self.completed(conn,simulated=1,seconds=i+1,identifier="bad-"+str(i))
                conn.execute("UPDATE media_tasks SET priority=100 WHERE id=?",(task,))
                conn.commit()
            good=self.completed(conn,seconds=120,identifier="valid-later")
            first=self.run_tick(conn)
            self.assertEqual(first["blocked"],20)
            self.assertIsNone(first["run"])
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM highlight_deferrals").fetchone()[0],20)
        with database(self.data) as conn:
            second=self.run_tick(conn)
            self.assertEqual(second["run"]["task_id"],good)
