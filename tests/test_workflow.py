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


    def stored_crop_fixture(self,conn,identifier,*,created=16,plan_id="crop-plan"):
        from cliplard.clip_candidates import _row
        from cliplard.crop_plans import _payload,_digest
        row=_row(conn,self.campaign,identifier)
        plan={"candidate_id":identifier,"source_sha256":row["source_sha256"],
              "transcript_sha256":row["transcript_sha256"],"reviewed_at":row["reviewed_at"],
              "method":"cascade-crop-preview-v1","model_sha256":"a"*64,
              "interval_ms":2000,"source_width":1920,"source_height":1080,
              "duration_ms":4000,"sample_count":2,"samples_with_subject":2,
              "points":[{"time_ms":t,"x":662,"y":12,"width":594,"height":1056}
                        for t in (0,2000)]}
        payload=_payload(plan)
        digest=_digest(payload)
        conn.execute("INSERT INTO crop_plans VALUES (?,?,?,?,?)",
                     (plan_id,identifier,digest,payload,created))
        conn.commit()
        return digest

    def test_dynamic_opt_in_waits_for_plan_then_pins_digest(self):
        from cliplard.render_workflow import configure,tick as schedule
        from cliplard.render_profiles import DYNAMIC
        from cliplard.media_tasks import request
        with database(self.data) as conn:
            identifier=self.approved_candidate(conn)
            configure(conn,self.campaign,enabled=True,folder=self.source.parent,
                      profile=DYNAMIC,use_existing_crop_plan=True)
            blocked=schedule(conn,self.campaign,self.good,clock=lambda:16)
            self.assertIsNone(blocked["task"])
            self.assertEqual(blocked["blocked"],1)
            digest=self.stored_crop_fixture(conn,identifier)
            task=schedule(conn,self.campaign,self.good,clock=lambda:17)["task"]
            data=request(conn,task["id"])
            self.assertEqual((data["crop_plan_id"],data["crop_plan_sha256"]),
                             ("crop-plan",digest))
            self.assertEqual(data["profile"],DYNAMIC)
            self.assertFalse(data["allow_cpu_fallback"])
            self.assertIsNone(schedule(conn,self.campaign,self.good,clock=lambda:18)["task"])

    def test_dynamic_invalid_plan_blocks_without_fixed_fallback(self):
        from cliplard.render_workflow import configure,tick as schedule
        from cliplard.render_profiles import DYNAMIC
        with database(self.data) as conn:
            identifier=self.approved_candidate(conn)
            self.stored_crop_fixture(conn,identifier)
            conn.execute("UPDATE crop_plans SET payload_json='{}'")
            conn.commit()
            configure(conn,self.campaign,enabled=True,folder=self.source.parent,
                      profile=DYNAMIC,use_existing_crop_plan=True)
            result=schedule(conn,self.campaign,self.good,clock=lambda:17)
            self.assertIsNone(result["task"])
            self.assertEqual(result["blocked"],1)

    def test_dynamic_policy_change_fences_queued_work(self):
        from cliplard.render_workflow import configure,tick as schedule
        from cliplard.render_profiles import DYNAMIC
        from cliplard.media_tasks import next_task,claim_task
        with database(self.data) as conn:
            identifier=self.approved_candidate(conn)
            self.stored_crop_fixture(conn,identifier)
            configure(conn,self.campaign,enabled=True,folder=self.source.parent,
                      profile=DYNAMIC,use_existing_crop_plan=True)
            task=schedule(conn,self.campaign,self.good,clock=lambda:17)["task"]
            configure(conn,self.campaign,enabled=True,folder=self.source.parent)
            self.assertIsNone(next_task(conn,kind="render"))
            with self.assertRaises(ResourceDeferred):
                claim_task(conn,task["id"],self.good,clock=lambda:18)
            configure(conn,self.campaign,enabled=True,folder=self.source.parent,
                      profile=DYNAMIC,use_existing_crop_plan=True)
            self.assertEqual(next_task(conn,kind="render"),task["id"])

    def test_dynamic_cpu_fallback_requires_explicit_compatible_policy(self):
        from cliplard.render_workflow import configure,tick as schedule
        from cliplard.render_profiles import DYNAMIC
        from cliplard.media_tasks import request
        with database(self.data) as conn:
            identifier=self.approved_candidate(conn)
            self.stored_crop_fixture(conn,identifier)
            for options in ({"profile":DYNAMIC,"use_existing_crop_plan":True,"allow_cpu_fallback":True},
                            {"use_existing_crop_plan":True}):
                with self.assertRaises(ValueError):
                    configure(conn,self.campaign,enabled=True,folder=self.source.parent,**options)
            configure(conn,self.campaign,enabled=True,folder=self.source.parent,
                      profile="vertical-subject-nvenc-aac-v1",use_existing_crop_plan=True,
                      allow_cpu_fallback=True)
            data=request(conn,schedule(conn,self.campaign,self.good,clock=lambda:17)["task"]["id"])
            self.assertTrue(data["allow_cpu_fallback"])
            self.assertEqual(data["crop_plan_id"],"crop-plan")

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


    def test_unified_tick_manual_and_paused_no_work(self):
        from cliplard.automation import tick as advance
        with database(self.data) as conn:
            sample=lambda dest: self.fail("Inactive campaign sampled resources")
            result=advance(conn,self.campaign,sample,clock=lambda:14)
            self.assertTrue(all(s["state"]=="inactive" for s in result["stages"].values()))
            self.assertEqual(result["progress"]["discovered_local"],1)
            self.enable(conn)
            set_paused(conn,self.campaign,True)
            conn.commit()
            result=advance(conn,self.campaign,sample,clock=lambda:14)
            self.assertTrue(result["progress"]["paused"])
            self.assertTrue(all(s["state"]=="inactive" for s in result["stages"].values()))

    def test_unified_progress_and_manual_review_boundary(self):
        from cliplard.automation import tick as advance,progress
        from cliplard.render_workflow import configure
        from cliplard.clip_candidates import review_candidate
        with database(self.data) as conn:
            self.enable(conn)
            self.completed(conn)
            configure(conn,self.campaign,enabled=True,folder=self.source.parent)
            seen=[]
            def sample(dest):
                seen.append(dest)
                return self.good
            result=advance(conn,self.campaign,sample,clock=lambda:14)
            self.assertEqual(result["stages"]["highlights"]["state"],"advanced")
            self.assertEqual(result["stages"]["render"]["state"],"no_progress")
            self.assertEqual(result["progress"]["candidates"]["pending"],1)
            self.assertEqual(result["progress"]["media_tasks"]["render"]["queued"],0)
            candidate=result["stages"]["highlights"]["result"]["candidate_ids"][0]
            review_candidate(conn,self.campaign,candidate,"approved",clock=lambda:15)
            conn.commit()
            next_result=advance(conn,self.campaign,sample,clock=lambda:16)
            self.assertEqual(next_result["stages"]["render"]["state"],"advanced")
            self.assertEqual(next_result["progress"]["media_tasks"]["render"]["queued"],1)
            self.assertIn(self.source.parent/"preview.mp4",seen)
            self.assertEqual(progress(conn,self.campaign,clock=lambda:16),next_result["progress"])
            self.assertFalse(conn.in_transaction)
            self.assertNotIn(str(self.source),json.dumps(next_result["progress"]))

    def test_unified_worker_only_automatic_and_one_task(self):
        from types import SimpleNamespace
        from cliplard.automation import tick as advance
        from cliplard.transcription_workflow import configure
        from cliplard.media_tasks import enqueue_transcribe
        with database(self.data) as conn:
            self.enable(conn)
            other=self.source.parent/"manual.mp4"
            other.write_bytes(b"manual")
            register_candidate(conn,other)
            conn.execute("INSERT INTO campaign_candidates VALUES (?,?)",(self.campaign,str(other)))
            record_local_permission(conn,self.campaign,other,"Reviewed",now=10)
            conn.commit()
            manual=enqueue_transcribe(conn,self.campaign,other,priority=100,clock=lambda:11)
            configure(conn,self.campaign,enabled=True)
            provider=SimpleNamespace(simulated=False,config=SimpleNamespace(device="cpu"))
            with patch("cliplard.automation.execute_task",return_value={"state":"completed","result_id":"test"}) as execute:
                result=advance(conn,self.campaign,lambda dest:self.good,work="transcribe",
                               ffmpeg=self.source,provider=provider,clock=lambda:14)
            auto=result["stages"]["transcription"]["result"]["id"]
            self.assertNotEqual(auto,manual["id"])
            self.assertEqual(execute.call_count,1)
            self.assertEqual(execute.call_args.args[1],auto)
            self.assertEqual(result["worker"]["state"],"completed")

    def test_unified_resource_deferral_and_configuration_prevalidation(self):
        from cliplard.automation import tick as advance
        from cliplard.transcription_workflow import configure
        with database(self.data) as conn:
            self.enable(conn)
            configure(conn,self.campaign,enabled=True)
            with self.assertRaises(ValueError):
                advance(conn,self.campaign,lambda dest:self.good,work="render",clock=lambda:14)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM media_tasks").fetchone()[0],0)
            result=advance(conn,self.campaign,lambda dest:Resources(),clock=lambda:14)
            self.assertEqual(result["stages"]["transcription"]["state"],"deferred")
            self.assertEqual(result["progress"]["media_tasks"]["transcribe"]["queued"],0)

    def test_progress_campaign_isolation(self):
        from cliplard.automation import progress
        with database(self.data) as conn:
            self.enable(conn)
            self.completed(conn)
            self.run_tick(conn)
            other=create_campaign(conn,"Separate").id
            conn.commit()
            report=progress(conn,other,clock=lambda:14)
            self.assertEqual(report["discovered_local"],0)
            self.assertEqual(report["production_transcripts"],0)
            self.assertEqual(report["candidates"]["pending"],0)
            self.assertEqual(report["highlight_runs"],0)
            self.assertTrue(report["paused"])

    def test_unified_worker_selection_failure_and_limit_are_controlled(self):
        from types import SimpleNamespace
        from cliplard.automation import tick as advance
        provider=SimpleNamespace(simulated=False,config=SimpleNamespace(device="cpu"))
        with database(self.data) as conn:
            self.enable(conn)
            for outcome,expected in (
                    (ValueError("private malformed request"),{"state":"failed","reason":"worker_selection_failed"}),
                    ({"task_id":None,"examined":200,"limit_reached":True},
                     {"state":"no_task","reason":"candidate_window_limit_reached"}),
                    ({"task_id":None,"examined":0,"limit_reached":False},{"state":"no_task"})):
                options={"side_effect":outcome} if isinstance(outcome,Exception) else {"return_value":outcome}
                with patch("cliplard.automation.select_task",**options), \
                     patch("cliplard.automation.execute_task") as execute:
                    result=advance(conn,self.campaign,lambda dest:self.good,work="transcribe",
                                   ffmpeg=self.source,provider=provider,clock=lambda:14)
                    execute.assert_not_called()
                self.assertEqual(result["worker"],expected)
                self.assertNotIn("private malformed request",json.dumps(result))
                self.assertEqual(list_slots(conn),[])
                self.assertFalse(conn.in_transaction)

    def test_queue_inspection_reports_automatic_render_policy_changes(self):
        from cliplard.queue_inspection import preview
        from cliplard.render_workflow import configure,tick as schedule
        from cliplard.render_profiles import DYNAMIC
        with database(self.data) as conn:
            identifier=self.approved_candidate(conn)
            self.stored_crop_fixture(conn,identifier)
            configure(conn,self.campaign,enabled=True,folder=self.source.parent,
                      profile=DYNAMIC,use_existing_crop_plan=True)
            task=schedule(conn,self.campaign,self.good,clock=lambda:17)["task"]
            def inspect():
                before=conn.total_changes
                item=preview(conn,self.campaign,kind="render",device="cpu")["items"][0]
                self.assertEqual(item["id"],task["id"])
                self.assertTrue(item["automatic"])
                self.assertEqual(item["required_device"],"cpu")
                self.assertEqual(conn.total_changes,before)
                self.assertEqual(list_slots(conn),[])
                return item
            self.assertEqual(inspect()["reasons"],[])
            configure(conn,self.campaign,enabled=True,folder=self.source.parent)
            self.assertEqual(inspect()["reasons"],["render_policy_changed"])
            configure(conn,self.campaign,enabled=False)
            self.assertEqual(inspect()["reasons"],["automatic_policy_disabled"])
            set_paused(conn,self.campaign,True)
            conn.commit()
            self.assertEqual(inspect()["reasons"],["campaign_paused","automatic_policy_disabled"])

    def test_stale_dynamic_profiles_do_not_fill_render_selection_window(self):
        from cliplard.render_workflow import configure,tick as schedule
        from cliplard.render_profiles import DYNAMIC,SOURCE
        from cliplard.media_tasks import select_task,next_task,request,_encode,_digest
        from cliplard.queue_inspection import preview
        with database(self.data) as conn:
            candidate=self.approved_candidate(conn)
            configure(conn,self.campaign,enabled=True,folder=self.source.parent)
            selected=schedule(conn,self.campaign,self.good,clock=lambda:17)["task"]
            original=request(conn,selected["id"])
            # Synthetic historical automatic requests, not executable media.
            # Each has a distinct candidate to respect render_runs uniqueness.
            for i in range(205):
                cid=f"fixture-candidate-{i:03d}"
                tid=f"fixture-task-{i:03d}"
                conn.execute("""INSERT INTO clip_candidates
                    (id,transcript_id,transcript_sha256,source_sha256,start_ms,end_ms,score,
                     method,settings_json,state,created_at,reviewed_at)
                    SELECT ?,transcript_id,transcript_sha256,source_sha256,start_ms,end_ms,score,
                    ?,settings_json,state,created_at,reviewed_at FROM clip_candidates WHERE id=?""",
                    (cid,cid,candidate))
                raw=_encode({**original,"profile":DYNAMIC,
                    "candidate":{**original["candidate"],"id":cid}})
                conn.execute("""INSERT INTO media_tasks
                    (id,campaign_id,kind,request_json,request_sha256,state,priority,created_at)
                    VALUES (?,?,'render',?,?,'queued',99,10)""",
                    (tid,self.campaign,raw,_digest(raw)))
                conn.execute("INSERT INTO render_runs VALUES (?,?,?)",(cid,tid,10))
            conn.commit()
            before=conn.total_changes
            self.assertEqual(select_task(conn,kind="render",device="cpu",campaign_id=self.campaign,
                                         automatic_only=True),
                             {"task_id":selected["id"],"examined":1,"limit_reached":False})
            self.assertEqual(conn.total_changes,before)
            self.assertEqual(list_slots(conn),[])
            # Inspection continues to expose skipped policy-blocked records.
            inspection=preview(conn,self.campaign,kind="render")
            self.assertEqual(inspection["total"],206)
            self.assertTrue(all("render_policy_changed" in item["reasons"] for item in inspection["items"]))
            # A fixed-to-fixed profile difference has never been fenced by
            # the dynamic policy check; preserve that existing behavior.
            raw=_encode({**original,"profile":SOURCE})
            conn.execute("UPDATE media_tasks SET request_json=?,request_sha256=? WHERE id='fixture-task-000'",
                         (raw,_digest(raw)))
            conn.commit()
            self.assertEqual(next_task(conn,kind="render",device="cpu",automatic_only=True),"fixture-task-000")
            # Manual work remains outside the automatic policy filter.
            raw=_encode({**original,"profile":DYNAMIC,"fixture":"manual"})
            conn.execute("""INSERT INTO media_tasks
                (id,campaign_id,kind,request_json,request_sha256,state,priority,created_at)
                VALUES ('fixture-manual',?,'render',?,?,'queued',100,10)""",
                (self.campaign,raw,_digest(raw)))
            conn.commit()
            self.assertEqual(next_task(conn,kind="render",device="cpu"),"fixture-manual")
            self.assertEqual(list_slots(conn),[])

    def test_ambiguous_render_profile_hint_still_validates_request(self):
        from cliplard.render_workflow import configure,tick as schedule
        from cliplard.render_profiles import DYNAMIC
        from cliplard.media_tasks import next_task,request,_encode,_digest
        with database(self.data) as conn:
            self.approved_candidate(conn)
            configure(conn,self.campaign,enabled=True,folder=self.source.parent)
            task=schedule(conn,self.campaign,self.good,clock=lambda:17)["task"]
            original=request(conn,task["id"])
            # SQLite reads the first duplicate key; Python reads the last.
            # A duplicate profile must not suppress a potentially matching task.
            raw='{"profile":'+_encode(DYNAMIC)+','+_encode(original)[1:]
            conn.execute("UPDATE media_tasks SET request_json=?,request_sha256=? WHERE id=?",
                         (raw,_digest(raw),task["id"]))
            conn.commit()
            self.assertEqual(next_task(conn,kind="render",automatic_only=True),task["id"])
            conn.execute("UPDATE media_tasks SET request_sha256=? WHERE id=?",("0"*64,task["id"]))
            conn.commit()
            with self.assertRaisesRegex(ValueError,"Task request integrity failed"):
                next_task(conn,kind="render",automatic_only=True)
            self.assertEqual(list_slots(conn),[])

    def test_dynamic_crop_policy_changes_agree_across_inspection_selection_and_claim(self):
        from cliplard.render_workflow import configure,tick as schedule
        from cliplard.crop_generation import configure as crop_policy
        from cliplard.render_profiles import DYNAMIC
        from cliplard.media_tasks import next_task,claim_task
        from cliplard.queue_inspection import preview
        with database(self.data) as conn:
            identifier=self.approved_candidate(conn)
            self.stored_crop_fixture(conn,identifier)
            crop_policy(conn,self.campaign,enabled=True,model_sha256="a"*64)
            configure(conn,self.campaign,enabled=True,folder=self.source.parent,
                      profile=DYNAMIC,use_existing_crop_plan=True)
            task=schedule(conn,self.campaign,self.good,clock=lambda:17)["task"]
            self.assertEqual(next_task(conn,kind="render",device="cpu",automatic_only=True),task["id"])
            for model,interval in (("b"*64,2000),("a"*64,3000)):
                crop_policy(conn,self.campaign,enabled=True,model_sha256=model,interval_ms=interval)
                before=conn.total_changes
                self.assertIsNone(next_task(conn,kind="render",device="cpu",automatic_only=True))
                item=preview(conn,self.campaign,kind="render",device="cpu")["items"][0]
                self.assertEqual(item["reasons"],["render_policy_changed"])
                with self.assertRaises(ResourceDeferred) as deferred:
                    claim_task(conn,task["id"],self.good,clock=lambda:18)
                self.assertEqual(deferred.exception.reasons,("render_policy_changed",))
                self.assertEqual(conn.total_changes,before)
                self.assertEqual(list_slots(conn),[])
            crop_policy(conn,self.campaign,enabled=True,model_sha256="a"*64,interval_ms=2000)
            self.assertEqual(next_task(conn,kind="render",device="cpu",automatic_only=True),task["id"])
            self.assertEqual(preview(conn,self.campaign,kind="render")["items"][0]["reasons"],[])

    def test_missing_crop_references_do_not_fill_enabled_dynamic_selection_window(self):
        from cliplard.render_workflow import configure,tick as schedule
        from cliplard.crop_generation import configure as crop_policy
        from cliplard.render_profiles import DYNAMIC
        from cliplard.media_tasks import select_task,request,_encode,_digest,claim_task
        from cliplard.queue_inspection import preview
        with database(self.data) as conn:
            candidate=self.approved_candidate(conn)
            self.stored_crop_fixture(conn,candidate)
            crop_policy(conn,self.campaign,enabled=True,model_sha256="a"*64)
            configure(conn,self.campaign,enabled=True,folder=self.source.parent,
                      profile=DYNAMIC,use_existing_crop_plan=True)
            selected=schedule(conn,self.campaign,self.good,clock=lambda:17)["task"]
            original=request(conn,selected["id"])
            for i in range(205):
                cid=f"crop-fixture-{i:03d}"
                tid=f"crop-task-{i:03d}"
                conn.execute("""INSERT INTO clip_candidates
                    (id,transcript_id,transcript_sha256,source_sha256,start_ms,end_ms,score,
                     method,settings_json,state,created_at,reviewed_at)
                    SELECT ?,transcript_id,transcript_sha256,source_sha256,start_ms,end_ms,score,
                    ?,settings_json,state,created_at,reviewed_at FROM clip_candidates WHERE id=?""",
                    (cid,cid,candidate))
                raw=_encode({**original,"candidate":{**original["candidate"],"id":cid},
                             "crop_plan_id":"missing-"+cid})
                conn.execute("""INSERT INTO media_tasks
                    (id,campaign_id,kind,request_json,request_sha256,state,priority,created_at)
                    VALUES (?,?,'render',?,?,'queued',99,10)""",
                    (tid,self.campaign,raw,_digest(raw)))
                conn.execute("INSERT INTO render_runs VALUES (?,?,?)",(cid,tid,10))
            conn.commit()
            before=conn.total_changes
            options={"kind":"render","device":"cpu","campaign_id":self.campaign,"automatic_only":True}
            self.assertEqual(select_task(conn,**options),
                             {"task_id":selected["id"],"examined":1,"limit_reached":False})
            inspection=preview(conn,self.campaign,kind="render")
            self.assertEqual(inspection["total"],206)
            self.assertTrue(all("render_policy_changed" in item["reasons"] for item in inspection["items"]))
            with self.assertRaises(ResourceDeferred):
                claim_task(conn,"crop-task-000",self.good,clock=lambda:18)
            self.assertEqual(conn.total_changes,before)
            self.assertEqual(list_slots(conn),[])
            # Now supply distinct scoped plans with matching request digests,
            # but stale model or sampling interval, rather than missing plans.
            stored=json.loads(conn.execute("SELECT payload_json FROM crop_plans WHERE id=?",
                                           (original["crop_plan_id"],)).fetchone()[0])
            for i in range(205):
                cid=f"crop-fixture-{i:03d}"
                tid=f"crop-task-{i:03d}"
                plan={**stored,"candidate_id":cid}
                if i%2:
                    plan["model_sha256"]="b"*64
                else:
                    plan.update(interval_ms=4000,sample_count=1,samples_with_subject=1,
                                points=stored["points"][:1])
                payload=_encode(plan)
                digest=_digest(payload)
                pid="stale-plan-"+cid
                conn.execute("INSERT INTO crop_plans VALUES (?,?,?,?,?)",(pid,cid,digest,payload,16))
                raw=_encode({**original,"candidate":{**original["candidate"],"id":cid},
                             "crop_plan_id":pid,"crop_plan_sha256":digest})
                conn.execute("UPDATE media_tasks SET request_json=?,request_sha256=? WHERE id=?",
                             (raw,_digest(raw),tid))
            conn.commit()
            before=conn.total_changes
            self.assertEqual(select_task(conn,**options),
                             {"task_id":selected["id"],"examined":1,"limit_reached":False})
            self.assertTrue(all("render_policy_changed" in item["reasons"] for item in
                                preview(conn,self.campaign,kind="render")["items"]))
            self.assertEqual(conn.total_changes,before)
            self.assertEqual(list_slots(conn),[])
            crop_policy(conn,self.campaign,enabled=False)
            self.assertEqual(select_task(conn,**options)["task_id"],"crop-task-000")

    def test_crop_reference_hint_does_not_replace_full_payload_validation(self):
        from cliplard.render_workflow import configure,tick as schedule
        from cliplard.crop_generation import configure as crop_policy
        from cliplard.render_profiles import DYNAMIC
        from cliplard.media_tasks import select_task,request,_encode,_digest
        with database(self.data) as conn:
            candidate=self.approved_candidate(conn)
            self.stored_crop_fixture(conn,candidate)
            crop_policy(conn,self.campaign,enabled=True,model_sha256="a"*64)
            configure(conn,self.campaign,enabled=True,folder=self.source.parent,
                      profile=DYNAMIC,use_existing_crop_plan=True)
            task=schedule(conn,self.campaign,self.good,clock=lambda:17)["task"]
            original=request(conn,task["id"])
            options={"kind":"render","device":"cpu","automatic_only":True}
            for data in ({**original,"crop_plan_sha256":"0"*64},{**original,"crop_plan_id":"missing"}):
                raw=_encode(data)
                conn.execute("UPDATE media_tasks SET request_json=?,request_sha256=? WHERE id=?",
                             (raw,_digest(raw),task["id"]))
                conn.commit()
                self.assertEqual(select_task(conn,**options),
                                 {"task_id":None,"examined":0,"limit_reached":False})
            raw='{"crop_plan_id":"missing",'+_encode(original)[1:]
            conn.execute("UPDATE media_tasks SET request_json=?,request_sha256=? WHERE id=?",
                         (raw,_digest(raw),task["id"]))
            conn.commit()
            self.assertEqual(select_task(conn,**options)["task_id"],task["id"])
            conn.execute("UPDATE crop_plans SET payload_json='{}' WHERE id=?",(original["crop_plan_id"],))
            conn.commit()
            self.assertEqual(select_task(conn,**options),
                             {"task_id":None,"examined":1,"limit_reached":False})
            self.assertEqual(list_slots(conn),[])

    def test_crop_policy_hints_keep_ambiguous_payloads_in_full_validation(self):
        from cliplard.render_workflow import configure,tick as schedule
        from cliplard.crop_generation import configure as crop_policy
        from cliplard.render_profiles import DYNAMIC
        from cliplard.media_tasks import select_task,request,_encode,_digest
        with database(self.data) as conn:
            candidate=self.approved_candidate(conn)
            self.stored_crop_fixture(conn,candidate)
            crop_policy(conn,self.campaign,enabled=True,model_sha256="a"*64)
            configure(conn,self.campaign,enabled=True,folder=self.source.parent,
                      profile=DYNAMIC,use_existing_crop_plan=True)
            task=schedule(conn,self.campaign,self.good,clock=lambda:17)["task"]
            original=request(conn,task["id"])
            pid=original["crop_plan_id"]
            stored=conn.execute("SELECT payload_json FROM crop_plans WHERE id=?",(pid,)).fetchone()[0]
            options={"kind":"render","device":"cpu","automatic_only":True}
            for raw,expected in (
                    ('{"model_sha256":'+_encode("b"*64)+','+stored[1:],task["id"]),
                    ('{"interval_ms":4000,'+stored[1:],task["id"]),
                    (_encode({**json.loads(stored),"interval_ms":"4000"}),None),
                    ("{}",None)):
                digest=_digest(raw)
                conn.execute("UPDATE crop_plans SET payload_json=?,sha256=? WHERE id=?",(raw,digest,pid))
                request_raw=_encode({**original,"crop_plan_sha256":digest})
                conn.execute("UPDATE media_tasks SET request_json=?,request_sha256=? WHERE id=?",
                             (request_raw,_digest(request_raw),task["id"]))
                conn.commit()
                self.assertEqual(select_task(conn,**options),
                                 {"task_id":expected,"examined":1,"limit_reached":False})
                self.assertEqual(list_slots(conn),[])

    def test_automatic_render_continuation_passes_folder_blockers_and_runs_once(self):
        from cliplard.automation import tick as advance
        from cliplard.render_workflow import configure,tick as schedule
        from cliplard.render_profiles import DYNAMIC
        from cliplard.media_tasks import select_task,request,_encode,_digest
        from cliplard.queue_inspection import preview
        with database(self.data) as conn:
            candidate=self.approved_candidate(conn)
            self.stored_crop_fixture(conn,candidate)
            configure(conn,self.campaign,enabled=True,folder=self.source.parent,
                      profile=DYNAMIC,use_existing_crop_plan=True)
            selected=schedule(conn,self.campaign,self.good,clock=lambda:17)["task"]
            original=request(conn,selected["id"])
            old_folder=self.source.parent/"previous-output"
            for i in range(205):
                cid=f"folder-fixture-{i:03d}"
                tid=f"folder-task-{i:03d}"
                conn.execute("""INSERT INTO clip_candidates
                    (id,transcript_id,transcript_sha256,source_sha256,start_ms,end_ms,score,
                     method,settings_json,state,created_at,reviewed_at)
                    SELECT ?,transcript_id,transcript_sha256,source_sha256,start_ms,end_ms,score,
                    ?,settings_json,state,created_at,reviewed_at FROM clip_candidates WHERE id=?""",
                    (cid,cid,candidate))
                raw=_encode({**original,"candidate":{**original["candidate"],"id":cid},
                             "destination":str(old_folder/(cid+".mp4"))})
                conn.execute("""INSERT INTO media_tasks
                    (id,campaign_id,kind,request_json,request_sha256,state,priority,created_at)
                    VALUES (?,?,'render',?,?,'queued',99,10)""",
                    (tid,self.campaign,raw,_digest(raw)))
                conn.execute("INSERT INTO render_runs VALUES (?,?,?)",(cid,tid,10))
            conn.commit()
            options={"kind":"render","device":"cpu","campaign_id":self.campaign,"automatic_only":True}
            self.assertEqual(select_task(conn,**options),
                             {"task_id":None,"examined":200,"limit_reached":True})
            self.assertEqual(select_task(conn,**options,scan_windows=2),
                             {"task_id":selected["id"],"examined":206,"limit_reached":False})
            self.assertTrue(all("render_policy_changed" in item["reasons"] for item in
                                preview(conn,self.campaign,kind="render")["items"]))
            samples=[]
            def sample(destination):
                samples.append(destination)
                return self.good
            with patch("cliplard.automation.execute_task",
                       return_value={"state":"completed","result_id":"synthetic"}) as execute:
                result=advance(conn,self.campaign,sample,work="render",device="cpu",
                               ffmpeg=self.source,ffprobe=self.source,clock=lambda:18)
                self.assertEqual(result["worker"],{"state":"completed","task_id":selected["id"],
                                                   "result_id":"synthetic"})
                execute.assert_called_once()
                self.assertEqual(execute.call_args.args[:3],(conn,selected["id"],self.good))
                self.assertEqual(samples[-1],original["destination"])
                self.assertEqual(samples.count(original["destination"]),1)
            self.assertEqual(conn.execute("SELECT SUM(attempts) FROM media_tasks WHERE kind='render'").fetchone()[0],0)
            self.assertEqual(list_slots(conn),[])
            with patch("cliplard.automation.execute_task",side_effect=ResourceDeferred(("worker_limit",))) as execute:
                result=advance(conn,self.campaign,sample,work="render",device="cpu",
                               ffmpeg=self.source,ffprobe=self.source,clock=lambda:19)
                self.assertEqual(result["worker"],{"state":"deferred","task_id":selected["id"],
                                                   "reasons":["worker_limit"]})
                execute.assert_called_once()
            self.assertEqual(list_slots(conn),[])
            self.assertFalse(conn.in_transaction)

    def test_dynamic_policy_fence_uses_one_policy_snapshot(self):
        from cliplard.render_workflow import configure,tick as schedule
        from cliplard.crop_generation import configure as crop_policy
        from cliplard.render_profiles import DYNAMIC
        from cliplard.media_tasks import request,_automatic_dynamic_policy_matches
        with database(self.data) as conn:
            candidate=self.approved_candidate(conn)
            self.stored_crop_fixture(conn,candidate)
            crop_policy(conn,self.campaign,enabled=True,model_sha256="a"*64)
            configure(conn,self.campaign,enabled=True,folder=self.source.parent,
                      profile=DYNAMIC,use_existing_crop_plan=True)
            task=schedule(conn,self.campaign,self.good,clock=lambda:17)["task"]
            data=request(conn,task["id"])
            for enabled,model,expected,query_count in (
                    (True,"a"*64,True,3),(True,"b"*64,False,3),(False,None,True,1)):
                crop_policy(conn,self.campaign,enabled=enabled,model_sha256=model)
                statements=[]
                before=conn.total_changes
                conn.set_trace_callback(statements.append)
                try:
                    self.assertEqual(_automatic_dynamic_policy_matches(conn,task["id"],data),expected)
                finally:
                    conn.set_trace_callback(None)
                selects=[sql for sql in statements if sql.lstrip().upper().startswith("SELECT")]
                self.assertEqual(len(selects),query_count)
                self.assertIn("LEFT JOIN crop_generation_policies",selects[0])
                # Check that SQLite can explain the actual joined statement.
                # Planner descriptions and chosen indexes can vary by version.
                plan=conn.execute("EXPLAIN QUERY PLAN "+selects[0]).fetchall()
                self.assertTrue(plan)
                self.assertEqual(conn.total_changes,before)
                self.assertEqual(list_slots(conn),[])

    def test_progress_combines_policy_flags_and_both_media_kinds(self):
        from cliplard.automation import progress,TASK_STATES
        from cliplard.transcription_workflow import configure as transcription_policy
        from cliplard.render_workflow import configure as render_policy
        from cliplard.crop_generation import configure as crop_policy
        from cliplard.media_tasks import _encode,_digest
        with database(self.data) as conn:
            self.enable(conn)
            other=create_campaign(conn,"Other").id
            conn.commit()
            transcription_policy(conn,self.campaign,enabled=True)
            render_policy(conn,self.campaign,enabled=True,folder=self.source.parent)
            crop_policy(conn,self.campaign,enabled=True,model_sha256="a"*64)
            transcription_policy(conn,other,enabled=True)
            expected={kind:{state:0 for state in TASK_STATES} for kind in ("transcribe","render")}
            for i,(kind,state,cid) in enumerate((
                    ("transcribe","queued",self.campaign),("transcribe","failed",self.campaign),
                    ("render","queued",self.campaign),("render","cancelled",self.campaign),
                    ("render","queued",other))):
                raw=_encode({"campaign_id":cid,"kind":kind,"fixture":i})
                conn.execute("""INSERT INTO media_tasks
                    (id,campaign_id,kind,request_json,request_sha256,state,priority,created_at)
                    VALUES (?,?,?,?,?,?,50,10)""",
                    (f"aggregate-{i}",cid,kind,raw,_digest(raw),state))
                if cid==self.campaign:
                    expected[kind][state]+=1
            conn.commit()
            statements=[]
            before=conn.total_changes
            conn.set_trace_callback(statements.append)
            try:
                report=progress(conn,self.campaign,clock=lambda:20)
            finally:
                conn.set_trace_callback(None)
            self.assertEqual(report["media_tasks"],expected)
            self.assertEqual(report["stage_enabled"],{"transcription":True,"highlights":True,
                                                      "crop":True,"render":True})
            selects=[s for s in statements if s.lstrip().upper().startswith("SELECT")]
            self.assertEqual(len(selects),11)
            self.assertEqual(sum("GROUP BY kind,state" in s for s in selects),1)
            self.assertEqual(conn.total_changes,before)
            separate=progress(conn,other,clock=lambda:20)
            self.assertEqual(separate["stage_enabled"],{"transcription":True,"highlights":False,
                                                        "crop":False,"render":False})
            self.assertEqual(separate["media_tasks"]["render"]["queued"],1)
            self.assertEqual(sum(separate["media_tasks"]["transcribe"].values()),0)
            self.assertFalse(conn.in_transaction)

    def test_automation_stage_policy_reads_are_scoped_and_fresh(self):
        from cliplard.automation import tick as advance,STAGES
        from cliplard.transcription_workflow import configure as transcription_policy
        from cliplard.render_workflow import configure as render_policy
        from cliplard.crop_generation import configure as crop_policy
        with database(self.data) as conn:
            self.enable(conn)
            transcription_policy(conn,self.campaign,enabled=True)
            render_policy(conn,self.campaign,enabled=True,folder=self.source.parent)
            crop_policy(conn,self.campaign,enabled=True,model_sha256="a"*64)
            for name,module in STAGES:
                statements=[]
                conn.set_trace_callback(statements.append)
                try:
                    self.assertEqual(module._active(conn,self.campaign),module._read_policy(conn,self.campaign))
                finally:
                    conn.set_trace_callback(None)
                selects=[s for s in statements if s.lstrip().upper().startswith("SELECT")]
                # Active check: one campaign and one policy; direct read: one policy.
                self.assertEqual(len(selects),3,name)
                with self.assertRaises(ValueError):
                    module.policy(conn,"f"*32)
            samples=[]
            def sample(destination):
                samples.append(destination)
                return self.good
            def pause_after_first(*args,**kwargs):
                set_paused(conn,self.campaign,True)
                conn.commit()
                return {"task":None}
            with patch("cliplard.transcription_workflow.tick",side_effect=pause_after_first) as first, \
                 patch("cliplard.workflow.tick") as highlights, \
                 patch("cliplard.crop_generation.tick") as crop, \
                 patch("cliplard.render_workflow.tick") as render:
                result=advance(conn,self.campaign,sample,clock=lambda:20)
                first.assert_called_once()
                highlights.assert_not_called()
                crop.assert_not_called()
                render.assert_not_called()
            self.assertEqual(samples,[None])
            self.assertEqual(result["stages"]["transcription"]["state"],"no_progress")
            for name in ("highlights","crop","render"):
                self.assertEqual(result["stages"][name],{"state":"inactive","reason":"campaign_inactive"})
            # With a paused campaign, only the reporting flag query reads
            # policy tables; no stage requests a resource sample.
            statements=[]
            conn.set_trace_callback(statements.append)
            try:
                result=advance(conn,self.campaign,sample,clock=lambda:21)
            finally:
                conn.set_trace_callback(None)
            self.assertEqual(samples,[None])
            self.assertEqual(sum(s.lstrip().upper().startswith("SELECT") for s in statements),16)
            self.assertTrue(all(stage["reason"]=="campaign_inactive" for stage in result["stages"].values()))
            self.assertEqual(list_slots(conn),[])
            self.assertFalse(conn.in_transaction)

    def test_highlight_source_validates_loaded_task_without_second_fetch(self):
        from cliplard.workflow import _source
        with database(self.data) as conn:
            self.enable(conn)
            identifier=self.completed(conn)
            statements=[]
            conn.set_trace_callback(statements.append)
            try:
                result=_source(conn,self.campaign,identifier,clock=lambda:14)
            finally:
                conn.set_trace_callback(None)
            self.assertEqual(result["id"],identifier)
            self.assertEqual(sum(s.startswith("SELECT * FROM media_tasks WHERE id=") for s in statements),1)
            conn.execute("UPDATE media_tasks SET request_sha256=? WHERE id=?",("0"*64,identifier))
            conn.commit()
            with self.assertRaisesRegex(ValueError,"Task request integrity failed"):
                _source(conn,self.campaign,identifier,clock=lambda:14)
            self.assertEqual(list_slots(conn),[])
