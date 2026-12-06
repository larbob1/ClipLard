import struct
import tempfile
from pathlib import Path
import unittest
import shutil

from cliplard.mov_local_references import review_local_references
from cliplard.mov_edit_review import inspect_mov_edits
from cliplard.media_tools import _run
from test_mov_edit_review import box,timing
from test_mov_sample_timing import payload
from test_mov_sample_tables import EXPECTATIONS


def description(handler,reference=1,child=None):
    prefix=bytes(6)+struct.pack(">H",reference)
    if handler=="vide":
        body=prefix+bytes(70)+(box(b"esds",b"opaque") if child is None else child)
        entry=box(b"mp4v",body)
    else:
        body=prefix+bytes(8)+struct.pack(">HHHHI",1,16,0,0,16000*65536)
        entry=box(b"sowt",body+(b"" if child is None else child))
    return struct.pack(">II",0,1)+entry


LOCAL=struct.pack(">II",0,1)+box(b"url ",struct.pack(">I",1))
EXTERNAL=struct.pack(">II",0,1)+box(b"url ",bytes(4)+b"not-read")


def fixture(dref=LOCAL,reference=1):
    def track(tid,handler,scale,count,delta):
        table=box(b"stsd",description(handler,reference))+box(b"stts",payload((count,delta)))+box(b"stsc")
        table+=box(b"stsz",struct.pack(">III",0,2,count))+box(b"stco")
        minf=box(b"vmhd" if handler=="vide" else b"smhd")+box(b"dinf",box(b"dref",dref))+box(b"stbl",table)
        return box(b"trak",timing(b"tkhd",tid,1000,track=True)+box(b"mdia",timing(b"mdhd",scale,scale)
            +box(b"hdlr",bytes(8)+handler.encode("ascii"))+box(b"minf",minf)))
    return box(b"mdat",b"synthetic")+box(b"moov",timing(b"mvhd",1000,1000)
        +track(1,"vide",12800,25,512)+track(2,"soun",16000,16000,1))


class LocalReferenceTests(unittest.TestCase):
    def test_exact_local_and_fingerprint(self):
        for handler,rate in (("vide",None),("soun",16000)):
            options={"handler":handler,"sample_rate":rate}
            data=description(handler)
            report=review_local_references(data,LOCAL,**options)
            self.assertEqual(report["status"],"matched",report["reason"])
            self.assertTrue(report["direct_local_reference_checked"])
            self.assertFalse(report["data_references_verified"])
            self.assertTrue(review_local_references(data,LOCAL,expected_sha256=report["reference_sha256"],
                **options)["expected_matched"])
            self.assertEqual(review_local_references(data,LOCAL,expected_sha256="f"*64,
                **options)["reason"],"reference_fingerprint_changed")

    def test_external_and_ambiguous_references_rejected(self):
        for dref in (EXTERNAL,LOCAL+b"x",struct.pack(">II",0,2)+LOCAL[8:]*2):
            self.assertEqual(review_local_references(description("vide"),dref,handler="vide")["status"],"unsupported")
        self.assertEqual(review_local_references(description("vide",reference=2),LOCAL,handler="vide")["reason"],
                         "sample_entry_reference_unsupported")

    def test_unsupported_description_and_children(self):
        self.assertEqual(review_local_references(description("vide",child=box(b"wave")),LOCAL,
                         handler="vide")["reason"],"sample_child_unsupported")
        self.assertEqual(review_local_references(description("vide",child=b""),LOCAL,
                         handler="vide")["reason"],"mpeg4_description_missing")
        self.assertEqual(review_local_references(description("soun"),LOCAL,
                         handler="soun",sample_rate=48000)["reason"],"pcm_sample_entry_unsupported")
        self.assertEqual(review_local_references(description("vide")[:-1],LOCAL,
                         handler="vide")["reason"],"sample_description_extent")

    def test_optional_direct_reference_traversal(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp).resolve()/"fixture.mov"
            options={"duration_ms":1000,"confirmed":True,"sample_expectations":EXPECTATIONS}
            path.write_bytes(fixture())
            plain=inspect_mov_edits(path,**options)
            checked=inspect_mov_edits(path,check_local_references=True,**options)
            self.assertEqual(checked["status"],"matched",checked["reason"])
            self.assertTrue(checked["direct_local_references_checked"])
            self.assertFalse(checked["data_references_verified"])
            self.assertEqual(plain["edit_sha256"],checked["edit_sha256"])
            self.assertNotEqual(plain["sample_timing_sha256"],checked["sample_timing_sha256"])
            path.write_bytes(fixture(EXTERNAL))
            rejected=inspect_mov_edits(path,check_local_references=True,**options)
            self.assertEqual(rejected["reason"],"local_reference_external_or_unreviewed_data_reference")
            self.assertFalse(rejected["direct_local_references_checked"])

    @unittest.skipUnless(shutil.which("ffmpeg"),"Native media tool unavailable")
    def test_native_local_reference_profile(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp).resolve()/"fixture.mov"
            ffmpeg=str(Path(shutil.which("ffmpeg")).absolute())
            _run([ffmpeg,"-v","error","-nostdin","-f","lavfi","-i","color=c=black:s=32x32:r=25:d=1",
                "-f","lavfi","-i","anullsrc=r=16000:cl=mono:d=1","-map","0:v:0","-map","1:a:0",
                "-c:v","mpeg4","-bf","0","-c:a","pcm_s16le","-video_track_timescale","12800",
                "-f","mov","-n",str(path)],30,0)
            report=inspect_mov_edits(path,duration_ms=1000,confirmed=True,
                sample_expectations=EXPECTATIONS,check_local_references=True)
            self.assertEqual(report["status"],"matched",report["reason"])
            self.assertTrue(report["direct_local_references_checked"])
