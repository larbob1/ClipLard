from pathlib import Path
import shutil
import struct
import tempfile
import unittest
from unittest.mock import patch

from cliplard.mov_edit_review import inspect_mov_edits
from cliplard.media_tools import _run


def box(kind,payload=b"",extended=False):
    if extended:
        return struct.pack(">I4sQ",1,kind,len(payload)+16)+payload
    return struct.pack(">I4s",len(payload)+8,kind)+payload


def timing(kind,scale,duration,version=0,track=False):
    prefix=bytes([version])+bytes(3)+(bytes(16) if version else bytes(8))
    if track:
        body=struct.pack(">IIQ" if version else ">III",scale,0,duration)
    else:
        body=struct.pack(">IQ" if version else ">II",scale,duration)
    return box(kind,prefix+body)


def edit(entries,version=0):
    return box(b"edts",box(b"elst",struct.pack(">B3sI",version,bytes(3),len(entries))+
        b"".join(struct.pack(">Qqhh" if version else ">Iihh",*row) for row in entries)))


def fixture(audio_edit=None,video_edit=None,version=0,extra=b"",audio_duration=16000):
    def track(tid,handler,scale,duration,edits):
        return box(b"trak",timing(b"tkhd",tid,1000,version,True)+(edits or b"")+
            box(b"mdia",timing(b"mdhd",scale,duration,version)+
                box(b"hdlr",bytes(8)+handler)+box(b"minf")))
    return box(b"ftyp",b"qt  ")+box(b"mdat",b"synthetic") + box(b"moov",
        timing(b"mvhd",1000,1000,version)+track(1,b"vide",12800,12800,video_edit)+
        track(2,b"soun",16000,audio_duration,audio_edit)+extra,extended=True)


class MovEditTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.path=Path(tmp.name).resolve()/"fixture.mov"

    def review(self,data,**options):
        self.path.write_bytes(data)
        return inspect_mov_edits(self.path,**{"duration_ms":1000,"confirmed":True,**options})

    def test_absent_identity_version_one_and_digest(self):
        for version in (0,1):
            data=fixture(audio_edit=edit([(1000,0,1,0)],version),version=version)
            report=self.review(data)
            self.assertEqual(report["status"],"matched",report["reason"])
            self.assertEqual([t["edit"] for t in report["tracks"]],["absent","identity"])
            self.assertTrue(self.review(data,expected_edit_sha256=report["edit_sha256"])["expected_edit_matched"])
            self.assertEqual(self.review(fixture(),expected_edit_sha256=report["edit_sha256"])["reason"],
                             "edit_fingerprint_changed")
            self.assertFalse(report["container_timing_verified"])
            self.assertFalse(report["admission_allowed"])

    def test_empty_delayed_trimmed_scaled_and_short_edits(self):
        for rows,reason in (([],"multiple_or_empty_edits"),
                ([(200,-1,1,0),(800,0,1,0)],"multiple_or_empty_edits"),
                ([(1000,-1,1,0)],"nonidentity_media_time"),
                ([(1000,1,1,0)],"nonidentity_media_time"),
                ([(1000,0,0,0)],"nonidentity_media_rate"),
                ([(1000,0,1,1)],"nonidentity_media_rate"),
                ([(999,0,1,0)],"edit_duration_differs")):
            with self.subTest(reason=reason):
                report=self.review(fixture(audio_edit=edit(rows)))
                self.assertEqual(report["reason"],reason)
                self.assertIsNone(report["edit_sha256"])

    def test_duration_and_unknown_movie_structure(self):
        self.assertEqual(self.review(fixture(audio_duration=15999))["reason"],"media_duration_differs")
        self.assertEqual(self.review(fixture(extra=box(b"mvex")))["reason"],"unreviewed_box")
        self.assertEqual(self.review(fixture()+box(b"moof"))["reason"],"unreviewed_box")
        self.assertEqual(self.review(fixture()+struct.pack(">I4s",0,b"free"))["reason"],"open_ended_box")

    def test_malformed_extents_and_budget(self):
        for data in (fixture()[:-1],fixture()+b"x",struct.pack(">I4s",4,b"moov")):
            self.assertEqual(self.review(data)["status"],"invalid")
        with patch("cliplard.mov_edit_review.MAX_BOXES",2):
            self.assertEqual(self.review(fixture())["reason"],"box_budget_exceeded")
        bad=box(b"edts",box(b"elst",struct.pack(">B3sI",0,bytes(3),2)))
        self.assertEqual(self.review(fixture(audio_edit=bad))["reason"],"edit_list_extent_invalid")

    def test_selection_and_no_media_reads(self):
        with self.assertRaises(ValueError):
            self.review(fixture(),confirmed=False)
        from cliplard.mov_edit_review import _Reader
        original=_Reader.read
        reads=[]
        def tracked(reader,start,size):
            reads.append(size)
            return original(reader,start,size)
        with patch.object(_Reader,"read",tracked):
            self.assertEqual(self.review(fixture())["status"],"matched")
        self.assertLessEqual(max(reads),20)

    def test_cross_api_stat_compatibility_retains_descriptor_drift_check(self):
        from types import SimpleNamespace
        from cliplard.transcription_runtime_review import _same_opened_file
        self.path.write_bytes(fixture())
        info=self.path.stat()
        initial=SimpleNamespace(**{key:getattr(info,key) for key in
            ("st_dev","st_ino","st_size","st_mtime_ns","st_ctime_ns","st_mode")})
        initial.st_ino+=1
        initial.st_ctime_ns+=1
        with patch("cliplard.mov_edit_review._same_opened_file",
                   side_effect=lambda a,b,**kw:_same_opened_file(a,b,windows=True)):
            with patch("cliplard.mov_edit_review.os.fstat",side_effect=(initial,initial)):
                result=inspect_mov_edits(self.path,duration_ms=1000,confirmed=True)
                self.assertEqual(result["status"],"matched")
            changed=SimpleNamespace(**vars(initial))
            changed.st_mtime_ns+=1
            with patch("cliplard.mov_edit_review.os.fstat",side_effect=(initial,changed)):
                with self.assertRaisesRegex(ValueError,"snapshot changed"):
                    inspect_mov_edits(self.path,duration_ms=1000,confirmed=True)
            changed=SimpleNamespace(**vars(initial))
            changed.st_size+=1
            with patch("cliplard.mov_edit_review.os.fstat",return_value=changed):
                with self.assertRaisesRegex(ValueError,"snapshot changed"):
                    inspect_mov_edits(self.path,duration_ms=1000,confirmed=True)

    @unittest.skipUnless(shutil.which("ffmpeg"),"Native media tool unavailable")
    def test_native_aligned_and_delayed_mov_edit_lists(self):
        ffmpeg=str(Path(shutil.which("ffmpeg")).absolute())
        for name,offset,duration,status in (("aligned","0","1","matched"),
                ("delayed","0.2","0.8","unsupported")):
            media=self.path.parent/(name+".mov")
            _run([ffmpeg,"-v","error","-nostdin","-f","lavfi","-i","color=c=black:s=32x32:r=25:d=1",
                "-itsoffset",offset,"-f","lavfi","-i","anullsrc=r=16000:cl=mono:d="+duration,
                "-map","0:v:0","-map","1:a:0","-c:v","mpeg4","-bf","0","-c:a","pcm_s16le",
                "-f","mov","-n",str(media)],30,0)
            report=inspect_mov_edits(media,duration_ms=1000,confirmed=True)
            self.assertEqual(report["status"],status,report["reason"])
            self.assertFalse(report["container_timing_verified"])
