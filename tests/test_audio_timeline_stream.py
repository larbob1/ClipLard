import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch
import wave

from cliplard.audio_timeline_stream import probe_stream,review_stream,MAX_STREAM_BYTES
from cliplard.audio_timeline_probe import parse_frames
from cliplard.media_tools import _run


SELECTION={"stream_index":0,"sample_rate":16000,"channels":1,
           "time_base_num":1,"time_base_den":16000,"origin_ms":0,"duration_ms":1000}
HEADER={"streams":[{"index":0,"codec_name":"pcm_s16le","codec_type":"audio",
    "sample_rate":"16000","channels":1,"time_base":"1/16000","start_pts":0,"duration_ts":16000}],
    "programs":[],"stream_groups":[]}


def frame(pts,count=8000):
    return (f"frame|media_type=audio|stream_index=0|pts={pts}|sample_fmt=s16|nb_samples={count}|channels=1\n").encode()


class StreamTimelineTests(unittest.TestCase):
    def test_fragmented_lines_and_json_digest_equivalence(self):
        data=frame(0)+frame(8000)
        report=review_stream((data[i:i+7] for i in range(0,len(data),7)),SELECTION)
        rows=[{"media_type":"audio","stream_index":0,"pts":pts,"sample_fmt":"s16",
               "nb_samples":8000,"channels":1} for pts in (0,8000)]
        baseline=parse_frames(json.dumps({**HEADER,"frames":rows}).encode(),
            stream_index=0,origin_ms=0,duration_ms=1000)
        self.assertEqual(report,baseline)
        self.assertEqual(report["status"],"matched")
        self.assertFalse(report["admission_allowed"])

    def test_malformed_side_data_and_partial_end(self):
        for data,reason in ((frame(0)+frame(8000)[:-1],"unterminated_probe_line"),
                (frame(0)+frame(8000).replace(b"\n",b"|side_data|side_data_type=Skip Samples\n"),"frame_side_data_unsupported"),
                (frame(0).replace(b"pts=0",b"pts=0|pts=0"),"malformed_probe_line"),
                (frame(0)+b"stream|index=0\n","unreviewed_probe_section"),
                (frame(0)+frame(8001),"timestamp_gap"),(frame(0),"incomplete_sample_coverage"),
                (b"x"*1025,"probe_line_budget")):
            with self.subTest(reason=reason):
                self.assertEqual(review_stream(iter((data,)),SELECTION)["reason"],reason)

    def test_long_incremental_review_exceeds_old_capture_limit(self):
        # 60,000 frames, 120 minutes of 16 kHz samples, >4 MiB text.
        selection={**SELECTION,"duration_ms":7200000}
        report=review_stream((frame(i*1920,1920) for i in range(60000)),selection)
        self.assertEqual(report["status"],"matched")
        self.assertEqual(report["timeline"]["checked_frames"],60000)
        self.assertEqual(report["timeline"]["covered_samples"],115200000)
        self.assertFalse(report["native_continuity_verified"])
        with patch("cliplard.audio_timeline_stream.MAX_STREAM_BYTES",len(frame(0))):
            self.assertEqual(review_stream(iter((frame(0),frame(8000))),SELECTION)["reason"],"probe_stream_budget")

    def test_success_requires_eof_and_stable_header(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve()
            tool=root/"ffprobe.exe"
            tool.write_bytes(b"synthetic")
            media=root/"fixture.mov"
            media.touch()
            options={"stream_index":0,"origin_ms":0,"duration_ms":1000,"confirmed":True}
            header=json.dumps(HEADER).encode()
            with patch("cliplard.audio_timeline_stream._run",return_value=header) as run,patch(
                    "cliplard.audio_timeline_stream._chunks",return_value=(v for v in (frame(0),frame(8000)))) as stream:
                result=probe_stream(tool,media,**options)
                self.assertEqual(result["status"],"matched")
                self.assertEqual(run.call_count,2)
                self.assertEqual(stream.call_args.args[2],MAX_STREAM_BYTES)
                self.assertNotIn("-read_intervals",stream.call_args.args[0])
            def failed():
                yield frame(0)+frame(8000)
                raise ValueError("child failed")
            with patch("cliplard.audio_timeline_stream._run",return_value=header),patch(
                    "cliplard.audio_timeline_stream._chunks",return_value=failed()):
                with self.assertRaisesRegex(ValueError,"child failed"):
                    probe_stream(tool,media,**options)
            changed=json.dumps({**HEADER,"streams":[{**HEADER["streams"][0],"duration_ts":16001}]}).encode()
            with patch("cliplard.audio_timeline_stream._run",side_effect=(header,changed)),patch(
                    "cliplard.audio_timeline_stream._chunks",return_value=(v for v in (frame(0),frame(8000)))):
                self.assertEqual(probe_stream(tool,media,**options)["reason"],"stream_header_changed")

    def test_nonempty_auxiliary_sections_rejected(self):
        payload=json.dumps({**HEADER,"programs":[{"program_id":1}],"frames":[]}).encode()
        self.assertEqual(parse_frames(payload,stream_index=0,origin_ms=0,duration_ms=1000)["reason"],
                         "unreviewed_probe_sections")

    @unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"),"Native media tools unavailable")
    def test_native_streamed_mov_matches_json(self):
        from cliplard.audio_timeline_probe import probe_frames
        ffmpeg=str(Path(shutil.which("ffmpeg")).absolute())
        ffprobe=Path(shutil.which("ffprobe")).absolute()
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve()
            raw=root/"reference.wav"
            media=root/"fixture.mov"
            with wave.open(str(raw),"wb") as audio:
                audio.setparams((1,2,16000,0,"NONE",""))
                audio.writeframes(bytes(32000))
            _run([ffmpeg,"-v","error","-nostdin","-protocol_whitelist","file","-f","wav",
                "-i",str(raw),"-c:a","pcm_s16le","-f","mov","-n",str(media)],30,0)
            options={"stream_index":0,"origin_ms":0,"duration_ms":1000,"confirmed":True}
            streamed=probe_stream(ffprobe,media,**options)
            baseline=probe_frames(ffprobe,media,**options)
            self.assertEqual(streamed["status"],"matched",streamed["reason"])
            self.assertEqual(streamed["timeline"],baseline["timeline"])
