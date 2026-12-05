import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from cliplard.campaigns import create_campaign,set_paused
from cliplard.clip_candidates import generate_candidates,review_candidate,_row
from cliplard.clip_library import record_prepared,mark_export
from cliplard.eligibility import record_local_permission,revoke_local_permission
from cliplard.media_tools import MediaInfo
from cliplard.media_slots import list_slots
from cliplard.resources import Resources,GIB
from cliplard.render_quality import summarize_frames,inspect_export,duplicates,FRAME_BYTES
from cliplard.storage import database,register_candidate
from cliplard.transcription import Transcript,Segment


class QualityTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name).resolve()
        self.data=self.root/"db"
        self.source=self.root/"source.mp4"
        self.source.write_bytes(b"synthetic")
        self.output=self.root/"export.mp4"
        self.output.write_bytes(b"export bytes")
        self.clock=lambda:20
        with database(self.data) as conn:
            self.cid=create_campaign(conn,"Library").id
            set_paused(conn,self.cid,False)
            register_candidate(conn,self.source)
            conn.execute("INSERT INTO campaign_candidates VALUES (?,?)",(self.cid,str(self.source)))
            record_local_permission(conn,self.cid,self.source,"Synthetic",now=10)
            sha=conn.execute("SELECT sha256 FROM local_permissions").fetchone()[0]
            t=Transcript("en",6000,(Segment(1000,5000,"Example."),))
            conn.execute("INSERT INTO transcripts VALUES (?,?,?,?,?,?,?,?,?,?)",
                ("t",self.cid,str(self.source),sha,"fixture-test","test",0,6000,11,json.dumps(t.to_dict())))
        with database(self.data) as conn:
            self.candidate=generate_candidates(conn,self.cid,"t",clock=lambda:12,
                min_ms=1000,max_ms=6000,target_ms=4000)[0]["id"]
        with database(self.data) as conn:
            review_candidate(conn,self.cid,self.candidate,"approved",clock=lambda:13)
        with database(self.data) as conn:
            self.clip=self.export(conn,self.output,"exported")

    def export(self,conn,path,state):
        row=_row(conn,self.cid,self.candidate)
        payload=b"export bytes"
        identifier=record_prepared(conn,row,path,hashlib.sha256(payload).hexdigest(),len(payload),
                                   MediaInfo(4,320,180,25,True),now=15)
        if state!="prepared":
            mark_export(conn,identifier,state)
        conn.commit()
        return identifier


    def inspect(self,conn,*,failure=None,after=None):
        tool=self.root/"tool.exe"
        tool.touch()
        calls=[]
        def run(args,timeout,max_output):
            self.assertNotIn(str(self.output),args)
            calls.append(args)
            if failure is not None and len(calls)==failure:
                raise ValueError("fixture")
            if len(calls)==1:
                return b""
            if len(calls)==2:
                return b"\0"*FRAME_BYTES+bytes([200])*FRAME_BYTES*7
            if after:
                after()
            return b"\x00\x04\x00\xfc"*64000
        with patch("cliplard.render_quality.validate_output",return_value=MediaInfo(4,320,180,25,True)), \
             patch("cliplard.render_quality._run",side_effect=run):
            result=inspect_export(conn,self.cid,self.clip,Resources(30*GIB,8*GIB,10),
                                  tool,tool,clock=self.clock)
        self.assertEqual(list_slots(conn),[])
        return result,calls

    def test_black_samples_and_coverage(self):
        result=summarize_frames(bytes([20])*FRAME_BYTES+bytes([21])*FRAME_BYTES,expected_seconds=1)
        self.assertEqual(result["black_sample_indices"],[0])
        self.assertEqual(result["black_sample_fraction"],.5)
        for raw in (b"",b"x",bytes(FRAME_BYTES)*6):
            with self.assertRaises(ValueError):
                summarize_frames(raw,expected_seconds=1)

    def test_quality_warning_and_snapshot(self):
        with database(self.data) as conn:
            report,calls=self.inspect(conn)
            self.assertEqual(report["decode"],"passed")
            self.assertEqual(report["warnings"],["black_samples"])
            self.assertEqual(report["status"],"review_required")
            self.assertEqual(report["video"]["black_sample_indices"],[0])
            self.assertEqual(report["audio"]["duration_ms"],4000)
            self.assertEqual(len(calls),3)
            self.assertFalse(report["publishing_enabled"])
            self.assertEqual(self.output.read_bytes(),b"export bytes")

    def test_decode_failure_stops_sampling(self):
        with database(self.data) as conn:
            report,calls=self.inspect(conn,failure=1)
            self.assertEqual(report["decode"],"failed")
            self.assertEqual(report["warnings"],["decode_failed"])
            self.assertIsNone(report["video"])
            self.assertIsNone(report["audio"])
            self.assertEqual(len(calls),1)

    def test_sampling_failure_is_visible(self):
        with database(self.data) as conn:
            report,_=self.inspect(conn,failure=2)
            self.assertIn("video_sampling_failed",report["warnings"])
            self.assertIsNotNone(report["audio"])

    def test_recorded_duplicates_are_scoped_and_unverified(self):
        with database(self.data) as conn:
            other=self.export(conn,self.root/"missing.mp4","exported")
            self.export(conn,self.root/"failed.mp4","failed")
            self.assertEqual(duplicates(conn,self.cid,self.clip)["matching_record_ids"],[other])
            report,_=self.inspect(conn)
            self.assertFalse(report["duplicates"]["other_files_verified"])
            self.assertIn("recorded_duplicate",report["warnings"])

    def test_changed_export_denied_before_decoder(self):
        self.output.write_bytes(b"changed data")
        with database(self.data) as conn:
            with patch("cliplard.render_quality._run") as run:
                with self.assertRaises(ValueError):
                    inspect_export(conn,self.cid,self.clip,Resources(30*GIB,8*GIB,10),self.output,self.output,clock=self.clock)
                run.assert_not_called()
            self.assertEqual(list_slots(conn),[])

    def test_revocation_during_inspection_blocks_report(self):
        def revoke():
            with database(self.data) as other:
                revoke_local_permission(other,self.cid,self.source)
        with database(self.data) as conn:
            with self.assertRaises(ValueError):
                self.inspect(conn,after=revoke)
            self.assertEqual(list_slots(conn),[])
