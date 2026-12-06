import struct
import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch
import shutil

from cliplard.mov_edit_review import inspect_mov_edits,_Reader
from cliplard.media_tools import _run
from test_mov_edit_review import box,timing
from test_mov_sample_tables import EXPECTATIONS
from test_mov_sample_timing import payload
from test_mov_local_references import description,LOCAL,EXTERNAL
from test_mov_chunk_layout import sizes,mapping,offsets


def fixture(*,video_offset=8,audio_offset=58,audio_width=4,dref=LOCAL,
            video_count=25,video_mapping=None,media_size=32050,video_runs=((25,512),),
            audio_edit=None,extra=b""):
    def track(tid,handler,scale,count,delta,offset,width):
        stsc=mapping((1,count,1)) if handler!="vide" or video_mapping is None else video_mapping
        runs=video_runs if handler=="vide" else ((count,delta),)
        table=(box(b"stsd",description(handler))+box(b"stts",payload(*runs))
               +box(b"stsc",stsc)+box(b"stsz",sizes(video_count if handler=="vide" else count))
               +box(b"stco" if width==4 else b"co64",offsets(offset,width=width))
               +(extra if handler=="vide" else b""))
        minf=box(b"vmhd" if handler=="vide" else b"smhd")+box(b"dinf",box(b"dref",dref))+box(b"stbl",table)
        return box(b"trak",timing(b"tkhd",tid,1000,track=True)
            +((audio_edit or b"") if handler=="soun" else b"")+box(b"mdia",
            timing(b"mdhd",scale,scale)+box(b"hdlr",bytes(8)+handler.encode("ascii"))+box(b"minf",minf)))
    return box(b"mdat",bytes(media_size))+box(b"moov",timing(b"mvhd",1000,1000)
        +track(1,"vide",12800,25,512,video_offset,4)
        +track(2,"soun",16000,16000,1,audio_offset,audio_width))


class DirectLayoutTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path=Path(tmp.name).resolve()/"fixture.mov"

    def review(self,data,**options):
        self.path.write_bytes(data)
        return inspect_mov_edits(self.path,**{"duration_ms":1000,"confirmed":True,
            "sample_expectations":EXPECTATIONS,"check_local_references":True,
            "check_chunk_layout":True,**options})

    def test_layout_from_actual_tables_and_pinned_digest(self):
        for width in (4,8):
            data=fixture(audio_width=width)
            report=self.review(data)
            self.assertEqual(report["status"],"matched",report["reason"])
            self.assertTrue(report["chunk_layout_checked"])
            self.assertTrue(report["cross_track_layout_checked"])
            self.assertEqual([row["covered_bytes"] for row in report["layout_tracks"]],[50,32000])
            self.assertEqual([row["sample_count"] for row in report["layout_tracks"]],[25,16000])
            self.assertTrue(self.review(data,expected_layout_sha256=report["chunk_layout_sha256"])["expected_layout_matched"])
            for flag in ("media_bytes_verified","data_references_verified","container_timing_verified",
                         "admission_allowed","av_sync_verified"):
                self.assertIs(report[flag],False)
            plain=self.review(data,check_chunk_layout=False)
            self.assertEqual(report["sample_timing_sha256"],plain["sample_timing_sha256"])
            self.assertFalse(plain["chunk_layout_checked"])
        self.assertEqual(self.review(fixture(audio_width=4),
            expected_layout_sha256=report["chunk_layout_sha256"])["reason"],"chunk_layout_fingerprint_changed")

    def test_actual_media_boundaries_and_cross_track_overlap(self):
        for data,reason in ((fixture(video_offset=7),"chunk_layout_video_chunk_outside_media_data"),
            (fixture(audio_offset=59),"chunk_layout_audio_chunk_outside_media_data"),
            (fixture(audio_offset=57),"chunk_layout_cross_track_chunk_overlap"),
            (fixture(video_mapping=mapping((1,24,1))),"chunk_layout_video_incomplete_mapped_samples")):
            with self.subTest(reason=reason):
                result=self.review(data)
                self.assertEqual(result["reason"],reason)
                self.assertFalse(result["chunk_layout_checked"])
                self.assertIsNone(result["chunk_layout_sha256"])

    def test_reference_prerequisite_and_read_budget(self):
        self.assertEqual(self.review(fixture(dref=EXTERNAL))["reason"],
                         "local_reference_external_or_unreviewed_data_reference")
        with self.assertRaises(ValueError):
            self.review(fixture(),check_local_references=False)
        with self.assertRaises(ValueError):
            self.review(fixture(),check_chunk_layout=False,expected_layout_sha256="f"*64)
        with patch("cliplard.mov_edit_review.MAX_CHUNKS",0):
            self.assertEqual(self.review(fixture())["reason"],"layout_table_budget")

    def test_no_media_payload_reads(self):
        read=_Reader.read
        def checked(reader,start,size):
            if start<32058 and start+size>8:
                raise AssertionError("read inside mdat")
            return read(reader,start,size)
        with patch.object(_Reader,"read",checked):
            self.assertEqual(self.review(fixture())["status"],"matched")

    @unittest.skipUnless(shutil.which("ffmpeg"),"Native media tool unavailable")
    def test_native_direct_layout(self):
        ffmpeg=str(Path(shutil.which("ffmpeg")).absolute())
        _run([ffmpeg,"-v","error","-nostdin","-f","lavfi","-i","color=c=black:s=32x32:r=25:d=1",
            "-f","lavfi","-i","anullsrc=r=16000:cl=mono:d=1","-map","0:v:0","-map","1:a:0",
            "-c:v","mpeg4","-bf","0","-c:a","pcm_s16le","-video_track_timescale","12800",
            "-f","mov","-n",str(self.path)],30,0)
        report=inspect_mov_edits(self.path,duration_ms=1000,confirmed=True,
            sample_expectations=EXPECTATIONS,check_local_references=True,check_chunk_layout=True)
        self.assertEqual(report["status"],"matched",report["reason"])
        self.assertTrue(report["cross_track_layout_checked"])
        self.assertFalse(report["media_bytes_verified"])
