"""Native geometry checks use generated color fields, never downloaded media."""
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from cliplard.renderer import validate_dynamic_source,validate_stream_timing,_render_dynamic,validate_output
from cliplard.render_profiles import DYNAMIC
from cliplard.subject_pipeline import sample_frame


def row_plan():
    row={"id":"synthetic","state":"approved","source_sha256":"a"*64,
         "transcript_sha256":"b"*64,"reviewed_at":10,"start_ms":1000,"end_ms":5000}
    plan={"candidate_id":"synthetic","source_sha256":"a"*64,"transcript_sha256":"b"*64,
          "reviewed_at":10,"method":"cascade-crop-preview-v1","model_sha256":"c"*64,
          "interval_ms":2000,"source_width":320,"source_height":180,"duration_ms":4000,
          "sample_count":2,"samples_with_subject":2,"points":[
              {"time_ms":0,"x":0,"y":10,"width":90,"height":160},
              {"time_ms":2000,"x":230,"y":10,"width":90,"height":160}]}
    return row,plan


class DynamicTests(unittest.TestCase):
    def test_source_rotation_and_aspect_guard(self):
        _,plan=row_plan()
        with tempfile.TemporaryDirectory() as tmp:
            tool=Path(tmp).resolve()/"ffprobe.exe"
            tool.touch()
            source=Path(tmp).resolve()/"source.mp4"
            source.touch()
            stream={"codec_type":"video","width":320,"height":180,"sample_aspect_ratio":"1:1"}
            for changes in ({"sample_aspect_ratio":"2:1"},{"side_data_list":[{"side_data_type":"Display Matrix","rotation":90}]},{"width":640}):
                with patch("cliplard.renderer._run",return_value=json.dumps({"streams":[{**stream,**changes}]}).encode()):
                    with self.assertRaises(ValueError):
                        validate_dynamic_source(tool,source,plan)
            with patch("cliplard.renderer._run",return_value=json.dumps({"streams":[stream]}).encode()):
                validate_dynamic_source(tool,source,plan)

    def test_orientation_malformed_and_explicit_guards(self):
        from cliplard.renderer import _check_orientation
        for changes in ({"sample_aspect_ratio":None},{"sample_aspect_ratio":"0:1"},
                        {"tags":{"rotate":"180"}},{"tags":{"rotate":False}},
                        {"tags":None},{"side_data_list":None},{"side_data_list":[None]},
                        {"side_data_list":[{"side_data_type":"display matrix"}]}):
            with self.subTest(changes=changes),self.assertRaises(ValueError):
                _check_orientation({"sample_aspect_ratio":"1:1",**changes})
        _check_orientation({"sample_aspect_ratio":"1:1","tags":{"rotate":"0"},
                            "side_data_list":[{"side_data_type":"Other"}]})

    def test_crop_timeline_boundary_validation(self):
        from cliplard.crop_plans import filtergraph
        row,plan=row_plan()
        graph=filtergraph(plan,row)
        self.assertIn("clip((t-0.000)/2.000,0,1)",graph)
        self.assertIn("2*floor",graph)
        self.assertTrue(graph.startswith("setpts=PTS-STARTPTS,"))
        for time_ms in (-1,0,1999,4000):
            row,plan=row_plan()
            plan["points"][1]["time_ms"]=time_ms
            with self.assertRaises(ValueError):
                filtergraph(plan,row)
        row,plan=row_plan()
        plan["points"][0]["x"]=230
        plan["points"][1]["x"]=0
        self.assertIn("+(-230)*clip",filtergraph(plan,row))

    def test_stream_timing_rejects_missing_or_skewed_audio(self):
        video={"codec_type":"video","start_time":"0","duration":"3.96"}
        audio={"codec_type":"audio","start_time":"0","duration":"4"}
        validate_stream_timing([video,audio],4)
        for changes in ({"start_time":"0.2"},{"duration":"3.2"},{"duration":"nan"},{"duration":None}):
            with self.assertRaises(ValueError):
                validate_stream_timing([video,{**audio,**changes}],4)
        with self.assertRaises(ValueError):
            validate_stream_timing([video],4)

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"),"Native media tools unavailable")
    def test_native_dynamic_color_motion_and_sampling(self):
        ffmpeg=Path(shutil.which("ffmpeg")).absolute()
        ffprobe=Path(shutil.which("ffprobe")).absolute()
        with tempfile.TemporaryDirectory() as tmp:
            source=Path(tmp).resolve()/"source.mp4"
            output=Path(tmp).resolve()/"clip.mp4"
            subprocess.run([str(ffmpeg),"-hide_banner","-v","error","-f","lavfi",
                "-i","color=red:s=320x180:r=25,drawbox=x=160:y=0:w=160:h=180:color=blue:t=fill",
                "-f","lavfi","-i","sine=frequency=440:sample_rate=48000","-t","6",
                "-c:v","libx264","-pix_fmt","yuv420p","-c:a","aac",str(source)],
                check=True,timeout=30,stdin=subprocess.DEVNULL)
            row,plan=row_plan()
            validate_dynamic_source(ffprobe,source,plan)
            self.assertEqual(len(sample_frame(ffmpeg,source,1000,320,180)),57600)
            _render_dynamic(ffmpeg,source,output,row,plan)
            info=validate_output(ffprobe,output,4,profile=DYNAMIC)
            self.assertEqual((info.width,info.height),(1080,1920))
            def pixel(at):
                return subprocess.check_output([str(ffmpeg),"-v","error","-ss",str(at),"-i",str(output),
                    "-frames:v","1","-vf","scale=1:1","-f","rawvideo","-pix_fmt","rgb24","-"],timeout=20)
            early,late=pixel(.2),pixel(3)
            self.assertEqual(len(early),3)
            self.assertEqual(len(late),3)
            self.assertGreater(early[0],early[2]+100)
            self.assertGreater(late[2],late[0]+100)
            subprocess.run([str(ffmpeg),"-v","error","-xerror","-i",str(output),"-f","null","-"],
                           check=True,timeout=30,stdin=subprocess.DEVNULL)
