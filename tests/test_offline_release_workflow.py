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


    def test_read_only_clip_preflights_fence_changed_assets(self):
        from cliplard import timeline_editor, caption_editor
        from cliplard.desktop_clip_review import report

        clip=self.process()
        with database(self.data) as conn:
            candidate=conn.execute("SELECT candidate_id FROM rendered_clips WHERE id=?",
                                   (clip,)).fetchone()[0]
            timeline=timeline_editor.open_editor(conn,self.cid,candidate,clock=lambda:30)
            saved=timeline_editor.save_edit(
                conn,self.cid,candidate,timeline["decision"],
                expected_revision=timeline["revision"],
                expected_base_sha256=timeline["base_sha256"],clock=lambda:30)
            caption=caption_editor.open_editor(conn,self.cid,candidate,mode="segments",clock=lambda:30)
            edited=caption_editor.save(
                conn,self.cid,candidate,caption["cues"],mode=caption["mode"],
                expected_revision=caption["revision"],
                expected_base_sha256=caption["base_sha256"],clock=lambda:30)
            caption_editor.approve(conn,self.cid,candidate,edited["revision"],edited["sha256"],
                                   confirmed=True,clock=lambda:30)
        def review(mode,target,options):
            result=report(self.data,json.dumps({"mode":mode,"campaign_id":self.cid,
                "target_id":target,"options":options}),clock=lambda:31)
            self.assertTrue(result["read_only"])
            for flag in ("rendering_enabled","launch_authorized","worker_started","publishing_enabled"):
                self.assertFalse(result[flag])
            return result
        timeline_options={"revision":saved["revision"],"revision_sha256":saved["revision_sha256"],
                          "profile":"source-h264-aac-v1"}
        composition_options={**timeline_options,"profile":"vertical-crop-outline-h264-aac-v1",
                             "caption_revision":edited["revision"],"caption_sha256":edited["sha256"],
                             "template_id":None,"template_revision":None,"template_sha256":None}
        db=self.data/"cliplard.sqlite3"
        before=db.read_bytes()
        timeline_result=review("timeline",candidate,timeline_options)
        self.assertTrue(timeline_result["source_bytes_checked"])
        self.assertEqual(timeline_result["summary"]["duration_ms"],4000)
        composition=review("composition",candidate,composition_options)
        self.assertEqual(composition["summary"]["included_cue_count"],1)
        self.assertNotIn("Original generated fixture sentence.",json.dumps(composition))
        self.assertEqual(review("export",clip,{"verify_bytes":True})["summary"]["integrity"],"verified")
        # Change only output bytes: the timeline still describes eligible source
        # bytes, while the selected export no longer matches its recorded hash.
        self.output.write_bytes(b"x"*self.output.stat().st_size)
        self.assertEqual(review("export",clip,{"verify_bytes":False})["summary"]["integrity"],"not_checked")
        self.assertEqual(review("export",clip,{"verify_bytes":True})["summary"]["integrity"],"changed")
        self.assertEqual(review("timeline",candidate,timeline_options),timeline_result)
        self.source.write_bytes(b"x"*self.source.stat().st_size)
        for mode,options in (("timeline",timeline_options),("composition",composition_options)):
            with self.subTest(mode=mode),self.assertRaises(ValueError):
                review(mode,candidate,options)
        # Recorded lineage is not a fresh source check.
        recorded=review("export",clip,{"verify_bytes":False})
        self.assertFalse(recorded["source_bytes_checked"])
        self.assertTrue(recorded["summary"]["source_record_digest_matches"])
        self.assertEqual(db.read_bytes(),before)

    def test_calendar_review_does_not_reconcile_revoked_ambiguous_attempt(self):
        from cliplard.calendar_review import report as calendar_report
        from cliplard.export_review import report as export_report

        clip=self.process()
        did=self.draft(clip)
        with database(self.data) as conn:
            begin(conn,self.cid,did,expected_attempt=0,confirmed=True,clock=lambda:600)
            reconcile(conn,self.cid,did,attempt=1,expected_state="pending",outcome="ambiguous",
                      confirmed=True,clock=lambda:610)
            revoke_local_permission(conn,self.cid,self.source)
        db=self.data/"cliplard.sqlite3"
        before=db.read_bytes()
        calendar=calendar_report(self.data,self.cid,at_utc=700)
        self.assertEqual(calendar["counts"]["reconciliation_required"],1)
        item=calendar["items"][0]
        self.assertEqual(item["draft_id"],did)
        self.assertTrue(item["requires_reconciliation"])
        self.assertEqual(item["attempt_count"],1)
        for flag in ("retry_authorized","reconciliation_performed","dispatch_performed",
                     "platform_contacted","published","local_source_and_export_checked"):
            self.assertFalse(calendar[flag])
        self.assertEqual(calendar_report(self.data,self.other,at_utc=700)["total"],0)
        export=export_report(self.data,self.cid,clip,verify_bytes=True,clock=lambda:700)
        self.assertEqual(export["permission_record_status"],"revoked")
        self.assertEqual(export["integrity"],"verified")
        self.assertIn("permission_revoked",export["warnings"])
        self.assertEqual(db.read_bytes(),before)
        with database(self.data) as conn:
            self.assertEqual(status(conn,self.cid,did)["state"],"ambiguous")
            with self.assertRaises(ValueError):
                begin(conn,self.cid,did,expected_attempt=1,confirmed=True,clock=lambda:700)
            self.assertEqual(len(status(conn,self.cid,did)["attempts"]),1)

    def test_scheduler_review_preserves_interrupted_ownership_and_reservations(self):
        from cliplard.campaigns import update_campaign
        from cliplard import scheduler
        from cliplard.scheduler_readiness import report as scheduler_report

        with database(self.data) as conn:
            update_campaign(conn,self.cid,automation_mode="semi_automatic")
            set_paused(conn,self.cid,False)
        with database(self.data) as conn:
            scheduler.control(conn,"start",expected_revision=scheduler.status(conn)["revision"],
                              confirmed=True)
            with patch("cliplard.scheduler.automation_tick",side_effect=KeyboardInterrupt):
                with self.assertRaises(KeyboardInterrupt):
                    scheduler.tick(conn,lambda destination:self.sample,clock=lambda:30)
            # Model a durable reservation left by a different stopped worker.
            conn.execute("INSERT INTO media_slots VALUES ('fixture-retained','render',30)")
        db=self.data/"cliplard.sqlite3"
        before=db.read_bytes()
        result=scheduler_report(self.data,self.cid,at_utc=100000)
        self.assertEqual(result["supervisor"]["state"],"interrupted")
        self.assertTrue(result["supervisor"]["requires_stopped_confirmation"])
        self.assertIn("supervisor_not_ready",result["dispatch_blockers"])
        self.assertEqual(result["global_media_reservations"],1)
        self.assertEqual(result["global_unlinked_media_reservations"],1)
        for flag in ("dispatch_policy_matches","recovery_performed","dispatch_performed",
                     "process_liveness_verified","worker_started","launch_authorized"):
            self.assertFalse(result[flag])
        self.assertEqual(db.read_bytes(),before)
        with database(self.data) as conn:
            self.assertEqual(scheduler.tick(conn,lambda destination:self.sample,
                                            clock=lambda:100001)["outcome"],"inactive")
            revision=scheduler.status(conn)["revision"]
            with self.assertRaises(ValueError):
                scheduler.control(conn,"recover",expected_revision=revision)
            self.assertEqual(scheduler.control(conn,"recover",expected_revision=revision,
                                               confirmed=True)["state"],"stopped")
            self.assertEqual(len(list_slots(conn)),1)
        after=scheduler_report(self.data,self.cid,at_utc=100002)
        self.assertEqual(after["supervisor"]["state"],"stopped")
        self.assertEqual(after["global_media_reservations"],1)
        self.assertFalse(after["launch_authorized"])
