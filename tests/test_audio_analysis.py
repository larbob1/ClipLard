import json
import math
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile
import unittest
from unittest.mock import patch

from cliplard.audio_analysis import analyze_pcm,analyze_candidate,RATE
from cliplard.campaigns import create_campaign,set_paused
from cliplard.clip_candidates import generate_candidates,review_candidate
from cliplard.eligibility import record_local_permission,revoke_local_permission
from cliplard.media_tools import MediaInfo
from cliplard.media_slots import list_slots
from cliplard.resources import Resources,GIB
from cliplard.render_profiles import SOURCE,VERTICAL_NORMALIZED,LOUDNORM_FILTER,get_profile
from cliplard.renderer import _render,validate_output
from cliplard.storage import database,register_candidate
from cliplard.transcription import Transcript,Segment,Word


def block(ms,left=0,right=0):
    return struct.pack("<hh",left,right)*(RATE*ms//1000)


class AudioAnalysisTests(unittest.TestCase):
    def test_stereo_quiet_edges_and_internal_gap(self):
        data=block(500)+block(1000,1000,-1000)+block(500)+block(1500,1000,1000)+block(500)
        result=analyze_pcm(data,duration_ms=4000)
        self.assertEqual(result["silence_spans"],[{"start_ms":0,"end_ms":500},{"start_ms":1500,"end_ms":2000},{"start_ms":3500,"end_ms":4000}])
        self.assertEqual(result["trim_suggestion"],{"start_ms":300,"end_ms":3700,"requires_review":True})
        self.assertFalse(result["automatic_trim"])
        self.assertEqual(result["full_scale_samples"],0)

    def test_sample_peak_rms_and_clipping(self):
        data=block(1000,-32768,32767)
        result=analyze_pcm(data,duration_ms=1000)
        self.assertEqual(result["sample_peak_dbfs"],0)
        self.assertAlmostEqual(result["rms_dbfs"],0,places=3)
        self.assertEqual(result["full_scale_samples"],32000)
        self.assertEqual(result["silence_spans"],[])

    def test_silence_only_short_gaps_and_partial_coverage(self):
        result=analyze_pcm(block(1000),duration_ms=1000)
        self.assertIsNone(result["sample_peak_dbfs"])
        self.assertIsNone(result["rms_dbfs"])
        self.assertIsNone(result["trim_suggestion"])
        self.assertEqual(analyze_pcm(block(200)+block(800,1000,0),duration_ms=1000)["silence_spans"],[])
        result=analyze_pcm(block(200,1000,0)+block(810),duration_ms=1010)
        self.assertIsNone(result["trim_suggestion"])
        for pcm,ms in ((b"",1000),(b"123",1000),(block(500),1000),(block(1000),True)):
            with self.assertRaises(ValueError):
                analyze_pcm(pcm,duration_ms=ms)

    def test_normalization_is_opt_in_and_bound_to_interval(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve()
            tool=root/"ffmpeg.exe"
            source=root/"source.mp4"
            output=root/"out.mp4"
            tool.touch()
            source.touch()
            with patch("cliplard.renderer._run") as run:
                _render(tool,source,output,1000,3000,profile=VERTICAL_NORMALIZED)
                args=run.call_args.args[0]
                self.assertLess(args.index("-ss"),args.index("-i"))
                self.assertLess(args.index("-t"),args.index("-i"))
                self.assertEqual(args[args.index("-af")+1],LOUDNORM_FILTER)
                self.assertEqual(args[args.index("-ar")+1],"48000")
                _render(tool,source,output,1000,3000,profile=SOURCE)
                self.assertNotIn("-af",run.call_args.args[0])
        self.assertTrue(get_profile("vertical-crop-loudnorm-nvenc-aac-v1").audio_normalized)

    def test_normalized_output_requires_stream_timing(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve()
            tool=root/"ffprobe.exe"
            output=root/"out.mp4"
            tool.touch()
            output.write_bytes(b"fixture")
            video={"codec_type":"video","codec_name":"h264","width":1080,"height":1920,
                   "sample_aspect_ratio":"1:1","pix_fmt":"yuv420p","avg_frame_rate":"25/1",
                   "start_time":"0","duration":"2"}
            audio={"codec_type":"audio","codec_name":"aac","start_time":"0","duration":"2"}
            for offset in ("0","0.5"):
                raw=json.dumps({"format":{"duration":"2"},"streams":[video,{**audio,"start_time":offset}]}).encode()
                with patch("cliplard.renderer._run",return_value=raw):
                    if offset=="0":
                        self.assertEqual(validate_output(tool,output,2,profile=VERTICAL_NORMALIZED).width,1080)
                    else:
                        with self.assertRaises(ValueError):
                            validate_output(tool,output,2,profile=VERTICAL_NORMALIZED)

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"),"Native media tools unavailable")
    def test_native_synthetic_normalized_av_timing(self):
        ffmpeg=Path(shutil.which("ffmpeg")).resolve()
        ffprobe=Path(shutil.which("ffprobe")).resolve()
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve()
            source=root/"source.mp4"
            output=root/"out.mp4"
            subprocess.run([str(ffmpeg),"-v","error","-nostdin","-f","lavfi","-i","color=blue:s=320x180:r=25",
                "-f","lavfi","-i","sine=frequency=440:sample_rate=48000","-t","4",
                "-c:v","libx264","-pix_fmt","yuv420p","-c:a","aac",str(source)],
                check=True,timeout=30,stdin=subprocess.DEVNULL)
            _render(ffmpeg,source,output,1000,3000,profile=VERTICAL_NORMALIZED)
            result=validate_output(ffprobe,output,2,profile=VERTICAL_NORMALIZED)
            self.assertTrue(result.has_audio)
            self.assertEqual((result.width,result.height),(1080,1920))


class CandidateAudioTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root=Path(tmp.name).resolve()
        self.data=root/"db"
        self.source=root/"source.mp4"
        self.source.write_bytes(b"synthetic")
        self.clock=lambda:20
        with database(self.data) as conn:
            self.cid=create_campaign(conn,"Timeline").id
            set_paused(conn,self.cid,False)
            register_candidate(conn,self.source)
            conn.execute("INSERT INTO campaign_candidates VALUES (?,?)",(self.cid,str(self.source)))
            record_local_permission(conn,self.cid,self.source,"Synthetic",now=10)
            sha=conn.execute("SELECT sha256 FROM local_permissions").fetchone()[0]
            t=Transcript("en",6000,(Segment(1000,5000,"Example words.",(Word(1000,2000,"Example"),Word(2000,5000,"words."))),))
            conn.execute("INSERT INTO transcripts VALUES (?,?,?,?,?,?,?,?,?,?)",
                ("t",self.cid,str(self.source),sha,"fixture-test","test",0,6000,11,json.dumps(t.to_dict())))
        with database(self.data) as conn:
            self.candidate=generate_candidates(conn,self.cid,"t",clock=lambda:12,
                min_ms=1000,max_ms=6000,target_ms=4000)[0]["id"]
        with database(self.data) as conn:
            review_candidate(conn,self.cid,self.candidate,"approved",clock=lambda:13)



    def test_verified_snapshot_and_revocation(self):
        tool=self.source.parent/"tool.exe"
        tool.touch()
        sample=Resources(30*GIB,8*GIB,10)
        def extract(args,timeout,max_output):
            self.assertNotIn(str(self.source),args)
            self.assertEqual(args[args.index("-ss")+1],"1.000")
            return block(4000,1000,-1000)
        with database(self.data) as conn:
            with patch("cliplard.audio_analysis.probe_snapshot",return_value=MediaInfo(6,1920,1080,25,True)), \
                 patch("cliplard.audio_analysis._run",side_effect=extract):
                result=analyze_candidate(conn,self.cid,self.candidate,sample,tool,tool,clock=self.clock)
            self.assertEqual(result["source_start_ms"],1000)
            self.assertEqual(result["duration_ms"],4000)
            self.assertEqual(list_slots(conn),[])
            def revoke(*args):
                with database(self.data) as other:
                    revoke_local_permission(other,self.cid,self.source)
                return block(4000,1000,1000)
            with patch("cliplard.audio_analysis.probe_snapshot",return_value=MediaInfo(6,1920,1080,25,True)), \
                 patch("cliplard.audio_analysis._run",side_effect=revoke):
                with self.assertRaises(ValueError):
                    analyze_candidate(conn,self.cid,self.candidate,sample,tool,tool,clock=self.clock)
            self.assertEqual(list_slots(conn),[])
