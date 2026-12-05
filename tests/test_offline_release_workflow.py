"""Disposable integration fixture. No real inference, encoding, account or upload.

A test-only provider exercises the trusted-provider contract with generated
data; it is never registered, packaged or offered to application users.
The ordinary simulated provider is tested separately and remains ineligible.
"""
from contextlib import contextmanager, ExitStack
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import wave

from cliplard.campaigns import create_campaign,set_paused
from cliplard.campaign_discovery import add_source,enable_source,scan_source
from cliplard.storage import database
from cliplard.eligibility import record_local_permission,revoke_local_permission
from cliplard.media_tasks import enqueue_transcribe,enqueue_render,execute_task
from cliplard.resources import Resources,GIB
from cliplard.transcription import Transcript,Segment,FixtureTranscriber
from cliplard.transcript_pipeline import transcribe_local
from cliplard.clip_candidates import generate_candidates,review_candidate
from cliplard.media_tools import MediaInfo
from cliplard.clip_library import verify_clip
from cliplard.media_slots import list_slots
from cliplard.mock_accounts import change
from cliplard.publication_drafts import create,preview
from cliplard.mock_publication_schedule import reserve
from cliplard.mock_publication_attempts import begin,reconcile,status
from cliplard.synthetic_analytics import import_day,summary,DAY
from cliplard.worker_runtime import report as runtime_report
from cliplard.database_health import report as health_report
from cliplard.backup import backup_database,restore_database


TRANSCRIPT=Transcript("en",6000,(Segment(1000,5000,"Original generated fixture sentence."),))


class TestOnlyProvider:
    name="test-only-provider"
    model="generated-fixture"
    simulated=False
    config=SimpleNamespace(device="cpu")

    def transcribe(self,audio):
        return TRANSCRIPT


class OfflineReleaseWorkflowTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name).resolve()
        self.data=self.root/"db"
        self.folder=self.root/"sources"
        self.folder.mkdir()
        self.source=self.folder/"fixture.mp4"
        self.source.write_bytes(b"Generated media fixture; not an actual video.")
        self.output=self.root/"export.mp4"
        self.tool=self.root/"tool.exe"
        self.tool.touch()
        self.sample=Resources(30*GIB,8*GIB,10)
        self.stack=ExitStack()
        self.addCleanup(self.stack.close)
        self.stack.enter_context(patch("subprocess.Popen",side_effect=AssertionError("No native process in this fixture")))
        self.stack.enter_context(patch("socket.create_connection",side_effect=AssertionError("No network in this fixture")))
        self.stack.enter_context(patch("cliplard.transcript_pipeline.extract_audio",side_effect=self.audio))
        with database(self.data) as conn:
            self.cid=create_campaign(conn,"Offline integration fixture").id
            self.other=create_campaign(conn,"Independent paused fixture").id
            source=add_source(conn,self.cid,self.folder)
            enable_source(conn,source.id,True)
            set_paused(conn,self.cid,False)
            self.assertEqual(scan_source(conn,source.id,now=5)["matched"],1)
        with database(self.data) as conn:
            with self.assertRaises(ValueError):
                enqueue_transcribe(conn,self.cid,self.source,clock=lambda:9)
            record_local_permission(conn,self.cid,self.source,"Generated test-only media",now=10)

    @contextmanager
    def audio(self,tool,snapshot,*,seconds):
        self.assertNotEqual(snapshot,self.source)
        self.assertEqual(snapshot.read_bytes(),self.source.read_bytes())
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"audio.wav"
            with wave.open(str(path),"wb") as stream:
                stream.setnchannels(1)
                stream.setsampwidth(2)
                stream.setframerate(16000)
                stream.writeframes(bytes(16000*2*6))
            yield path

    def render_bytes(self,tool,snapshot,output,start,end,*,profile):
        self.assertEqual(snapshot.read_bytes(),self.source.read_bytes())
        self.assertEqual((start,end),(1000,5000))
        output.write_bytes(b"Generated export fixture; not encoded video.")

    def process(self,*,render_clock=None,render_failure=False):
        with database(self.data) as conn:
            task=enqueue_transcribe(conn,self.cid,self.source,seconds=6,clock=lambda:11)
            result=execute_task(conn,task["id"],self.sample,self.tool,provider=TestOnlyProvider(),
                                clock=lambda:12,monotonic_ns=iter([0,1000000]).__next__)
            self.assertEqual(result["state"],"completed")
            transcript=result["result_id"]
            self.assertEqual(list_slots(conn),[])
        with database(self.data) as conn:
            candidate=generate_candidates(conn,self.cid,transcript,min_ms=1000,target_ms=4000,
                                          max_ms=6000,clock=lambda:13)[0]["id"]
        with database(self.data) as conn:
            with self.assertRaises(ValueError):
                enqueue_render(conn,self.cid,candidate,self.output,clock=lambda:14)
            review_candidate(conn,self.cid,candidate,"approved",clock=lambda:14)
        with database(self.data) as conn:
            task=enqueue_render(conn,self.cid,candidate,self.output,clock=lambda:15)
            with patch("cliplard.renderer.probe_snapshot",return_value=MediaInfo(6,320,180,25,True)), \
                 patch("cliplard.renderer._render",side_effect=ValueError("fixture encoder failure") if render_failure else self.render_bytes), \
                 patch("cliplard.renderer.validate_output",return_value=MediaInfo(4,320,180,25,True)), \
                 patch("cliplard.renderer._run",return_value=b""), \
                 patch("cliplard.renderer.require_disk_space"):
                result=execute_task(conn,task["id"],self.sample,self.tool,ffprobe=self.tool,
                                    clock=lambda:16,monotonic_ns=render_clock if render_clock is not None else iter([0,2000000]).__next__)
            self.assertEqual(result["state"],"review_required" if render_failure else "completed")
            self.assertEqual(list_slots(conn),[])
            return result["result_id"]

    def draft(self,clip):
        with database(self.data) as conn:
            self.assertEqual(verify_clip(conn,self.cid,clip,clock=lambda:17)["integrity"],"verified")
            account=change(conn,json.dumps({"action":"create","platform":"youtube","confirmed":True}),clock=lambda:18)
            account=change(conn,json.dumps({"action":"authorize","id":account["id"],
                                            "revision":account["revision"],"confirmed":True}),clock=lambda:19)
            draft=create(conn,json.dumps({"campaign_id":self.cid,"clip_id":clip,"account_id":account["id"],
                "metadata":{"title":"Generated test clip","description":"Offline fixture"},
                "confirmed":True}),clock=lambda:20)
            self.assertTrue(preview(conn,self.cid,draft["id"],clock=lambda:21)["mock_ready"])
            reserve(conn,json.dumps({"campaign_id":self.cid,"draft_id":draft["id"],"scheduled_at":600,
                "timezone":"UTC","spacing_seconds":300,"confirmed":True}),clock=lambda:22)
            return draft["id"]

    def test_complete_offline_workflow_and_database_recovery(self):
        clip=self.process()
        did=self.draft(clip)
        with database(self.data) as conn:
            started=begin(conn,self.cid,did,expected_attempt=0,confirmed=True,clock=lambda:600)
            self.assertFalse(started["published"])
        with database(self.data) as conn:
            outcome=reconcile(conn,self.cid,did,attempt=1,expected_state="pending",outcome="accepted",
                              confirmed=True,clock=lambda:610)
            self.assertFalse(outcome["published"])
            self.assertEqual(outcome["state"],"accepted")
            data={"campaign_id":self.cid,"draft_id":did,"day_utc":0,"simulated":True,"confirmed":True,
                  "metrics":{"views":100,"likes":0,"comments":None,"shares":5,
                             "watch_ms":120000,"completed_views":50}}
            self.assertEqual(import_day(conn,json.dumps(data),clock=lambda:3*DAY)["state"],"imported")
            self.assertEqual(summary(conn,self.cid)["metrics"]["views"]["sum"],100)
            self.assertEqual(summary(conn,self.other)["row_count"],0)
            self.assertEqual(status(conn,self.cid,did)["state"],"accepted")
            runtime=runtime_report(conn,self.cid,11,17)["by_kind"]
            self.assertEqual(runtime["transcribe"]["summed_task_ms"],1)
            self.assertEqual(runtime["render"]["summed_task_ms"],2)
            set_paused(conn,self.cid,True)
        self.assertEqual(health_report(self.data)["status"],"checks_passed")
        snap=self.root/"snapshot.sqlite3"
        restored=self.root/"restored"
        backup_database(self.data,snap)
        restore_database(snap,restored)
        self.assertEqual(health_report(restored)["status"],"checks_passed")
        with database(restored) as conn:
            self.assertEqual(summary(conn,self.cid)["metrics"]["views"]["sum"],100)
            self.assertEqual(status(conn,self.cid,did)["state"],"accepted")
            self.assertEqual(conn.execute("SELECT paused FROM campaigns WHERE id=?",(self.cid,)).fetchone()[0],1)
            self.assertEqual(list_slots(conn),[])

    def test_simulated_transcript_stays_ineligible(self):
        with database(self.data) as conn:
            task=enqueue_transcribe(conn,self.cid,self.source,seconds=6,clock=lambda:11)
            with self.assertRaises(ValueError):
                execute_task(conn,task["id"],self.sample,self.tool,provider=FixtureTranscriber(TRANSCRIPT),clock=lambda:12)
            result=transcribe_local(conn,self.cid,self.source,self.tool,FixtureTranscriber(TRANSCRIPT),seconds=6,clock=lambda:13)
            self.assertTrue(result["simulated"])
        with database(self.data) as conn:
            with self.assertRaises(ValueError):
                generate_candidates(conn,self.cid,result["id"],clock=lambda:14,min_ms=1000,target_ms=4000,max_ms=6000)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM clip_candidates").fetchone()[0],0)
            self.assertEqual(list_slots(conn),[])

    def test_revocation_blocks_reserved_simulated_attempt(self):
        clip=self.process()
        did=self.draft(clip)
        with database(self.data) as conn:
            revoke_local_permission(conn,self.cid,self.source)
        with database(self.data) as conn:
            result=preview(conn,self.cid,did,clock=lambda:600)
            self.assertFalse(result["mock_ready"])
            self.assertFalse(result["published"])
            with self.assertRaises(ValueError):
                begin(conn,self.cid,did,expected_attempt=0,confirmed=True,clock=lambda:600)
            self.assertEqual(status(conn,self.cid,did)["state"],"not_started")
            self.assertEqual(list_slots(conn),[])

    def test_export_commits_despite_clock_failure(self):
        from unittest.mock import Mock
        clip=self.process(render_clock=Mock(side_effect=[0,OSError("telemetry unavailable")]))
        with database(self.data) as conn:
            verified=verify_clip(conn,self.cid,clip,clock=lambda:17)
            self.assertEqual(verified["state"],"exported")
            self.assertEqual(verified["integrity"],"verified")
            self.assertEqual(conn.execute("SELECT r.state,r.elapsed_ms FROM media_runtime_attempts r JOIN media_tasks t ON r.task_id=t.id WHERE t.kind='render'").fetchone(),("completed",None))
            self.assertEqual(list_slots(conn),[])
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM rendered_clips").fetchone()[0],1)

    def test_encoder_failure_with_clock_failure_requires_review(self):
        from unittest.mock import Mock
        self.process(render_clock=Mock(side_effect=[OSError("start"),RuntimeError("finish")]),
                     render_failure=True)
        self.assertFalse(self.output.exists())
        with database(self.data) as conn:
            item=runtime_report(conn,self.cid,15,17)["by_kind"]["render"]
            self.assertEqual(item["outcomes"]["review_required"],1)
            self.assertEqual(item["unknown_count"],1)
            self.assertIsNone(item["summed_task_ms"])
            self.assertEqual(list_slots(conn),[])
