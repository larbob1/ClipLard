import hashlib
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from cliplard.migrations import SCHEMA_VERSION
from cliplard.campaigns import create_campaign,set_paused
from cliplard.clip_candidates import generate_candidates,review_candidate
from cliplard.eligibility import record_local_permission,revoke_local_permission
from cliplard.media_tools import MediaInfo
from cliplard.renderer import render_candidate,validate_output,_render
from cliplard.render_profiles import SOURCE,VERTICAL_CROP,VERTICAL_PAD,get_profile,VERTICAL_CROP_CAPTIONS,VERTICAL_PAD_CAPTIONS
from cliplard.storage import database,register_candidate
from cliplard.transcription import Transcript,Segment


def probe_payload(duration="2.0",codec="h264",width=320,height=180,sar="1:1"):
    return json.dumps({"format":{"duration":duration},"streams":[
        {"codec_type":"video","codec_name":codec,"width":width,"height":height,"sample_aspect_ratio":sar,
         "pix_fmt":"yuv420p","avg_frame_rate":"25/1"},
        {"codec_type":"audio","codec_name":"aac"}]}).encode()


class RendererTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name).resolve()
        self.data=self.root/"db"
        self.media=self.root/"source.mp4"
        self.media.write_bytes(b"synthetic fixture")
        self.output=self.root/"result.mp4"
        self.tool=self.root/"tool.exe"
        self.tool.touch()
        self.info=MediaInfo(2,320,180,25,True)

    def prepare(self,approved=True):
        with database(self.data) as conn:
            self.campaign=create_campaign(conn,"Test").id
            set_paused(conn,self.campaign,False)
            register_candidate(conn,self.media)
            conn.execute("INSERT INTO campaign_candidates VALUES (?,?)",(self.campaign,str(self.media)))
            record_local_permission(conn,self.campaign,self.media,"Synthetic fixture",now=10)
            digest=conn.execute("SELECT sha256 FROM local_permissions").fetchone()[0]
            transcript=Transcript("en",3000,(Segment(1000,3000,"Synthetic example."),))
            conn.execute("INSERT INTO transcripts VALUES (?,?,?,?,?,?,?,?,?,?)",
                ("test",self.campaign,str(self.media),digest,"test-provider","test",0,3000,11,
                 json.dumps(transcript.to_dict())))
        with database(self.data) as conn:
            self.candidate=generate_candidates(conn,self.campaign,"test",clock=lambda:12,
                min_ms=1000,max_ms=3000,target_ms=2000)[0]["id"]
        if approved:
            with database(self.data) as conn:
                review_candidate(conn,self.campaign,self.candidate,"approved",clock=lambda:13)

    def render(self,profile=SOURCE):
        with database(self.data) as conn:
            return render_candidate(conn,self.campaign,self.candidate,self.output,self.tool,self.tool,profile=profile,clock=lambda:14)

    def synthetic_render(self,tool,snapshot,output,start,end,*,profile=SOURCE):
        self.assertNotEqual(snapshot,self.media)
        self.assertEqual(snapshot.read_bytes(),self.media.read_bytes())
        self.assertEqual((start,end),(1000,3000))
        output.write_bytes(b"synthetic output")

    def mocks(self):
        from contextlib import ExitStack
        stack=ExitStack()
        stack.enter_context(patch("cliplard.renderer.probe_snapshot",return_value=MediaInfo(4,320,180,25,True)))
        stack.enter_context(patch("cliplard.renderer._render",side_effect=self.synthetic_render))
        stack.enter_context(patch("cliplard.renderer.validate_output",return_value=self.info))
        stack.enter_context(patch("cliplard.renderer._run",return_value=b""))
        return stack

    def test_export_and_no_overwrite(self):
        self.prepare()
        with self.mocks():
            result=self.render()
            self.assertEqual(result["sha256"],hashlib.sha256(b"synthetic output").hexdigest())
            self.assertEqual(self.output.read_bytes(),b"synthetic output")
            with self.assertRaises(ValueError):
                self.render()
        self.assertEqual(list(self.root.glob(".cliplard-render-*")),[])

    def test_pending_candidate_blocked(self):
        self.prepare(False)
        with self.mocks(),self.assertRaises(ValueError):
            self.render()
        self.assertFalse(self.output.exists())

    def test_revocation_during_render(self):
        self.prepare()
        def revoke(*args,**kwargs):
            self.synthetic_render(*args,**kwargs)
            with database(self.data) as other:
                revoke_local_permission(other,self.campaign,self.media)
        with self.mocks(),patch("cliplard.renderer._render",side_effect=revoke),self.assertRaises(ValueError):
            self.render()
        self.assertFalse(self.output.exists())
        self.assertEqual(list(self.root.glob(".cliplard-render-*")),[])

    def test_destination_race_does_not_overwrite(self):
        self.prepare()
        def collide(*args,**kwargs):
            self.synthetic_render(*args,**kwargs)
            self.output.write_bytes(b"existing")
        with self.mocks(),patch("cliplard.renderer._render",side_effect=collide),self.assertRaises(FileExistsError):
            self.render()
        self.assertEqual(self.output.read_bytes(),b"existing")

    def test_metadata_validation(self):
        self.output.write_bytes(b"test")
        for payload in (probe_payload("4.0"),probe_payload(codec="hevc")):
            with patch("cliplard.renderer._run",return_value=payload),self.assertRaises(ValueError):
                validate_output(self.tool,self.output,2)
        with patch("cliplard.renderer._run",return_value=probe_payload()):
            self.assertEqual(validate_output(self.tool,self.output,2),self.info)

    def test_fixed_command_range_and_codecs(self):
        with patch("cliplard.renderer._run") as run:
            _render(self.tool,self.media,self.output,1000,3000)
            args=run.call_args.args[0]
            for flag,value in (("-ss","1.000"),("-t","2.000"),("-c:v","libx264"),("-c:a","aac")):
                self.assertEqual(args[args.index(flag)+1],value)
            self.assertIn("-n",args)

    def test_output_validation_failure_cleans_staging(self):
        self.prepare()
        with self.mocks(),patch("cliplard.renderer.validate_output",side_effect=ValueError("test")),self.assertRaises(ValueError):
            self.render()
        self.assertFalse(self.output.exists())
        self.assertEqual(list(self.root.glob(".cliplard-render-*")),[])

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"),"Native media tools unavailable")
    def test_native_synthetic_render(self):
        ffmpeg=Path(shutil.which("ffmpeg")).absolute()
        ffprobe=Path(shutil.which("ffprobe")).absolute()
        # Generated fixture only; no downloads, user media or real transcription.
        subprocess.run([str(ffmpeg),"-hide_banner","-v","error","-y",
            "-f","lavfi","-i","color=c=blue:s=320x180:r=25",
            "-f","lavfi","-i","sine=frequency=440:sample_rate=48000",
            "-t","4","-c:v","libx264","-pix_fmt","yuv420p","-c:a","aac",str(self.media)],
            check=True,timeout=30,stdin=subprocess.DEVNULL)
        self.prepare()
        with database(self.data) as conn:
            result=render_candidate(conn,self.campaign,self.candidate,self.output,ffmpeg,ffprobe,clock=lambda:14)
        self.assertAlmostEqual(result["media"]["duration_seconds"],2,delta=.25)
        self.assertTrue(result["media"]["has_audio"])
        self.assertEqual(result["sha256"],hashlib.sha256(self.output.read_bytes()).hexdigest())

    def test_library_persistence_and_integrity(self):
        from cliplard.clip_library import list_clips,verify_clip
        self.prepare()
        with self.mocks():
            result=self.render()
        with database(self.data) as conn:
            rows=list_clips(conn,self.campaign)
            self.assertEqual(len(rows),1)
            self.assertEqual(rows[0]["id"],result["clip_id"])
            self.assertEqual(rows[0]["state"],"exported")
            verified=verify_clip(conn,self.campaign,result["clip_id"],clock=lambda:15)
            self.assertEqual(verified["integrity"],"verified")
            self.assertTrue(verified["local_processing_eligible"])
        self.output.write_bytes(b"modified output!")
        with database(self.data) as conn:
            self.assertEqual(verify_clip(conn,self.campaign,result["clip_id"],clock=lambda:15)["integrity"],"changed")
        self.output.unlink()
        with database(self.data) as conn:
            self.assertEqual(verify_clip(conn,self.campaign,result["clip_id"],clock=lambda:15)["integrity"],"missing")

    def test_library_revocation_does_not_delete_file(self):
        from cliplard.clip_library import verify_clip
        self.prepare()
        with self.mocks():
            result=self.render()
        with database(self.data) as conn:
            revoke_local_permission(conn,self.campaign,self.media)
        with database(self.data) as conn:
            checked=verify_clip(conn,self.campaign,result["clip_id"],clock=lambda:15)
            self.assertEqual(checked["integrity"],"verified")
            self.assertFalse(checked["local_processing_eligible"])
            self.assertTrue(self.output.exists())

    def test_export_collision_journal_is_failed(self):
        from cliplard.clip_library import list_clips
        self.prepare()
        def collide(*args,**kwargs):
            self.synthetic_render(*args,**kwargs)
            self.output.write_bytes(b"existing")
        with self.mocks(),patch("cliplard.renderer._render",side_effect=collide),self.assertRaises(FileExistsError):
            self.render()
        with database(self.data) as conn:
            self.assertEqual(list_clips(conn,self.campaign)[0]["state"],"failed")
        self.assertEqual(self.output.read_bytes(),b"existing")

    def test_interrupted_finalization_stays_prepared(self):
        from cliplard.clip_library import list_clips,verify_clip
        self.prepare()
        with self.mocks(),patch("cliplard.renderer.mark_export",side_effect=RuntimeError("synthetic interruption")),self.assertRaises(RuntimeError):
            self.render()
        self.assertTrue(self.output.exists())
        with database(self.data) as conn:
            row=list_clips(conn,self.campaign)[0]
            self.assertEqual(row["state"],"prepared")
            checked=verify_clip(conn,self.campaign,row["id"],clock=lambda:15)
            self.assertEqual(checked["integrity"],"verified")
            self.assertFalse(checked["local_processing_eligible"])

    def test_library_campaign_scope(self):
        from cliplard.clip_library import list_clips,verify_clip
        self.prepare()
        with self.mocks():
            result=self.render()
        with database(self.data) as conn:
            other=create_campaign(conn,"Other").id
        with database(self.data) as conn:
            self.assertEqual(list_clips(conn,other),[])
            with self.assertRaises(ValueError):
                verify_clip(conn,other,result["clip_id"],clock=lambda:15)

    def test_v9_upgrade(self):
        self.prepare()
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
            conn.execute("DROP TABLE transcription_cache")
            conn.execute("DROP TABLE transcription_cache_stats")
            conn.execute("DROP TABLE campaign_model_preferences")
            conn.execute("DROP TABLE local_models")
            conn.execute("DROP TABLE long_transcription_windows")
            conn.execute("DROP TABLE long_transcription_runs")
            conn.execute("DROP TABLE inspection_runs")
            conn.execute("DROP TABLE highlight_deferrals")
            conn.execute("DROP TABLE transcription_runs")
            conn.execute("DROP TABLE transcription_policies")
            conn.execute("DROP TABLE render_runs")
            conn.execute("DROP TABLE render_policies")
            conn.execute("DROP TABLE highlight_runs")
            conn.execute("DROP TABLE workflow_policies")
            conn.execute("DROP TABLE media_tasks")
            conn.execute("DROP TABLE crop_plans")
            conn.execute("DROP TABLE media_slots")
            conn.execute("DROP TABLE rendered_clips")
            conn.execute("DROP TABLE IF EXISTS synthetic_learning_revisions")
            conn.execute("PRAGMA user_version=9")
        with database(self.data) as conn:
            self.assertEqual(conn.execute("PRAGMA user_version").fetchone()[0],SCHEMA_VERSION)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM clip_candidates").fetchone()[0],1)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM rendered_clips").fetchone()[0],0)

    def test_vertical_fixed_filters(self):
        for profile,expected in ((VERTICAL_CROP,"crop="),(VERTICAL_PAD,"pad=1080:1920")):
            with self.subTest(profile=profile),patch("cliplard.renderer._run") as run:
                _render(self.tool,self.media,self.output,1000,3000,profile=profile)
                args=run.call_args.args[0]
                self.assertEqual(args[args.index("-vf")+1],get_profile(profile).filtergraph)
                self.assertIn(expected,get_profile(profile).filtergraph)
        with self.assertRaises(ValueError):
            get_profile("arbitrary-filter")

    def test_vertical_metadata_validation(self):
        self.output.write_bytes(b"fixture")
        for profile in (VERTICAL_CROP,VERTICAL_PAD):
            for width,height,sar in ((1920,1080,"1:1"),(1080,1920,"2:1")):
                with patch("cliplard.renderer._run",return_value=probe_payload(width=width,height=height,sar=sar)):
                    with self.assertRaises(ValueError):
                        validate_output(self.tool,self.output,2,profile=profile)
            with patch("cliplard.renderer._run",return_value=probe_payload(width=1080,height=1920)):
                result=validate_output(self.tool,self.output,2,profile=profile)
                self.assertEqual((result.width,result.height),(1080,1920))

    def test_vertical_profile_persisted(self):
        from cliplard.clip_library import list_clips
        self.prepare()
        with self.mocks(),patch("cliplard.renderer.validate_output",return_value=MediaInfo(2,1080,1920,25,True)):
            result=self.render(VERTICAL_PAD)
        self.assertEqual(result["profile"],VERTICAL_PAD)
        with database(self.data) as conn:
            row=list_clips(conn,self.campaign)[0]
            self.assertEqual(row["profile"],VERTICAL_PAD)
            self.assertEqual((row["width"],row["height"]),(1080,1920))

    def test_invalid_profile_never_invokes_tools(self):
        self.prepare()
        with patch("cliplard.renderer._run") as run:
            with self.assertRaises(ValueError):
                self.render("unknown")
            run.assert_not_called()
        self.assertFalse(self.output.exists())

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"),"Native media tools unavailable")
    def test_native_vertical_profiles(self):
        ffmpeg=Path(shutil.which("ffmpeg")).absolute()
        ffprobe=Path(shutil.which("ffprobe")).absolute()
        subprocess.run([str(ffmpeg),"-v","error","-y","-f","lavfi","-i","testsrc2=size=320x180:rate=25",
            "-f","lavfi","-i","sine=frequency=440:sample_rate=48000","-t","4",
            "-c:v","libx264","-pix_fmt","yuv420p","-c:a","aac",str(self.media)],
            check=True,timeout=30,stdin=subprocess.DEVNULL)
        self.prepare()
        for profile in (VERTICAL_CROP,VERTICAL_PAD):
            with self.subTest(profile=profile):
                output=self.root/(profile+".mp4")
                with database(self.data) as conn:
                    result=render_candidate(conn,self.campaign,self.candidate,output,ffmpeg,ffprobe,
                                            profile=profile,clock=lambda:14)
                self.assertEqual((result["media"]["width"],result["media"]["height"]),(1080,1920))
                self.assertEqual(result["profile"],profile)

    def test_caption_profile_burns_and_persists(self):
        from cliplard.clip_library import list_clips
        self.prepare()
        def burn(tool,base,output,payload,*,encoder="libx264"):
            self.assertEqual(base.read_bytes(),b"synthetic output")
            self.assertIn(b"0:00:00.00,0:00:02.00",payload)
            self.assertIn(b"Synthetic example.",payload)
            output.write_bytes(b"captioned output")
        with self.mocks(),patch("cliplard.renderer.validate_output",return_value=MediaInfo(2,1080,1920,25,True)),patch("cliplard.renderer._burn_captions",side_effect=burn):
            result=self.render(VERTICAL_CROP_CAPTIONS)
        self.assertEqual(len(result["caption_sha256"]),64)
        with database(self.data) as conn:
            self.assertEqual(list_clips(conn,self.campaign)[0]["profile"],VERTICAL_CROP_CAPTIONS)
            self.assertEqual(list_clips(conn,self.campaign)[0]["caption_sha256"],result["caption_sha256"])
        self.assertEqual(self.output.read_bytes(),b"captioned output")

    def test_burn_failure_no_export(self):
        self.prepare()
        with self.mocks(),patch("cliplard.renderer.validate_output",return_value=MediaInfo(2,1080,1920,25,True)),patch("cliplard.renderer._burn_captions",side_effect=ValueError("libass missing")):
            with self.assertRaises(ValueError):
                self.render(VERTICAL_PAD_CAPTIONS)
        self.assertFalse(self.output.exists())
        self.assertEqual(list(self.root.glob(".cliplard-render-*")),[])

    def test_burn_command_uses_constant_relative_filename(self):
        from cliplard.renderer import _burn_captions
        with patch("cliplard.renderer._run") as run:
            _burn_captions(self.tool,self.media,self.output,b"fixture")
            args=run.call_args.args[0]
            self.assertEqual(args[args.index("-vf")+1],"ass=filename=captions.ass")
            self.assertEqual(run.call_args.kwargs["cwd"],self.root)
            self.assertEqual((self.root/"captions.ass").read_bytes(),b"fixture")

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"),"Native media tools unavailable")
    def test_native_caption_profiles(self):
        ffmpeg=Path(shutil.which("ffmpeg")).absolute()
        ffprobe=Path(shutil.which("ffprobe")).absolute()
        filters=subprocess.run([str(ffmpeg),"-hide_banner","-filters"],capture_output=True,timeout=10,check=True)
        if b" ass " not in filters.stdout:
            self.skipTest("libass filter unavailable")
        subprocess.run([str(ffmpeg),"-v","error","-y","-f","lavfi","-i","color=c=blue:s=320x180:r=25",
            "-f","lavfi","-i","sine=frequency=440:sample_rate=48000","-t","4",
            "-c:v","libx264","-pix_fmt","yuv420p","-c:a","aac",str(self.media)],
            check=True,timeout=30,stdin=subprocess.DEVNULL)
        self.prepare()
        for profile in (VERTICAL_CROP_CAPTIONS,VERTICAL_PAD_CAPTIONS):
            with database(self.data) as conn:
                output=self.root/(profile+".mp4")
                result=render_candidate(conn,self.campaign,self.candidate,output,ffmpeg,ffprobe,
                    profile=profile,clock=lambda:14)
            self.assertEqual((result["media"]["width"],result["media"]["height"]),(1080,1920))
            self.assertEqual(len(result["caption_sha256"]),64)

    def interrupted(self):
        from cliplard.clip_library import list_clips
        self.prepare()
        with self.mocks(),patch("cliplard.renderer.mark_export",side_effect=RuntimeError("interrupted")),self.assertRaises(RuntimeError):
            self.render()
        with database(self.data) as conn:
            return list_clips(conn,self.campaign)[0]

    def test_active_lease_blocks_reconciliation(self):
        from cliplard.clip_library import reconcile_export
        row=self.interrupted()
        with database(self.data) as conn:
            with self.assertRaises(ValueError):
                reconcile_export(conn,self.campaign,row["id"],"adopt",confirmed=True,clock=lambda:15)
        self.assertTrue(self.output.exists())

    def test_expired_export_adoption(self):
        from cliplard.clip_library import reconcile_export,verify_clip
        row=self.interrupted()
        with database(self.data) as conn:
            with self.assertRaises(ValueError):
                reconcile_export(conn,self.campaign,row["id"],"adopt",clock=lambda:315)
            result=reconcile_export(conn,self.campaign,row["id"],"adopt",confirmed=True,clock=lambda:315)
            self.assertEqual(result["state"],"exported")
            self.assertTrue(verify_clip(conn,self.campaign,row["id"],clock=lambda:316)["local_processing_eligible"])
        self.assertEqual(self.output.read_bytes(),b"synthetic output")

    def test_missing_export_abandon_and_stale_worker_fenced(self):
        from cliplard.clip_library import reconcile_export,require_export_owner
        row=self.interrupted()
        with database(self.data) as conn:
            token=conn.execute("SELECT export_token FROM rendered_clips WHERE id=?",(row["id"],)).fetchone()[0]
        self.output.unlink()
        with database(self.data) as conn:
            result=reconcile_export(conn,self.campaign,row["id"],"abandon",confirmed=True,clock=lambda:315)
            self.assertEqual(result["state"],"failed")
            with conn:
                conn.execute("BEGIN IMMEDIATE")
                with self.assertRaises(ValueError):
                    require_export_owner(conn,row["id"],token,now=316)
        with self.mocks():
            with database(self.data) as conn:
                retry=render_candidate(conn,self.campaign,self.candidate,self.output,self.tool,self.tool,clock=lambda:316)
                self.assertNotEqual(retry["clip_id"],row["id"])

    def test_modified_export_cannot_be_adopted_or_abandoned(self):
        from cliplard.clip_library import reconcile_export
        row=self.interrupted()
        self.output.write_bytes(b"modified")
        with database(self.data) as conn:
            for action in ("adopt","abandon"):
                with self.assertRaises(ValueError):
                    reconcile_export(conn,self.campaign,row["id"],action,confirmed=True,clock=lambda:315)
        self.assertEqual(self.output.read_bytes(),b"modified")

    def test_revoked_export_cannot_be_adopted(self):
        from cliplard.clip_library import reconcile_export
        row=self.interrupted()
        with database(self.data) as conn:
            revoke_local_permission(conn,self.campaign,self.media)
        with database(self.data) as conn:
            with self.assertRaises(ValueError):
                reconcile_export(conn,self.campaign,row["id"],"adopt",confirmed=True,clock=lambda:315)

    def test_v10_upgrade_preserves_render_history(self):
        self.prepare()
        with self.mocks():
            result=self.render()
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
            conn.execute("DROP TABLE transcription_cache")
            conn.execute("DROP TABLE transcription_cache_stats")
            conn.execute("DROP TABLE campaign_model_preferences")
            conn.execute("DROP TABLE local_models")
            conn.execute("DROP TABLE long_transcription_windows")
            conn.execute("DROP TABLE long_transcription_runs")
            conn.execute("DROP TABLE inspection_runs")
            conn.execute("DROP TABLE highlight_deferrals")
            conn.execute("DROP TABLE transcription_runs")
            conn.execute("DROP TABLE transcription_policies")
            conn.execute("DROP TABLE render_runs")
            conn.execute("DROP TABLE render_policies")
            conn.execute("DROP TABLE highlight_runs")
            conn.execute("DROP TABLE workflow_policies")
            conn.execute("DROP TABLE media_tasks")
            conn.execute("DROP TABLE crop_plans")
            conn.execute("DROP TABLE media_slots")
            for name in ("crop_plan_sha256","caption_sha256","export_token","export_until","reconciled_at"):
                conn.execute("ALTER TABLE rendered_clips DROP COLUMN "+name)
            conn.execute("DROP TABLE IF EXISTS synthetic_learning_revisions")
            conn.execute("PRAGMA user_version=10")
        with database(self.data) as conn:
            self.assertEqual(conn.execute("PRAGMA user_version").fetchone()[0],SCHEMA_VERSION)
            self.assertEqual(conn.execute("SELECT state,caption_sha256 FROM rendered_clips WHERE id=?",
                                          (result["clip_id"],)).fetchone(),("exported",None))

    def test_nvenc_actual_profile_persisted(self):
        from cliplard.clip_library import list_clips
        self.prepare()
        with self.mocks(),patch("cliplard.hardware.inspect_encoders",return_value={"libx264_listed":True,"h264_nvenc_listed":True}),patch("cliplard.hardware.probe_nvenc",return_value="preflight_passed"):
            result=self.render("source-nvenc-aac-v1")
        self.assertEqual(result["encoder"],"h264_nvenc")
        self.assertFalse(result["cpu_fallback_used"])
        with database(self.data) as conn:
            self.assertEqual(list_clips(conn,self.campaign)[0]["profile"],"source-nvenc-aac-v1")

    def test_nvenc_preflight_fallback_records_actual_cpu_profile(self):
        from cliplard.clip_library import list_clips
        self.prepare()
        with self.mocks(),patch("cliplard.hardware.inspect_encoders",return_value={"libx264_listed":True,"h264_nvenc_listed":False}):
            with database(self.data) as conn:
                result=render_candidate(conn,self.campaign,self.candidate,self.output,self.tool,self.tool,
                    profile="source-nvenc-aac-v1",allow_cpu_fallback=True,clock=lambda:14)
        self.assertEqual(result["requested_profile"],"source-nvenc-aac-v1")
        self.assertTrue(result["cpu_fallback_used"])
        self.assertEqual(result["profile"],SOURCE)
        with database(self.data) as conn:
            self.assertEqual(list_clips(conn,self.campaign)[0]["profile"],SOURCE)

    def test_nvenc_runtime_failure_not_silently_retried(self):
        self.prepare()
        with self.mocks(),patch("cliplard.hardware.inspect_encoders",return_value={"libx264_listed":True,"h264_nvenc_listed":True}),patch("cliplard.hardware.probe_nvenc",return_value="preflight_passed"),patch("cliplard.renderer._render",side_effect=ValueError("runtime failure")) as render:
            with database(self.data) as conn:
                with self.assertRaises(ValueError):
                    render_candidate(conn,self.campaign,self.candidate,self.output,self.tool,self.tool,
                        profile="source-nvenc-aac-v1",allow_cpu_fallback=True,clock=lambda:14)
            self.assertEqual(render.call_count,1)
        self.assertFalse(self.output.exists())
