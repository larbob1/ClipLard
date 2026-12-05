"""Bounded word emphasis and synthetic native libass fixture."""
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

from cliplard.captions import Cue,build_emphasis_cues
from cliplard.caption_styles import encode_ass,STYLES
from cliplard.render_profiles import VERTICAL_WORD_HIGHLIGHT,VERTICAL_WORD_POP,NVENC_FALLBACK,get_profile
from cliplard.transcription import Transcript,Segment,Word


class EmphasisTests(unittest.TestCase):
    def test_actual_word_times_and_complete_segment_fallback(self):
        transcript=Transcript("en",5000,(
            Segment(0,2000,"First second",(Word(0,800,"First"),Word(900,2000,"second"))),
            Segment(2100,3500,"Untimed phrase"),Segment(4000,5000,"Outside")))
        self.assertEqual(build_emphasis_cues(transcript,800,3600),(
            Cue(100,1200,"second"),Cue(1300,2700,"Untimed phrase")))
        self.assertEqual(build_emphasis_cues(transcript,0,800),(Cue(0,800,"First"),))

    def test_animation_is_fixed_and_short_cues_static(self):
        cues=(Cue(0,500,"One"),Cue(500,600,"Two"))
        output=encode_ass(cues,duration_ms=600,style="word-pop")
        tag=rb"{\fscx85\fscy85\t(0,80,\fscx100\fscy100)}"
        self.assertEqual(output.count(tag),1)
        self.assertIn(tag+b"One",output)
        self.assertIn(b",,Two\n",output)
        self.assertNotIn(b"\\t(",encode_ass(cues,duration_ms=600,style="word-highlight"))

    def test_text_cannot_inject_animation_commands(self):
        output=encode_ass((Cue(0,1000,r"{\pos(1,2)} \N"),),duration_ms=1000,style="word-pop")
        self.assertNotIn(rb"\pos",output)
        self.assertEqual(output.count(b"{"),1)
        self.assertEqual(output.count(b"}"),1)

    def test_safe_zone_preset_and_bounds(self):
        for style in ("word-highlight","word-pop"):
            fields=STYLES[style].split(",")
            self.assertEqual(fields[19:22],["160","160","440"])
            self.assertEqual(fields[2],"52")
            for cues in ((Cue(0,1000,"a"*41),),(Cue(0,900,"One"),Cue(800,1000,"Two"))):
                with self.assertRaises(ValueError):
                    encode_ass(cues,duration_ms=1000,style=style)

    def test_profiles_and_fallback(self):
        for name,style in ((VERTICAL_WORD_HIGHLIGHT,"word-highlight"),(VERTICAL_WORD_POP,"word-pop")):
            profile=get_profile(name)
            self.assertEqual(profile.caption_style,style)
            self.assertEqual(profile.dimensions,(1080,1920))
            gpu=next(g for g,c in NVENC_FALLBACK.items() if c==name)
            self.assertEqual(get_profile(gpu).caption_style,style)
            self.assertEqual(get_profile(gpu).filtergraph,profile.filtergraph)

    @unittest.skipUnless(shutil.which("ffmpeg"),"Native FFmpeg unavailable")
    def test_native_synthetic_libass(self):
        ffmpeg=str(Path(shutil.which("ffmpeg")).resolve())
        filters=subprocess.run([ffmpeg,"-hide_banner","-filters"],capture_output=True,timeout=10,check=True)
        if b" ass " not in filters.stdout:
            self.skipTest("Native libass unavailable")
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            for style in ("word-highlight","word-pop"):
                (root/"captions.ass").write_bytes(encode_ass((Cue(0,1000,"Word"),),
                                                            duration_ms=1000,style=style))
                frame=subprocess.check_output([ffmpeg,"-v","error","-nostdin","-filter_threads","1",
                    "-f","lavfi","-i","color=black:s=1080x1920:r=25",
                    "-vf","ass=captions.ass","-frames:v","1","-threads","1",
                    "-pix_fmt","rgb24","-f","rawvideo","-"],cwd=root,timeout=30)
                self.assertEqual(len(frame),1080*1920*3)
                # Visible caption pixels in the lower central region, not UI margins.
                self.assertGreater(max(frame[(1200*1080)*3:(1560*1080)*3]),100)
                self.assertEqual(max(frame[:(900*1080)*3]),0)
