import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch
import wave

from cliplard.campaigns import create_campaign, set_paused
from cliplard.eligibility import record_local_permission, revoke_local_permission
from cliplard.media_tools import parse_probe, probe_snapshot, extract_audio, inspect_media
from cliplard.storage import database, register_candidate


def fixture():
    return {"format": {"duration": "12.5"}, "streams": [
        {"codec_type":"video","width":1920,"height":1080,"avg_frame_rate":"30000/1001"},
        {"codec_type":"audio"}]}


class MediaToolsTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.tool = self.root / "fixture.exe"
        self.tool.touch()
        self.media = self.root / "clip.mp4"
        self.media.write_bytes(b"synthetic media")
        self.data = self.root / "db"
        with database(self.data) as conn:
            self.campaign = create_campaign(conn,"Test").id
            set_paused(conn,self.campaign,False)
            register_candidate(conn,self.media)
            conn.execute("INSERT INTO campaign_candidates VALUES (?,?)",(self.campaign,str(self.media)))
            record_local_permission(conn,self.campaign,self.media,"Synthetic fixture",now=10)

    def test_probe_fields(self):
        info = parse_probe(json.dumps(fixture()).encode())
        self.assertEqual((info.width,info.height), (1920,1080))
        self.assertAlmostEqual(info.frame_rate, 30000/1001)
        self.assertEqual(info.duration_seconds,12.5)
        self.assertTrue(info.has_audio)

    def test_invalid_probe(self):
        for duration in ("NaN","0","inf"):
            data = fixture()
            data["format"]["duration"] = duration
            with self.assertRaises(ValueError):
                parse_probe(json.dumps(data).encode())
        with self.assertRaises(ValueError):
            parse_probe(b'{"streams":[]}')

    def test_probe_fixed_local_command(self):
        with patch("cliplard.media_tools.subprocess.run") as run:
            run.return_value.stdout = json.dumps(fixture()).encode()
            self.assertTrue(probe_snapshot(self.tool,self.media).has_audio)
            args = run.call_args.args[0]
            self.assertEqual(args[0],str(self.tool))
            self.assertEqual(args[args.index("-protocol_whitelist")+1],"file")
            self.assertEqual(args[args.index("-enable_drefs")+1],"0")
            self.assertEqual(run.call_args.kwargs["timeout"],30)
            self.assertNotIn("shell",run.call_args.kwargs)

    def test_invalid_tool_and_timeout(self):
        with self.assertRaises(ValueError):
            probe_snapshot(Path("ffprobe"),self.media)
        with patch("cliplard.media_tools.subprocess.run",side_effect=subprocess.TimeoutExpired("fixture",30)):
            with self.assertRaisesRegex(ValueError,"timed out"):
                probe_snapshot(self.tool,self.media)

    def test_audio_pcm_format_and_cleanup(self):
        with patch("cliplard.media_tools.subprocess.run") as run:
            # Bytes below are a deterministic one-second synthetic PCM stream.
            run.return_value.stdout = bytes(32000)
            with extract_audio(self.tool,self.media,seconds=1) as output:
                with wave.open(str(output),"rb") as audio:
                    self.assertEqual((audio.getnchannels(),audio.getframerate(),audio.getsampwidth(),audio.getnframes()),
                                     (1,16000,2,16000))
            self.assertFalse(output.exists())

    def test_audio_size_and_duration_limits(self):
        with self.assertRaises(ValueError), extract_audio(self.tool,self.media,seconds=601):
            self.fail("Unexpected extraction")
        with patch("cliplard.media_tools.subprocess.run") as run:
            run.return_value.stdout = bytes(32002)
            with self.assertRaises(ValueError), extract_audio(self.tool,self.media,seconds=1):
                self.fail("Oversized audio")

    def test_inspection_uses_verified_snapshot(self):
        with database(self.data) as conn:
            with patch("cliplard.media_tools.probe_snapshot") as probe:
                def inspect(tool,snapshot):
                    self.assertNotEqual(snapshot,self.media)
                    self.assertEqual(snapshot.read_bytes(),self.media.read_bytes())
                    return parse_probe(json.dumps(fixture()).encode())
                probe.side_effect = inspect
                self.assertTrue(inspect_media(conn,self.campaign,self.media,self.tool,clock=lambda:11).has_audio)

    def test_revocation_after_probe_blocks_result(self):
        with database(self.data) as conn:
            with patch("cliplard.media_tools.probe_snapshot") as probe:
                def inspect(tool,snapshot):
                    with database(self.data) as other:
                        revoke_local_permission(other,self.campaign,self.media)
                    return parse_probe(json.dumps(fixture()).encode())
                probe.side_effect = inspect
                with self.assertRaises(ValueError):
                    inspect_media(conn,self.campaign,self.media,self.tool,clock=lambda:11)
