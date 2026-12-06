import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

from cliplard.av_timeline import review_av_headers,probe_av_headers,MAX_HEADER_BYTES
from cliplard.media_tools import _run


class AVTimelineTests(unittest.TestCase):
    def fixture(self):
        return {"streams":[{"index":0,"id":"0x1","codec_name":"mpeg4","codec_type":"video",
            "time_base":"1/12800","start_pts":0,"duration_ts":12800,"disposition":{"attached_pic":0}},
            {"index":1,"id":"0x2","codec_name":"pcm_s16le","codec_type":"audio","sample_rate":"16000","channels":1,
            "time_base":"1/16000","start_pts":0,"duration_ts":16000,"disposition":{"attached_pic":0}}],
            "format":{"start_time":"0.000000","duration":"1.000000"},"programs":[],"stream_groups":[]}

    def review(self,data,**options):
        return review_av_headers(json.dumps(data).encode(),**{"duration_ms":1000,**options})

    def test_exact_declared_intervals_and_digest_fence(self):
        data=self.fixture()
        report=self.review(data)
        self.assertEqual(report["status"],"matched")
        self.assertTrue(report["declared_intervals_match"])
        self.assertEqual(report["audio_frame_selection"]["stream_index"],1)
        self.assertEqual((report["video_track_id"],report["audio_track_id"]),(1,2))
        self.assertEqual(report["audio_frame_selection"]["origin_ms"],0)
        digest=report["header_sha256"]
        data["streams"].reverse()
        self.assertTrue(self.review(data,expected_header_sha256=digest)["expected_header_matched"])
        data["streams"][1].update(time_base="1/25600",duration_ts=25600)
        changed=self.review(data,expected_header_sha256=digest)
        self.assertEqual(changed["reason"],"header_fingerprint_changed")
        self.assertIsNone(changed["audio_frame_selection"])
        for flag in ("av_sync_verified","native_continuity_verified","runtime_verified","admission_allowed",
                     "cache_authorized","rendering_enabled","publishing_enabled"):
            self.assertIs(report[flag],False)

    def test_start_and_endpoint_differences_are_exact(self):
        for changes,reason,field,delta in (
            ({"start_pts":3200,"duration_ts":12800},"audio_starts_late","audio_start_delta_seconds",[1,5]),
            ({"start_pts":-1},"audio_starts_early","audio_start_delta_seconds",[-1,16000]),
            ({"duration_ts":15999},"audio_ends_early","audio_end_delta_seconds",[-1,16000]),
            ({"duration_ts":16001},"audio_ends_late","audio_end_delta_seconds",[1,16000])):
            data=self.fixture()
            data["streams"][1].update(changes)
            report=self.review(data)
            self.assertEqual(report["reason"],reason)
            self.assertEqual(report[field],delta)
            self.assertIsNone(report["audio_frame_selection"])

    def test_nonzero_common_origin_and_container_mismatch(self):
        data=self.fixture()
        data["streams"][0]["start_pts"]=1280
        data["streams"][1]["start_pts"]=1600
        self.assertEqual(self.review(data)["reason"],"nonzero_common_origin")
        data=self.fixture()
        data["format"]["duration"]="1.000001"
        self.assertEqual(self.review(data)["reason"],"container_interval_mismatch")
        self.assertEqual(self.review(self.fixture(),duration_ms=999)["reason"],"selected_duration_mismatch")

    def test_ambiguous_tracks_dispositions_and_side_data(self):
        for mutation,reason in (
            (lambda d:d["streams"].append({**d["streams"][1],"index":2,"id":"0x3"}),"ambiguous_or_extra_streams"),
            (lambda d:d["streams"].append(d["streams"][1]),"duplicate_stream_index"),
            (lambda d:d["streams"][0].update(disposition={"attached_pic":1}),"attached_picture_unsupported"),
            (lambda d:d["streams"][1].update(side_data_list=[]),"stream_side_data_unsupported"),
            (lambda d:d["streams"][0].update(codec_name="h264"),"video_codec_unsupported"),
            (lambda d:d["streams"][1].update(codec_name="aac"),"codec_unsupported"),
            (lambda d:d["streams"][1].update(disposition={}),"stream_disposition_unconfirmed")):
            data=self.fixture()
            mutation(data)
            with self.subTest(reason=reason):
                self.assertEqual(self.review(data)["reason"],reason)

    def test_invalid_and_bounded_header(self):
        for payload in (b"{",b'{"streams":[],"streams":[]}',b"["*2000,b"x"*(MAX_HEADER_BYTES+1)):
            report=review_av_headers(payload,duration_ms=1000)
            self.assertIn(report["status"],("invalid","incomplete"))
        with self.assertRaises(ValueError):
            review_av_headers(b"{}",duration_ms=True)

    def test_fixed_native_command_and_drift(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve()
            tool=root/"ffprobe.exe"
            tool.write_bytes(b"tool")
            media=root/"fixture.mov"
            media.touch()
            payload=json.dumps(self.fixture()).encode()
            with patch("cliplard.av_timeline._run",return_value=payload) as run:
                result=probe_av_headers(tool,media,duration_ms=1000,confirmed=True)
                args,timeout,limit=run.call_args.args
                self.assertNotIn("-select_streams",args)
                self.assertIn("-show_streams",args)
                self.assertEqual((timeout,limit),(30,MAX_HEADER_BYTES))
                self.assertEqual(result["status"],"matched")
            def changed(*args,**kwargs):
                tool.write_bytes(b"changed")
                return payload
            with patch("cliplard.av_timeline._run",side_effect=changed):
                with self.assertRaisesRegex(ValueError,"executable changed"):
                    probe_av_headers(tool,media,duration_ms=1000,confirmed=True)

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"),"Native media tools unavailable")
    def test_native_aligned_delayed_and_short_pcm_mov(self):
        ffmpeg=str(Path(shutil.which("ffmpeg")).absolute())
        ffprobe=Path(shutil.which("ffprobe")).absolute()
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve()
            for profile,offset,duration,reason in (("aligned","0","1",None),
                ("delayed","0.2","0.8","audio_starts_late"),("short","0","0.8","audio_ends_early")):
                media=root/(profile+".mov")
                _run([ffmpeg,"-v","error","-nostdin","-f","lavfi","-i","color=c=black:s=32x32:r=25:d=1",
                    "-itsoffset",offset,"-f","lavfi","-i","anullsrc=r=16000:cl=mono:d="+duration,
                    "-map","0:v:0","-map","1:a:0","-c:v","mpeg4","-bf","0","-c:a","pcm_s16le",
                    "-f","mov","-n",str(media)],30,0)
                report=probe_av_headers(ffprobe,media,duration_ms=1000,confirmed=True)
                self.assertEqual(report["reason"],reason)
                self.assertEqual(report["status"],"matched" if reason is None else "mismatch")
                self.assertFalse(report["av_sync_verified"])


    def test_native_track_id_validation(self):
        for value,reason in ((None,"native_track_id_unconfirmed"),("1","native_track_id_unconfirmed"),
                             ("0x0","native_track_id_unconfirmed"),("0x1","duplicate_native_track_id"),
                             ("0xFFFFFFFF","native_track_id_unconfirmed"),(True,"native_track_id_unconfirmed")):
            data=self.fixture()
            data["streams"][1]["id"]=value
            self.assertEqual(self.review(data)["reason"],reason)
