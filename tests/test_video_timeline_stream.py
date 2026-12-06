import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

from cliplard.video_timeline_stream import probe_video_stream,review_stream,_selection
from cliplard.audio_timeline_stream import MAX_STREAM_BYTES
from cliplard.media_tools import _run


HEADER={"streams":[{"index":0,"codec_type":"video","codec_name":"mpeg4",
    "time_base":"1/12800","start_pts":0,"duration_ts":12800,"r_frame_rate":"25/1",
    "avg_frame_rate":"25/1","has_b_frames":0,"field_order":"progressive",
    "disposition":{"attached_pic":0}}],"programs":[],"stream_groups":[]}
SELECTION={"stream_index":0,"time_base_num":1,"time_base_den":12800,
    "rate_num":25,"rate_den":1,"duration_ms":1000}


def frame(i,pts=None):
    return (f"frame|media_type=video|stream_index=0|pts={i*512 if pts is None else pts}"
        f"|duration=512|pict_type={'I' if i==0 else 'P'}|interlaced_frame=0|repeat_pict=0\n").encode()


class VideoTimelineStreamTests(unittest.TestCase):
    def test_fragmented_rows_match_and_digest_recheck(self):
        data=b"".join(frame(i) for i in range(25))
        result=review_stream((data[i:i+13] for i in range(0,len(data),13)),SELECTION)
        self.assertEqual(result["status"],"matched")
        self.assertEqual(result["timeline"]["checked_frames"],25)
        self.assertFalse(result["native_continuity_verified"])
        self.assertTrue(review_stream((data,),SELECTION,
            expected_timeline_sha256=result["timeline"]["timeline_sha256"])["timeline"]["expected_timeline_matched"])

    def test_frame_gaps_missing_duration_and_unreviewed_fields(self):
        for data,reason in ((frame(0)+frame(1,513),"timestamp_gap"),
            (frame(0)+frame(1,0),"duplicate_timestamp"),
            (frame(0).replace(b"|duration=512",b""),"missing_timestamp_or_duration"),
            (frame(0).replace(b"\n",b"|side_data|side_data_type=displaymatrix\n"),"frame_side_data_unsupported"),
            (frame(0).replace(b"|pts=0",b"|pts=0|pts=0"),"malformed_video_frame"),
            (frame(0).replace(b"pict_type=I",b"pict_type=B"),"frame_presentation_unsupported"),
            (frame(0)[:-1],"unterminated_probe_line")):
            with self.subTest(reason=reason):
                self.assertEqual(review_stream((data,),SELECTION)["reason"],reason)

    def test_header_rejects_inconsistent_cadence_and_unsupported_format(self):
        for changes,reason in (({"avg_frame_rate":"24/1"},"declared_frame_rates_differ"),
            ({"has_b_frames":1},"video_presentation_unsupported"),
            ({"field_order":"tt"},"video_presentation_unsupported"),
            ({"duration_ts":12799},"video_duration_mismatch"),
            ({"start_pts":1},"video_origin_mismatch"),
            ({"index":1},"selected_stream_changed"),
            ({"side_data_list":[]},"stream_side_data_unsupported"),
            ({"disposition":{"attached_pic":True}},"video_disposition_unsupported")):
            with self.subTest(reason=reason),self.assertRaisesRegex(ValueError,reason):
                _selection([{**HEADER["streams"][0],**changes}],0,1000)

    def test_absent_field_order_requires_explicit_progressive_frame_flags(self):
        stream=HEADER["streams"][0].copy()
        del stream["field_order"]
        self.assertEqual(_selection([stream],0,1000),SELECTION)
        self.assertEqual(review_stream((frame(0).replace(b"|interlaced_frame=0",b""),),SELECTION)["reason"],
                         "malformed_frame")
        self.assertEqual(review_stream((frame(0).replace(b"interlaced_frame=0",b"interlaced_frame=1"),),SELECTION)["reason"],
                         "frame_presentation_unsupported")

    def test_command_eof_and_stable_header(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve()
            tool=root/"ffprobe.exe"
            tool.write_bytes(b"tool")
            media=root/"fixture.mov"
            media.touch()
            options={"stream_index":0,"duration_ms":1000,"confirmed":True}
            header=json.dumps(HEADER).encode()
            with patch("cliplard.video_timeline_stream._run",return_value=header) as run,patch(
                    "cliplard.video_timeline_stream._chunks",return_value=(frame(i) for i in range(25))) as stream:
                result=probe_video_stream(tool,media,**options)
                self.assertEqual(result["status"],"matched")
                self.assertEqual(run.call_count,2)
                self.assertEqual(stream.call_args.args[2],MAX_STREAM_BYTES)
                self.assertIn("v:0",stream.call_args.args[0])
                self.assertNotIn("-read_intervals",stream.call_args.args[0])
            changed=json.dumps({**HEADER,"streams":[{**HEADER["streams"][0],"time_base":"1/25600","duration_ts":25600}]}).encode()
            with patch("cliplard.video_timeline_stream._run",side_effect=(header,changed)),patch(
                    "cliplard.video_timeline_stream._chunks",return_value=(frame(i) for i in range(25))):
                self.assertEqual(probe_video_stream(tool,media,**options)["reason"],"video_header_changed")
            def failed():
                yield from (frame(i) for i in range(25))
                raise ValueError("child failed")
            with patch("cliplard.video_timeline_stream._run",return_value=header),patch(
                    "cliplard.video_timeline_stream._chunks",return_value=failed()):
                with self.assertRaisesRegex(ValueError,"child failed"):
                    probe_video_stream(tool,media,**options)

    def test_unsupported_header_never_starts_frame_scan(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve()
            tool=root/"ffprobe.exe"
            tool.write_bytes(b"tool")
            media=root/"fixture.mov"
            media.touch()
            header=json.dumps({**HEADER,"streams":[{**HEADER["streams"][0],"has_b_frames":1}]}).encode()
            with patch("cliplard.video_timeline_stream._run",return_value=header),patch(
                    "cliplard.video_timeline_stream._chunks",side_effect=AssertionError("no scan")):
                result=probe_video_stream(tool,media,stream_index=0,duration_ms=1000,confirmed=True)
                self.assertEqual(result["reason"],"video_presentation_unsupported")

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"),"Native media tools unavailable")
    def test_native_progressive_mpeg4_mov(self):
        ffmpeg=str(Path(shutil.which("ffmpeg")).absolute())
        ffprobe=Path(shutil.which("ffprobe")).absolute()
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve()
            media=root/"fixture.mov"
            _run([ffmpeg,"-v","error","-nostdin","-f","lavfi","-i","color=c=black:s=32x32:r=25:d=1",
                "-c:v","mpeg4","-bf","0","-field_order","progressive","-f","mov","-n",str(media)],30,0)
            result=probe_video_stream(ffprobe,media,stream_index=0,duration_ms=1000,confirmed=True)
            self.assertEqual(result["status"],"matched",result["reason"])
            self.assertEqual(result["timeline"]["checked_frames"],25)
            self.assertFalse(result["av_sync_verified"])
