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
