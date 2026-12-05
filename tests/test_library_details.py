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
from cliplard.library_details import detail,lineage,integrity_summary,queue_rerender
from cliplard.media_tasks import request
from cliplard.media_tools import MediaInfo
from cliplard.storage import database,register_candidate
from cliplard.transcription import Transcript,Segment


class LibraryDetailsTests(unittest.TestCase):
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

    def detail(self,conn):
        return detail(conn,self.cid,self.clip,clock=self.clock)

    def queue(self,conn,revision,destination=None,**options):
        return queue_rerender(conn,self.cid,self.clip,destination or self.root/"new.mp4",
                              expected_revision=revision,clock=self.clock,**options)

    def test_detail_and_lineage_are_metadata_only(self):
        with database(self.data) as conn:
            report=self.detail(conn)
            self.assertEqual(report["export"]["filename"],"export.mp4")
            self.assertEqual(report["candidate"]["id"],self.candidate)
            self.assertEqual(report["source"]["transcript_id"],"t")
            self.assertEqual(report["integrity"],"not_checked")
            self.assertNotIn(str(self.root),json.dumps(report))
            self.assertIsNotNone(report["rerender_revision"])
            for i in range(26):
                self.export(conn,self.root/("old"+str(i)+".mp4"),"failed")
            first=lineage(conn,self.cid,self.candidate)
            second=lineage(conn,self.cid,self.candidate,page=99)
            self.assertEqual((first["total"],len(first["exports"]),len(second["exports"])),(27,25,2))
            self.assertEqual(second["page"],1)

    def test_integrity_summary_separates_eligibility(self):
        with database(self.data) as conn:
            missing=self.export(conn,self.root/"missing.mp4","exported")
            failed=self.export(conn,self.root/"failed.mp4","failed")
            report=integrity_summary(conn,self.cid,[self.clip,missing,failed],clock=self.clock)
            self.assertEqual(report["counts"],{"verified":1,"changed":0,"missing":1,"unavailable":0,"not_checked":1})
            self.assertEqual(report["local_processing_eligible"],1)
            revoke_local_permission(conn,self.cid,self.source)
            conn.commit()
            report=integrity_summary(conn,self.cid,[self.clip],clock=self.clock)
            self.assertEqual(report["counts"]["verified"],1)
            self.assertEqual(report["local_processing_eligible"],0)

    def test_confirmed_repeat_render_uses_candidate_and_deduplicates(self):
        with database(self.data) as conn:
            revision=self.detail(conn)["rerender_revision"]
            with self.assertRaises(ValueError):
                self.queue(conn,revision)
            a=self.queue(conn,revision,confirmed=True)
            b=self.queue(conn,revision,confirmed=True)
            self.assertEqual(a,b)
            data=request(conn,a["task"]["id"])
            self.assertEqual(data["candidate"]["id"],self.candidate)
            self.assertEqual(data["destination"],str(self.root/"new.mp4"))
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM rendered_clips").fetchone()[0],1)
            self.assertFalse((self.root/"new.mp4").exists())
            self.assertEqual(self.output.read_bytes(),b"export bytes")

    def test_existing_and_historical_destinations_blocked(self):
        with database(self.data) as conn:
            old=self.root/"old.mp4"
            self.export(conn,old,"failed")
            revision=self.detail(conn)["rerender_revision"]
            for path in (self.output,old,self.source,Path("relative.mp4")):
                with self.assertRaises(ValueError):
                    self.queue(conn,revision,path,confirmed=True)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM media_tasks").fetchone()[0],0)

    def test_stale_approval_and_permission_fence_requests(self):
        with database(self.data) as conn:
            revision=self.detail(conn)["rerender_revision"]
            review_candidate(conn,self.cid,self.candidate,"approved",clock=lambda:21)
            conn.commit()
            self.clock=lambda:22
            self.assertIsNone(self.detail(conn)["rerender_revision"])
            with self.assertRaises(ValueError):
                self.queue(conn,revision,confirmed=True)

    def test_cross_campaign_and_bounded_summary(self):
        with database(self.data) as conn:
            other=create_campaign(conn,"Other").id
            conn.commit()
            for callback in (lambda:detail(conn,other,self.clip),lambda:lineage(conn,other,self.candidate),
                    lambda:integrity_summary(conn,other,[self.clip]),lambda:integrity_summary(conn,self.cid,[self.clip]*2),
                    lambda:integrity_summary(conn,self.cid,[]),lambda:lineage(conn,self.cid,self.candidate,page=True)):
                with self.assertRaises(ValueError):
                    callback()

    def test_missing_output_can_be_rendered_to_new_path(self):
        self.output.unlink()
        with database(self.data) as conn:
            revision=self.detail(conn)["rerender_revision"]
            result=self.queue(conn,revision,confirmed=True)
            self.assertEqual(result["task"]["state"],"queued")
            self.assertFalse(self.output.exists())

    def test_invalid_export_metadata_is_not_missing_or_eligible(self):
        from cliplard.clip_library import MAX_OUTPUT_BYTES,reconcile_export,verify_clip
        from cliplard.export_review import preview
        self.output.unlink()
        with database(self.data) as conn:
            prepared=self.export(conn,self.root/"absent.mp4","prepared")
            for identifier in (self.clip,prepared):
                conn.execute("UPDATE rendered_clips SET size_bytes=? WHERE id=?",
                             (MAX_OUTPUT_BYTES,identifier))
            conn.commit()
            with patch("cliplard.clip_library.Path") as path:
                result=verify_clip(conn,self.cid,self.clip,clock=self.clock)
                self.assertEqual(result["integrity"],"unavailable")
                self.assertFalse(result["local_processing_eligible"])
                for action in ("adopt","abandon"):
                    with self.assertRaises(ValueError):
                        reconcile_export(conn,self.cid,prepared,action,confirmed=True,clock=self.clock)
                path.assert_not_called()
            report=preview(conn,self.cid,self.clip,verify_bytes=True,clock=self.clock)
            self.assertEqual(report["integrity"],"not_checked")
            self.assertIn("recorded_size_outside_limit",report["warnings"])
            self.assertIn("output_verification_not_attempted",report["warnings"])
            self.assertEqual(conn.execute("SELECT state FROM rendered_clips WHERE id=?",
                                          (prepared,)).fetchone()[0],"prepared")

    def test_lineage_page_uses_constant_queries_and_preserves_order(self):
        from cliplard.clip_library import _row as export_row
        from cliplard.library_details import _public
        with database(self.data) as conn:
            for i in range(26):
                self.export(conn,self.root/("history"+str(i)+".mp4"),"failed")
            expected=[_public(export_row(conn,self.cid,i[0])) for i in conn.execute(
                "SELECT id FROM rendered_clips WHERE candidate_id=? ORDER BY created_at DESC,id",
                (self.candidate,))]
            for page,wanted in ((0,expected[:25]),(1,expected[25:]),(99,expected[25:])):
                statements=[]
                conn.set_trace_callback(statements.append)
                try:
                    with patch("cliplard.library_details.export_row",side_effect=AssertionError("per-row query")):
                        report=lineage(conn,self.cid,self.candidate,page=page)
                finally:
                    conn.set_trace_callback(None)
                self.assertEqual(report["exports"],wanted)
                self.assertEqual(report["total"],27)
                self.assertEqual(sum(s.lstrip().upper().startswith("SELECT") for s in statements),3)
                self.assertFalse(conn.in_transaction)
                self.assertNotIn(str(self.root),json.dumps(report))

    def test_ineligible_historical_details_skip_source_verification(self):
        with database(self.data) as conn:
            failed=self.export(conn,self.root/"failed.mp4","failed")
            prepared=self.export(conn,self.root/"prepared.mp4","prepared")
            with patch("cliplard.library_details._base",side_effect=AssertionError("unneeded source verification")):
                for identifier in (failed,prepared):
                    report=detail(conn,self.cid,identifier,clock=self.clock)
                    self.assertIsNone(report["rerender_revision"])
                    self.assertEqual(report["integrity"],"not_checked")
                review_candidate(conn,self.cid,self.candidate,"approved",clock=lambda:21)
                conn.commit()
                report=detail(conn,self.cid,self.clip,clock=lambda:22)
                self.assertIsNone(report["rerender_revision"])
            self.assertFalse(conn.in_transaction)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM media_tasks").fetchone()[0],0)
