import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from cliplard.campaigns import create_campaign,set_paused
from cliplard.clip_candidates import generate_candidates,review_candidate
from cliplard.clip_library import record_prepared,mark_export
from cliplard.eligibility import record_local_permission,revoke_local_permission
from cliplard.media_tools import MediaInfo
from cliplard.storage import database,register_candidate
from cliplard.transcription import Transcript,Segment,Word
from cliplard.captions import Cue,build_cues,encode_srt,export_srt


def fixture():
    return Transcript("en",5000,(
        Segment(0,1000,"Outside."),
        Segment(1000,3000,"A synthetic example.",(
            Word(1000,1200,"A"),Word(1200,2000,"synthetic"),Word(2000,3000,"example."))),
        Segment(3500,5000,"After.")))


class CueTests(unittest.TestCase):
    def test_clip_relative_times(self):
        cues=build_cues(fixture(),1000,3000)
        self.assertEqual(cues,(Cue(0,2000,"A synthetic example."),))
        self.assertEqual(encode_srt(cues,duration_ms=2000),
            b"1\n00:00:00,000 --> 00:00:02,000\nA synthetic example.\n\n")

    def test_partial_segments_use_only_complete_words(self):
        self.assertEqual(build_cues(fixture(),1100,2500),(Cue(100,900,"synthetic"),))
        self.assertEqual(build_cues(fixture(),100,800),())

    def test_word_groups_and_fallback(self):
        words=tuple(Word(i*400,(i+1)*400,str(i)) for i in range(8))
        transcript=Transcript("en",5000,(Segment(0,3200,"fixture",words),Segment(3500,5000,"fallback")))
        cues=build_cues(transcript,0,5000,mode="words")
        self.assertEqual(cues,(Cue(0,2400,"0 1 2 3 4 5"),Cue(2400,3200,"6 7"),Cue(3500,5000,"fallback")))

    def test_srt_markup_and_control_sanitization(self):
        transcript=Transcript("en",1000,(Segment(0,1000,"<b>hello</b>\n\n{tag}"),))
        text=encode_srt(build_cues(transcript,0,1000),duration_ms=1000).decode()
        self.assertNotIn("<b>",text)
        self.assertIn("＜b＞hello＜/b＞ ｛tag｝",text)

    def test_invalid_and_overlapping_cues(self):
        for cues in ((),(Cue(0,600,"a"),Cue(500,900,"b")),(Cue(0,1001,"a"),)):
            with self.assertRaises(ValueError):
                encode_srt(cues,duration_ms=1000)
        with self.assertRaises(ValueError):
            build_cues(fixture(),0,5001)


class CaptionExportTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name).resolve()
        self.data=self.root/"db"
        self.source=self.root/"source.mp4"
        self.source.write_bytes(b"synthetic source")
        self.output=self.root/"clip.mp4"
        self.output.write_bytes(b"synthetic clip")
        self.srt=self.root/"clip.srt"
        with database(self.data) as conn:
            self.campaign=create_campaign(conn,"Example").id
            set_paused(conn,self.campaign,False)
            register_candidate(conn,self.source)
            conn.execute("INSERT INTO campaign_candidates VALUES (?,?)",(self.campaign,str(self.source)))
            record_local_permission(conn,self.campaign,self.source,"Synthetic fixture",now=10)
            digest=conn.execute("SELECT sha256 FROM local_permissions").fetchone()[0]
            transcript=Transcript("en",3000,(Segment(1000,3000,"A synthetic example."),))
            conn.execute("INSERT INTO transcripts VALUES (?,?,?,?,?,?,?,?,?,?)",
                ("test",self.campaign,str(self.source),digest,"test-provider","test",0,3000,11,
                 json.dumps(transcript.to_dict())))
        with database(self.data) as conn:
            self.candidate=generate_candidates(conn,self.campaign,"test",clock=lambda:12,
                min_ms=1000,max_ms=3000,target_ms=2000)[0]["id"]
        with database(self.data) as conn:
            review_candidate(conn,self.campaign,self.candidate,"approved",clock=lambda:13)
        with database(self.data) as conn:
            from cliplard.clip_candidates import load_approved_candidate
            row=load_approved_candidate(conn,self.campaign,self.candidate,clock=lambda:14)
            self.clip=record_prepared(conn,row,self.output,hashlib.sha256(self.output.read_bytes()).hexdigest(),
                self.output.stat().st_size,MediaInfo(2,320,180,25,True),now=14)
            mark_export(conn,self.clip,"exported")

    def export(self):
        with database(self.data) as conn:
            return export_srt(conn,self.campaign,self.clip,self.srt,clock=lambda:15)

    def test_safe_export_provenance_and_no_overwrite(self):
        result=self.export()
        self.assertEqual(result["cue_count"],1)
        self.assertEqual(result["sha256"],hashlib.sha256(self.srt.read_bytes()).hexdigest())
        self.assertEqual(result["clip_sha256"],hashlib.sha256(self.output.read_bytes()).hexdigest())
        self.assertIn("00:00:02,000",self.srt.read_text(encoding="utf-8"))
        with self.assertRaises(FileExistsError):
            self.export()
        self.assertEqual(list(self.root.glob(".cliplard-captions-*")),[])

    def test_changed_output_or_revocation_blocks_export(self):
        self.output.write_bytes(b"modified clip")
        with self.assertRaises(ValueError):
            self.export()
        self.output.write_bytes(b"synthetic clip")
        with database(self.data) as conn:
            revoke_local_permission(conn,self.campaign,self.source)
        with self.assertRaises(ValueError):
            self.export()
        self.assertFalse(self.srt.exists())

    def test_collision_preserves_existing_file(self):
        def collide(stage,dest):
            dest.write_bytes(b"existing subtitle")
            raise FileExistsError("synthetic collision")
        with patch("cliplard.captions.os.link",side_effect=collide),self.assertRaises(FileExistsError):
            self.export()
        self.assertEqual(self.srt.read_bytes(),b"existing subtitle")
        self.assertEqual(list(self.root.glob(".cliplard-captions-*")),[])

    def test_final_recheck_rejects_changed_candidate(self):
        import cliplard.captions as captions
        original=captions.encode_srt
        def reject(*args,**kwargs):
            result=original(*args,**kwargs)
            with database(self.data) as conn:
                review_candidate(conn,self.campaign,self.candidate,"rejected",clock=lambda:15)
            return result
        with patch("cliplard.captions.encode_srt",side_effect=reject),self.assertRaises(ValueError):
            self.export()
        self.assertFalse(self.srt.exists())
