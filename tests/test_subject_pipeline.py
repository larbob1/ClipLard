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
