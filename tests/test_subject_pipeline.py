import hashlib
import json
from pathlib import Path
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock,patch

from cliplard.subject_detector import LocalCascade
from cliplard.subject_pipeline import sample_dimensions,sample_frame,preview_crop
from cliplard.crop_planner import SubjectBox
from cliplard.media_tools import MediaInfo
from cliplard.storage import database,register_candidate
from cliplard.campaigns import create_campaign,set_paused
from cliplard.eligibility import record_local_permission,revoke_local_permission
from cliplard.clip_candidates import generate_candidates,review_candidate
from cliplard.transcription import Transcript,Segment


class SubjectTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name).resolve()
        self.model=self.root/"cascade.xml"
        self.model.write_bytes(b"synthetic cascade")
        self.tool=self.root/"ffmpeg.exe"
        self.tool.touch()
        self.source=self.root/"source.mp4"
        self.source.write_bytes(b"synthetic source")
        self.data=self.root/"db"

    def test_sample_dimensions(self):
        self.assertEqual(sample_dimensions(1920,1080),(480,270))
        self.assertEqual(sample_dimensions(1080,1920),(270,480))
        with self.assertRaises(ValueError):
            sample_dimensions(16384,32)

    def test_fixed_frame_command_and_length(self):
        with patch("cliplard.subject_pipeline._run",return_value=bytes(320*180)) as run:
            self.assertEqual(len(sample_frame(self.tool,self.source,1250,320,180)),57600)
            args=run.call_args.args[0]
            self.assertEqual(args[args.index("-ss")+1],"1.250")
            self.assertIn("-noautorotate",args)
            self.assertEqual(args[args.index("-frames:v")+1],"1")
        with patch("cliplard.subject_pipeline._run",return_value=b"short"):
            with self.assertRaises(ValueError):
                sample_frame(self.tool,self.source,0,320,180)

    def test_lazy_cascade_and_normalized_boxes(self):
        engine=Mock()
        engine.empty.return_value=False
        engine.detectMultiScale.return_value=[(32,18,64,36)]
        factory=Mock(return_value=engine)
        numpy=Mock()
        with patch.dict("sys.modules",{"cv2":SimpleNamespace(CascadeClassifier=factory),"numpy":numpy}):
            detector=LocalCascade(self.model)
            factory.assert_not_called()
            result=detector.detect(bytes(320*180),320,180)
            self.assertEqual(result,(SubjectBox(.1,.1,.2,.2,1.0),))
            self.assertEqual(detector.model_sha256,hashlib.sha256(self.model.read_bytes()).hexdigest())
            self.assertFalse(Path(factory.call_args.args[0]).exists())

    def test_invalid_detector_output(self):
        detector=LocalCascade(self.model)
        detector._engine=Mock()
        detector._numpy=Mock()
        detector._engine.detectMultiScale.return_value=[(310,0,40,40)]
        with self.assertRaises(ValueError):
            detector.detect(bytes(320*180),320,180)
        with self.assertRaises(ValueError):
            detector.detect(b"",320,180)

    def prepare(self,approved=True):
        with database(self.data) as conn:
            self.campaign=create_campaign(conn,"Example").id
            set_paused(conn,self.campaign,False)
            register_candidate(conn,self.source)
            conn.execute("INSERT INTO campaign_candidates VALUES (?,?)",(self.campaign,str(self.source)))
            record_local_permission(conn,self.campaign,self.source,"Synthetic",now=10)
            digest=conn.execute("SELECT sha256 FROM local_permissions").fetchone()[0]
            t=Transcript("en",6000,(Segment(1000,5000,"Synthetic example."),))
            conn.execute("INSERT INTO transcripts VALUES (?,?,?,?,?,?,?,?,?,?)",
                ("test",self.campaign,str(self.source),digest,"fixture-test","test",0,6000,11,json.dumps(t.to_dict())))
        with database(self.data) as conn:
            self.candidate=generate_candidates(conn,self.campaign,"test",clock=lambda:12,
                min_ms=1000,max_ms=6000,target_ms=4000)[0]["id"]
        if approved:
            with database(self.data) as conn:
                review_candidate(conn,self.campaign,self.candidate,"approved",clock=lambda:13)

    def detector(self):
        return SimpleNamespace(name="opencv-cascade-v1",simulated=False,model_sha256="a"*64,
            detect=Mock(return_value=(SubjectBox(.8,.2,.1,.2,1),)))

    def preview(self,detector):
        with database(self.data) as conn:
            return preview_crop(conn,self.campaign,self.candidate,self.tool,self.tool,detector,clock=lambda:14)

    def test_verified_preview_and_relative_times(self):
        self.prepare()
        def frame(tool,snapshot,at_ms,w,h,**kwargs):
            self.assertNotEqual(snapshot,self.source)
            self.assertEqual(snapshot.read_bytes(),self.source.read_bytes())
            return bytes(w*h)
        with patch("cliplard.subject_pipeline.probe_snapshot",return_value=MediaInfo(6,1920,1080,25,True)),patch("cliplard.subject_pipeline.sample_frame",side_effect=frame) as sample:
            result=self.preview(self.detector())
        self.assertEqual([c.args[2] for c in sample.call_args_list],[1000,3000])
        self.assertEqual([p["time_ms"] for p in result["points"]],[0,2000])
        self.assertEqual(result["samples_with_subject"],2)
        self.assertNotIn("boxes",result)
        self.assertFalse(result["publishing_enabled"])

    def test_pending_candidate_never_samples(self):
        self.prepare(False)
        with patch("cliplard.subject_pipeline.sample_frame") as sample:
            with self.assertRaises(ValueError):
                self.preview(self.detector())
            sample.assert_not_called()

    def test_revocation_during_detection_blocks_preview(self):
        self.prepare()
        detector=self.detector()
        def revoke(*args):
            with database(self.data) as conn:
                revoke_local_permission(conn,self.campaign,self.source)
            return ()
        detector.detect.side_effect=revoke
        with patch("cliplard.subject_pipeline.probe_snapshot",return_value=MediaInfo(6,1920,1080,25,True)),patch("cliplard.subject_pipeline.sample_frame",return_value=bytes(480*270)):
            with self.assertRaises(ValueError):
                self.preview(detector)

    def make_plan(self):
        from cliplard.crop_plans import generate_plan
        with patch("cliplard.subject_pipeline.probe_snapshot",return_value=MediaInfo(6,1920,1080,25,True)),patch("cliplard.subject_pipeline.sample_frame",return_value=bytes(480*270)):
            with database(self.data) as conn:
                return generate_plan(conn,self.campaign,self.candidate,self.tool,self.tool,self.detector(),clock=lambda:14)

    def test_crop_plan_persistence_and_deduplication(self):
        from cliplard.crop_plans import list_plans
        self.prepare()
        first=self.make_plan()
        self.assertEqual(first,self.make_plan())
        with database(self.data) as conn:
            self.assertEqual(list_plans(conn,self.campaign,self.candidate,clock=lambda:15),[first])

    def test_crop_plan_tampering_blocked(self):
        from cliplard.crop_plans import read_plan
        from cliplard.clip_candidates import load_approved_candidate
        self.prepare()
        plan=self.make_plan()
        with database(self.data) as conn:
            conn.execute("UPDATE crop_plans SET payload_json='{}' WHERE id=?",(plan["id"],))
        with database(self.data) as conn:
            row=load_approved_candidate(conn,self.campaign,self.candidate,clock=lambda:15)
            with self.assertRaises(ValueError):
                read_plan(conn,self.campaign,row,plan["id"])

    def test_dynamic_filter_numeric_and_bounded(self):
        from cliplard.crop_plans import FIELDS,filtergraph
        from cliplard.clip_candidates import load_approved_candidate
        self.prepare()
        plan=self.make_plan()
        plan={k:plan[k] for k in FIELDS}
        with database(self.data) as conn:
            row=load_approved_candidate(conn,self.campaign,self.candidate,clock=lambda:15)
        plan["points"][0]["x"]=0
        plan["points"][1]["x"]=600
        graph=filtergraph(plan,row)
        self.assertIn("clip((t-0.000)/2.000,0,1)",graph)
        self.assertIn("scale=1080:1920",graph)
        plan["points"][0]["x"]=99999
        with self.assertRaises(ValueError):
            filtergraph(plan,row)

    def test_dynamic_render_records_plan_digest(self):
        from cliplard.renderer import render_candidate
        from cliplard.render_profiles import DYNAMIC
        from cliplard.clip_library import list_clips
        self.prepare()
        plan=self.make_plan()
        output=self.root/"result.mp4"
        def render(tool,snapshot,destination,row,stored,*,encoder="libx264"):
            self.assertEqual(stored["points"],plan["points"])
            destination.write_bytes(b"synthetic output")
        with patch("cliplard.renderer.probe_snapshot",return_value=MediaInfo(6,1920,1080,25,True)),patch("cliplard.renderer.validate_dynamic_source"),patch("cliplard.renderer._render_dynamic",side_effect=render),patch("cliplard.renderer.validate_output",return_value=MediaInfo(4,1080,1920,25,True)),patch("cliplard.renderer._run",return_value=b""):
            with database(self.data) as conn:
                result=render_candidate(conn,self.campaign,self.candidate,output,self.tool,self.tool,
                    profile=DYNAMIC,crop_plan_id=plan["id"],clock=lambda:15)
        self.assertEqual(result["crop_plan_sha256"],plan["sha256"])
        with database(self.data) as conn:
            self.assertEqual(list_clips(conn,self.campaign)[0]["crop_plan_sha256"],plan["sha256"])

    def test_invalid_plan_listing_and_cli_dispatch(self):
        from cliplard.crop_plans import list_plans
        from cliplard.__main__ import main
        import io
        from contextlib import redirect_stdout
        self.prepare()
        plan=self.make_plan()
        with database(self.data) as conn:
            conn.execute("UPDATE crop_plans SET payload_json='{}' WHERE id=?",(plan["id"],))
        with database(self.data) as conn:
            with self.assertRaises(ValueError):
                list_plans(conn,self.campaign,self.candidate,clock=lambda:15)
            expected=[{"id":plan["id"],"status":"invalid_or_stale"}]
            self.assertEqual(list_plans(conn,self.campaign,self.candidate,
                                        include_invalid=True,clock=lambda:15),expected)
        with patch("cliplard.__main__.list_plans",return_value=expected) as listing, \
                patch("cliplard.__main__.sample_media") as sample, redirect_stdout(io.StringIO()):
            main(["--data-dir",str(self.data),"crop-plans-list",self.campaign,self.candidate,"--include-invalid"])
            self.assertTrue(listing.call_args.kwargs["include_invalid"])
            sample.assert_not_called()

    def test_dynamic_library_checks_linked_plan_integrity(self):
        from cliplard.clip_library import record_prepared,mark_export,verify_clip,reconcile_export
        from cliplard.clip_candidates import load_approved_candidate
        from cliplard.render_profiles import DYNAMIC
        self.prepare()
        plan=self.make_plan()
        output=self.root/"library.mp4"
        output.write_bytes(b"synthetic output")
        pending=self.root/"pending.mp4"
        pending.write_bytes(output.read_bytes())
        digest=hashlib.sha256(output.read_bytes()).hexdigest()
        info=MediaInfo(4,1080,1920,25,True)
        with database(self.data) as conn:
            row=load_approved_candidate(conn,self.campaign,self.candidate,clock=lambda:15)
            clip=record_prepared(conn,row,output,digest,output.stat().st_size,info,now=15,
                                 profile=DYNAMIC,crop_plan_sha256=plan["sha256"])
            mark_export(conn,clip,"exported")
            prepared=record_prepared(conn,row,pending,digest,pending.stat().st_size,info,now=15,
                                     profile=DYNAMIC,crop_plan_sha256=plan["sha256"])
        with database(self.data) as conn:
            self.assertTrue(verify_clip(conn,self.campaign,clip,clock=lambda:16)["local_processing_eligible"])
            conn.execute("UPDATE crop_plans SET payload_json='{}' WHERE id=?",(plan["id"],))
        with database(self.data) as conn:
            report=verify_clip(conn,self.campaign,clip,clock=lambda:17)
            self.assertEqual(report["integrity"],"verified")
            self.assertFalse(report["local_processing_eligible"])
            with self.assertRaises(ValueError):
                reconcile_export(conn,self.campaign,prepared,"adopt",confirmed=True,clock=lambda:17)
            with self.assertRaises(ValueError):
                record_prepared(conn,row,self.root/"new.mp4",digest,output.stat().st_size,info,
                                now=17,profile=DYNAMIC,crop_plan_sha256=plan["sha256"])
            self.assertEqual(conn.execute("SELECT state FROM rendered_clips WHERE id=?",(prepared,)).fetchone()[0],"prepared")

    def test_dynamic_requires_plan_and_current_approval(self):
        from cliplard.renderer import render_candidate
        from cliplard.render_profiles import DYNAMIC
        self.prepare()
        plan=self.make_plan()
        output=self.root/"result.mp4"
        with database(self.data) as conn:
            with self.assertRaises(ValueError):
                render_candidate(conn,self.campaign,self.candidate,output,self.tool,self.tool,profile=DYNAMIC,clock=lambda:15)
            review_candidate(conn,self.campaign,self.candidate,"rejected",clock=lambda:15)
        with database(self.data) as conn:
            with self.assertRaises(ValueError):
                render_candidate(conn,self.campaign,self.candidate,output,self.tool,self.tool,profile=DYNAMIC,crop_plan_id=plan["id"],clock=lambda:16)
        self.assertFalse(output.exists())

    def test_dynamic_caption_profiles_preserve_both_digests(self):
        from cliplard.renderer import render_candidate
        from cliplard.render_profiles import DYNAMIC_OUTLINE
        from cliplard.clip_library import list_clips
        self.prepare()
        plan=self.make_plan()
        output=self.root/"captioned.mp4"
        def base(tool,snapshot,destination,row,stored,*,encoder):
            destination.write_bytes(b"base")
        def burn(tool,intermediate,destination,payload,*,encoder):
            self.assertIn(b"Synthetic example.",payload)
            self.assertEqual(intermediate.read_bytes(),b"base")
            destination.write_bytes(b"captioned")
        with patch("cliplard.renderer.probe_snapshot",return_value=MediaInfo(6,1920,1080,25,True)),patch("cliplard.renderer.validate_dynamic_source"),patch("cliplard.renderer._render_dynamic",side_effect=base),patch("cliplard.renderer._burn_captions",side_effect=burn),patch("cliplard.renderer.validate_output",return_value=MediaInfo(4,1080,1920,25,True)),patch("cliplard.renderer._run",return_value=b""):
            with database(self.data) as conn:
                result=render_candidate(conn,self.campaign,self.candidate,output,self.tool,self.tool,
                    profile=DYNAMIC_OUTLINE,crop_plan_id=plan["id"],clock=lambda:15)
        with database(self.data) as conn:
            stored=list_clips(conn,self.campaign)[0]
            self.assertEqual(stored["caption_sha256"],result["caption_sha256"])
            self.assertEqual(stored["crop_plan_sha256"],plan["sha256"])

    def test_dynamic_gpu_fallback_preserves_geometry_and_style(self):
        from cliplard.render_profiles import NVENC_FALLBACK,get_profile
        from cliplard.hardware import select_profile
        for name,cpu in NVENC_FALLBACK.items():
            if get_profile(name).dynamic:
                self.assertTrue(get_profile(cpu).dynamic)
                self.assertEqual(get_profile(name).caption_style,get_profile(cpu).caption_style)
                with patch("cliplard.hardware.inspect_encoders",return_value={"libx264_listed":True,"h264_nvenc_listed":False}):
                    self.assertEqual(select_profile(self.tool,name,allow_cpu_fallback=True),(cpu,True))

    def test_queued_render_completion_and_ambiguous_failure(self):
        from cliplard.media_tasks import enqueue_render,execute_task,change_task
        from cliplard.resources import Resources,GIB
        self.prepare()
        sample=Resources(30*GIB,8*GIB,10)
        with database(self.data) as conn:
            task=enqueue_render(conn,self.campaign,self.candidate,self.root/"result.mp4",clock=lambda:14)
            self.assertEqual(enqueue_render(conn,self.campaign,self.candidate,self.root/"result.mp4",clock=lambda:14),task)
            with patch("cliplard.media_tasks.render_candidate",return_value={"clip_id":"synthetic"}) as call:
                result=execute_task(conn,task["id"],sample,self.tool,ffprobe=self.tool,clock=lambda:15)
            self.assertEqual(result["state"],"completed")
            self.assertEqual(result["result_id"],"synthetic")
            self.assertIn("expected_candidate",call.call_args.kwargs)
            task=enqueue_render(conn,self.campaign,self.candidate,self.root/"failed.mp4",clock=lambda:16)
            with patch("cliplard.media_tasks.render_candidate",side_effect=ValueError("ambiguous")):
                result=execute_task(conn,task["id"],sample,self.tool,ffprobe=self.tool,clock=lambda:17)
            self.assertEqual(result["state"],"review_required")
            with self.assertRaises(ValueError):
                change_task(conn,task["id"],"retry")


    def test_render_task_journal_link_survives_late_failure(self):
        from cliplard.media_tasks import enqueue_render,execute_task,reconcile_task
        from cliplard.resources import Resources,GIB
        from cliplard.clip_library import record_prepared,mark_export
        self.prepare()
        sample=Resources(30*GIB,8*GIB,10)
        output=self.root/"linked.mp4"
        with database(self.data) as conn:
            task=enqueue_render(conn,self.campaign,self.candidate,output,clock=lambda:14)
            def render(connection,campaign,candidate,destination,*args,**kwargs):
                output.write_bytes(b"synthetic export")
                row=kwargs["expected_candidate"]
                with connection:
                    connection.execute("BEGIN IMMEDIATE")
                    identifier=record_prepared(connection,row,output,hashlib.sha256(output.read_bytes()).hexdigest(),
                        output.stat().st_size,MediaInfo(4,320,180,25,True),now=15)
                    kwargs["journal_callback"](connection,identifier)
                    mark_export(connection,identifier,"exported")
                raise ValueError("late failure")
            with patch("cliplard.media_tasks.render_candidate",side_effect=render):
                result=execute_task(conn,task["id"],sample,self.tool,ffprobe=self.tool,clock=lambda:15)
            self.assertEqual(result["state"],"review_required")
            self.assertIsNotNone(result["result_id"])
            output.write_bytes(b"changed")
            with self.assertRaises(ValueError):
                reconcile_task(conn,task["id"],"complete",confirmed=True,clock=lambda:16)
            output.write_bytes(b"synthetic export")
            recovered=reconcile_task(conn,task["id"],"complete",confirmed=True,clock=lambda:16)
            self.assertEqual(recovered["state"],"completed")
            self.assertEqual(recovered["result_id"],result["result_id"])

    def test_unlinked_render_recovery_never_adopts_existing_file(self):
        from cliplard.media_tasks import enqueue_render,execute_task,reconcile_task
        from cliplard.resources import Resources,GIB
        self.prepare()
        output=self.root/"unlinked.mp4"
        with database(self.data) as conn:
            task=enqueue_render(conn,self.campaign,self.candidate,output,clock=lambda:14)
            with patch("cliplard.media_tasks.render_candidate",side_effect=ValueError("fixture")):
                execute_task(conn,task["id"],Resources(30*GIB,8*GIB,10),self.tool,ffprobe=self.tool,clock=lambda:15)
            output.write_bytes(b"unlinked")
            for decision in ("complete","abandon"):
                with self.assertRaises(ValueError):
                    reconcile_task(conn,task["id"],decision,confirmed=True,clock=lambda:16)
            output.unlink()
            self.assertEqual(reconcile_task(conn,task["id"],"abandon",confirmed=True,clock=lambda:16)["state"],"cancelled")
            self.assertFalse(output.exists())
