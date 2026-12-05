"""Fixed composite layout tests; no external media."""
import json
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from cliplard.render_profiles import VERTICAL_SPLIT,VERTICAL_BLUR,get_profile,NVENC_FALLBACK
from cliplard.renderer import _render,validate_output


class CompositeLayoutTests(unittest.TestCase):
    def test_fixed_profiles_and_encoder_fallback(self):
        for name,fragment in ((VERTICAL_SPLIT,"vstack=inputs=2"),(VERTICAL_BLUR,"boxblur=12:2")):
            p=get_profile(name)
            self.assertEqual(p.dimensions,(1080,1920))
            self.assertTrue(p.composite)
            self.assertFalse(p.dynamic)
            self.assertIn(fragment,p.filtergraph)
            gpu=next(g for g,c in NVENC_FALLBACK.items() if c==name)
            self.assertEqual(get_profile(gpu).filtergraph,p.filtergraph)
            self.assertTrue(get_profile(gpu).composite)
        with self.assertRaises(ValueError):
            get_profile("movie=arbitrary")

    def test_fixed_render_arguments(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve()
            tool=root/"ffmpeg.exe"
            tool.touch()
            source=root/"input.mp4"
            source.touch()
            with patch("cliplard.renderer._run") as run:
                _render(tool,source,root/"out.mp4",0,2000,profile=VERTICAL_SPLIT)
                args=run.call_args.args[0]
                self.assertIn("-noautorotate",args)
                self.assertEqual(args[args.index("-vf")+1],get_profile(VERTICAL_SPLIT).filtergraph)
                self.assertIn("-n",args)
                self.assertIn("0:a:0",args)

    def test_composite_output_metadata_and_timing(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve()
            tool=root/"ffprobe.exe"
            tool.touch()
            output=root/"out.mp4"
            output.write_bytes(b"fixture")
            video={"codec_type":"video","codec_name":"h264","width":1080,"height":1920,
                   "sample_aspect_ratio":"1:1","pix_fmt":"yuv420p","avg_frame_rate":"25/1",
                   "start_time":"0","duration":"2"}
            audio={"codec_type":"audio","codec_name":"aac","start_time":"0","duration":"2"}
            for profile in (VERTICAL_SPLIT,VERTICAL_BLUR):
                for changes in ({},{"sample_aspect_ratio":"2:1"},{"tags":{"rotate":"90"}},
                                {"start_time":"1"},{"width":720}):
                    payload=json.dumps({"format":{"duration":"2"},"streams":[{**video,**changes},audio]}).encode()
                    with patch("cliplard.renderer._run",return_value=payload):
                        if changes:
                            with self.assertRaises(ValueError):
                                validate_output(tool,output,2,profile=profile)
                        else:
                            self.assertEqual(validate_output(tool,output,2,profile=profile).width,1080)

    @unittest.skipUnless(shutil.which("ffmpeg"),"Native FFmpeg unavailable")
    def test_native_synthetic_interview_and_blur_frames(self):
        for name in (VERTICAL_SPLIT,VERTICAL_BLUR):
            data=subprocess.check_output([shutil.which("ffmpeg"),"-v","error","-filter_threads","1",
                "-f","lavfi","-i","color=red:s=320x180:r=25,drawbox=x=160:y=0:w=160:h=180:color=blue:t=fill",
                "-vf",get_profile(name).filtergraph,"-frames:v","1","-f","rawvideo","-pix_fmt","rgb24",
                "-threads","1","-"],timeout=30)
            self.assertEqual(len(data),1080*1920*3)
            def pixel(x,y):
                i=(y*1080+x)*3
                return data[i:i+3]
            if name==VERTICAL_SPLIT:
                top,bottom=pixel(540,480),pixel(540,1440)
                self.assertGreater(top[0],top[2]+100)
                self.assertGreater(bottom[2],bottom[0]+100)
            else:
                self.assertGreater(pixel(100,100)[0],100)
                self.assertGreater(pixel(100,960)[0],pixel(100,960)[2]+100)
                self.assertGreater(pixel(980,960)[2],pixel(980,960)[0]+100)
