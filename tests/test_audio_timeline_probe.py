import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch
import wave

from cliplard.audio_timeline_probe import parse_frames,probe_frames,MAX_PROBE_BYTES
from cliplard.media_tools import _run


class AudioTimelineProbeTests(unittest.TestCase):
    def fixture(self):
        return {"streams":[{"index":2,"codec_type":"audio","codec_name":"pcm_s16le",
            "sample_rate":"16000","channels":1,"time_base":"1/16000","start_pts":0,"duration_ts":16000}],
            "frames":[{"media_type":"audio","stream_index":2,"pts":pts,"nb_samples":8000,
                       "channels":1,"sample_fmt":"s16"} for pts in (0,8000)]}

    def parse(self,data,**options):
        return parse_frames(json.dumps(data).encode(),**{"stream_index":2,"origin_ms":0,
                            "duration_ms":1000,**options})

    def test_exact_grid_and_digest_recheck(self):
        report=self.parse(self.fixture())
        self.assertEqual(report["status"],"matched")
        self.assertTrue(report["timeline"]["metadata_continuity_checked"])
        digest=report["timeline"]["timeline_sha256"]
        self.assertTrue(self.parse(self.fixture(),expected_timeline_sha256=digest)["timeline"]["expected_timeline_matched"])
        self.assertFalse(report["native_continuity_verified"])
        self.assertFalse(report["av_sync_verified"])
        self.assertFalse(report["admission_allowed"])

    def test_stream_selection_format_and_side_data(self):
        for patch_value,reason in (({"index":3},"selected_stream_changed"),({"codec_name":"aac"},"codec_unsupported"),
            ({"time_base":"1/1000"},"coarse_or_incompatible_time_base"),
            ({"start_pts":1},"stream_origin_mismatch"),({"duration_ts":15999},"stream_duration_unconfirmed"),
            ({"side_data_list":[]},"stream_side_data_unsupported"),({"channels":True},"sample_format_unsupported")):
            data=self.fixture()
            data["streams"][0].update(patch_value)
            with self.subTest(reason=reason):
                self.assertEqual(self.parse(data)["reason"],reason)
        data=self.fixture()
        data["frames"][0]["side_data_list"]=[{"side_data_type":"Skip Samples"}]
        self.assertEqual(self.parse(data)["reason"],"frame_side_data_unsupported")

    def test_gap_missing_timestamp_and_truncated_enumeration(self):
        for pts,reason in ((8001,"timestamp_gap"),(7999,"timestamp_overlap"),(None,"missing_timestamp")):
            data=self.fixture()
            data["frames"][1]["pts"]=pts
            self.assertEqual(self.parse(data)["reason"],reason)
        data=self.fixture()
        data["frames"].pop()
        self.assertEqual(self.parse(data)["reason"],"incomplete_sample_coverage")

    def test_malformed_and_bounded_payload(self):
        for payload in (b"{",b'{"streams":[],"streams":[],"frames":[]}',b"["*2000,
                        b"x"*(MAX_PROBE_BYTES+1)):
            report=parse_frames(payload,stream_index=2,origin_ms=0,duration_ms=1000)
            self.assertIn(report["status"],("invalid","incomplete"))
            self.assertIsNone(report["timeline"])

    def test_fixed_command_failure_and_tool_drift(self):
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory).resolve()
            tool=root/"probe.exe"
            media=root/"fixture.mov"
            tool.write_bytes(b"synthetic")
            media.touch()
            payload=json.dumps(self.fixture()).encode()
            options={"stream_index":2,"origin_ms":0,"duration_ms":1000,"confirmed":True}
            with patch("cliplard.audio_timeline_probe._run",return_value=payload) as run:
                result=probe_frames(tool,media,**options)
                args,timeout,limit=run.call_args.args
                self.assertEqual(args[args.index("-select_streams")+1],"a:0")
                self.assertIn("-show_frames",args)
                self.assertNotIn("-read_intervals",args)
                self.assertEqual((timeout,limit),(180,MAX_PROBE_BYTES))
                self.assertEqual(result["status"],"matched")
            with patch("cliplard.audio_timeline_probe._run",side_effect=ValueError("capture failed")):
                with self.assertRaises(ValueError):
                    probe_frames(tool,media,**options)
            def changed(*args,**kwargs):
                tool.write_bytes(b"different")
                return payload
            with patch("cliplard.audio_timeline_probe._run",side_effect=changed):
                with self.assertRaisesRegex(ValueError,"executable changed"):
                    probe_frames(tool,media,**options)

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"),"Native media tools unavailable")
    def test_native_lossless_exact_and_coarse_grid(self):
        ffmpeg=str(Path(shutil.which("ffmpeg")).absolute())
        ffprobe=Path(shutil.which("ffprobe")).absolute()
        with tempfile.TemporaryDirectory() as directory:
            root=Path(directory).resolve()
            raw=root/"source.wav"
            with wave.open(str(raw),"wb") as audio:
                audio.setparams((1,2,16000,0,"NONE",""))
                audio.writeframes(bytes(32000))
            for suffix,muxer,status in ((".mov","mov","matched"),(".mkv","matroska","unsupported")):
                media=root/("fixture"+suffix)
                _run([ffmpeg,"-v","error","-nostdin","-protocol_whitelist","file","-f","wav",
                    "-i",str(raw),"-c:a","pcm_s16le","-f",muxer,"-n",str(media)],30,0)
                report=probe_frames(ffprobe,media,stream_index=0,origin_ms=0,duration_ms=1000,confirmed=True)
                self.assertEqual(report["status"],status,report["reason"])
                self.assertFalse(report["native_continuity_verified"])
                if status=="matched":
                    self.assertEqual(report["timeline"]["covered_samples"],16000)
