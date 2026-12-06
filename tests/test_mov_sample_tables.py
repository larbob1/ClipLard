import struct
import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch
import shutil

from cliplard.mov_edit_review import inspect_mov_edits
from cliplard.media_tools import _run
from test_mov_edit_review import box,timing
from test_mov_sample_timing import payload


EXPECTATIONS={"vide":{"expected_samples":25,"expected_ticks":12800,"expected_delta":512},
              "soun":{"expected_samples":16000,"expected_ticks":16000,"expected_delta":1}}


def fixture(*,video_runs=((25,512),),video_count=25,extra=b"",offsets=b"",video_table=None,audio_edit=None):
    def track(tid,handler,scale,count,delta):
        runs=video_runs if handler==b"vide" else ((count,delta),)
        n=video_count if handler==b"vide" else count
        table=(box(b"stsd")+box(b"stts",payload(*runs))+box(b"stsc")
               +box(b"stsz",struct.pack(">III",0,2,n))+box(b"stco")
               +(extra+offsets if handler==b"vide" else b""))
        if handler==b"vide" and video_table is not None:
            table=video_table
        return box(b"trak",timing(b"tkhd",tid,1000,track=True)+(audio_edit or b"" if handler==b"soun" else b"")+box(b"mdia",
            timing(b"mdhd",scale,scale)+box(b"hdlr",bytes(8)+handler)+box(b"minf",
                box(b"vmhd" if handler==b"vide" else b"smhd")+box(b"dinf")+box(b"stbl",table))))
    return box(b"ftyp",b"qt  ")+box(b"mdat",b"synthetic")+box(b"moov",
        timing(b"mvhd",1000,1000)+track(1,b"vide",12800,25,512)+track(2,b"soun",16000,16000,1))


class MovSampleTableTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path=Path(tmp.name).resolve()/"fixture.mov"

    def review(self,data,**options):
        self.path.write_bytes(data)
        return inspect_mov_edits(self.path,**{"duration_ms":1000,"confirmed":True,
            "sample_expectations":EXPECTATIONS,**options})

    def test_exact_coverage_and_digest(self):
        report=self.review(fixture())
        self.assertEqual(report["status"],"matched",report["reason"])
        self.assertTrue(report["sample_timing_checked"])
        self.assertEqual([t["sample_count"] for t in report["sample_tracks"]],[25,16000])
        self.assertFalse(report["container_timing_verified"])
        self.assertTrue(self.review(fixture(),expected_sample_sha256=report["sample_timing_sha256"])["expected_sample_matched"])
        self.assertEqual(self.review(fixture(video_runs=((10,512),(15,512))),
            expected_sample_sha256=report["sample_timing_sha256"])["reason"],"sample_timing_fingerprint_changed")
        plain=self.review(fixture(),sample_expectations=None)
        self.assertEqual(plain["edit_sha256"],report["edit_sha256"])
        self.assertFalse(plain["sample_timing_checked"])

    def test_rejects_composition_offsets_and_duplicate_timing(self):
        for extra,reason in ((box(b"ctts",payload((25,0))),"composition_offsets_unsupported"),
            (box(b"stts",payload((25,512))),"missing_or_duplicate_box"),
            (box(b"co64"),"chunk_offset_table_ambiguous"),(box(b"sgpd"),"unreviewed_box")):
            with self.subTest(reason=reason):
                result=self.review(fixture(extra=extra))
                self.assertEqual(result["reason"],reason)
                self.assertIsNone(result["sample_timing_sha256"])

    def test_native_counts_and_declared_sample_count_must_agree(self):
        for data,reason in ((fixture(video_runs=((24,512),)),"stts_incomplete_sample_coverage"),
            (fixture(video_count=24),"stsz_sample_count_differs"),
            (fixture(video_runs=((25,511),)),"stts_sample_duration_differs")):
            self.assertEqual(self.review(data)["reason"],reason)
        wrong={**EXPECTATIONS,"vide":{"expected_samples":24,"expected_delta":512,"expected_ticks":12288}}
        self.assertEqual(self.review(fixture(),sample_expectations=wrong)["reason"],"sample_media_duration_differs")

    def test_budget_and_missing_tables(self):
        with patch("cliplard.mov_edit_review.MAX_ENTRIES",1):
            self.assertEqual(self.review(fixture(video_runs=((10,512),(15,512))))["reason"],"stts_entry_budget_exceeded")
        self.assertEqual(self.review(fixture(video_table=b""))["reason"],"missing_or_duplicate_box")
        with self.assertRaises(ValueError):
            self.review(fixture(),sample_expectations=None,expected_sample_sha256="f"*64)

    @unittest.skipUnless(shutil.which("ffmpeg"),"Native media tool unavailable")
    def test_native_constant_rate_mov_sample_tables(self):
        ffmpeg=str(Path(shutil.which("ffmpeg")).absolute())
        _run([ffmpeg,"-v","error","-nostdin","-f","lavfi","-i","color=c=black:s=32x32:r=25:d=1",
            "-f","lavfi","-i","anullsrc=r=16000:cl=mono:d=1","-map","0:v:0","-map","1:a:0",
            "-c:v","mpeg4","-bf","0","-c:a","pcm_s16le","-video_track_timescale","12800",
            "-f","mov","-n",str(self.path)],30,0)
        report=inspect_mov_edits(self.path,duration_ms=1000,confirmed=True,sample_expectations=EXPECTATIONS)
        self.assertEqual(report["status"],"matched",report["reason"])
        self.assertTrue(report["sample_timing_checked"])
        self.assertFalse(report["container_timing_verified"])
