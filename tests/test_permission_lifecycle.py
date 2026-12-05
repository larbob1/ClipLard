import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from cliplard.campaigns import create_campaign,set_paused
from cliplard.storage import database,register_candidate
from cliplard.desktop_permissions import source_detail,change_permission
from cliplard.permission_evidence import encode_evidence,evidence_summary
from cliplard.permission_lifecycle import permission_warnings,revocation_impact,export_manifest
from cliplard.eligibility import record_local_permission,revoke_local_permission
from cliplard.transcription import Transcript,Segment
from cliplard.clip_candidates import generate_candidates,_row,review_candidate
from cliplard.clip_library import record_prepared,mark_export
from cliplard.media_tools import MediaInfo
from cliplard.media_tasks import enqueue_transcribe,enqueue_render


class LifecycleTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name).resolve()
        self.data=self.root/"db"
        self.evidence={"kind":"written_permission","reference":"private evidence reference",
                       "attribution":{"creator":"Example creator","title":"Example work","credit":"Credit text"}}
        with database(self.data) as conn:
            self.cid=create_campaign(conn,"Alpha").id
            self.other=create_campaign(conn,"Other").id
            set_paused(conn,self.cid,False)
            self.source=self.add(conn,"source.mp4")
        self.sid=hashlib.sha256((self.cid+"\0"+str(self.source)).encode()).hexdigest()

    def add(self,conn,name):
        path=self.root/name
        path.write_bytes(b"synthetic")
        register_candidate(conn,path)
        conn.execute("INSERT INTO campaign_candidates VALUES (?,?)",(self.cid,str(path)))
        return path

    def record(self,conn):
        detail=source_detail(conn,self.cid,self.sid)
        payload={"action":"record","campaign_id":self.cid,"source_id":self.sid,"revision":detail["revision"],
                 "confirmed":True,"evidence":self.evidence,"expires_at":100000}
        return change_permission(conn,json.dumps(payload),clock=lambda:10)

    def export(self,conn):
        digest=conn.execute("SELECT sha256 FROM local_permissions WHERE campaign_id=? AND path=?",
                            (self.cid,str(self.source))).fetchone()[0]
        transcript=Transcript("en",30000,(Segment(0,30000,"Synthetic example."),))
        conn.execute("INSERT INTO transcripts VALUES (?,?,?,?,?,?,?,?,?,?)",
                     ("fixture-production",self.cid,str(self.source),digest,"test-provider","test",0,30000,11,
                      json.dumps(transcript.to_dict())))
        conn.commit()
        candidate=generate_candidates(conn,self.cid,"fixture-production",clock=lambda:12)[0]["id"]
        conn.commit()
        with conn:
            review_candidate(conn,self.cid,candidate,"approved",clock=lambda:14)
        output=self.root/"export.mp4"
        output.write_bytes(b"export fixture")
        identifier=record_prepared(conn,_row(conn,self.cid,candidate),output,
            hashlib.sha256(output.read_bytes()).hexdigest(),output.stat().st_size,MediaInfo(30,320,180,25,True),now=15)
        mark_export(conn,identifier,"exported")
        conn.commit()
        return candidate,identifier

    def test_structured_evidence_and_legacy(self):
        with database(self.data) as conn:
            self.record(conn)
            value=conn.execute("SELECT evidence FROM local_permissions").fetchone()[0]
            self.assertEqual(value,encode_evidence(self.evidence))
            summary=evidence_summary(value)
            self.assertEqual(summary["attribution"]["creator"],"Example creator")
            self.assertNotIn("private evidence",json.dumps(summary))
            self.assertEqual(evidence_summary("legacy reference")["kind"],"legacy")

    def test_invalid_structured_evidence(self):
        for value in ({**self.evidence,"kind":"unknown"},{**self.evidence,"reference":""},
                      {**self.evidence,"attribution":{"credit":"x"}},{**self.evidence,"reference":"x"*1001}):
            with self.assertRaises(ValueError):
                encode_evidence(value)

    def test_warnings_boundaries(self):
        with database(self.data) as conn:
            self.record(conn)
            expired=self.add(conn,"expired.mp4")
            revoked=self.add(conn,"revoked.mp4")
            self.add(conn,"unknown.mp4")
            record_local_permission(conn,self.cid,expired,"legacy",now=1,expires_at=20)
            record_local_permission(conn,self.cid,revoked,"legacy",now=1)
            revoke_local_permission(conn,self.cid,revoked)
            conn.commit()
            counts=permission_warnings(conn,self.cid,days=2,clock=lambda:20)["counts"]
            self.assertEqual(counts,{"revoked":1,"unverified":1,"expired":1,"expiring":1,"recorded":0})
            self.assertEqual(permission_warnings(conn,self.other,clock=lambda:20)["total"],0)
            with self.assertRaises(ValueError):
                permission_warnings(conn,self.cid,days=True)

    def test_impact_and_manifest_do_not_change_records(self):
        with database(self.data) as conn:
            self.record(conn)
            candidate,clip=self.export(conn)
            enqueue_transcribe(conn,self.cid,self.source,clock=lambda:16)
            enqueue_render(conn,self.cid,candidate,self.root/"next.mp4",clock=lambda:16)
            impact=revocation_impact(conn,self.cid,self.sid)
            self.assertEqual(impact["transcripts"],1)
            self.assertEqual(impact["candidates"],{"approved":1})
            self.assertEqual(impact["exports"],{"exported":1})
            self.assertEqual(impact["media_tasks"],{"queued":2})
            self.assertEqual(impact["changed_records"],0)
            manifest=export_manifest(conn,self.cid,clip)
            self.assertEqual(manifest["current_recorded_attribution"]["credit"],"Credit text")
            self.assertFalse(manifest["historical_attribution_verified"])
            self.assertFalse(manifest["file_integrity_checked"])
            self.assertNotIn("private evidence",json.dumps(manifest))
            self.assertNotIn(str(self.root),json.dumps(manifest))
            revoke_local_permission(conn,self.cid,self.source)
            conn.commit()
            self.assertTrue(export_manifest(conn,self.cid,clip)["current_record_revoked"])
            self.assertTrue(revocation_impact(conn,self.cid,self.sid)["revoked"])
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM rendered_clips").fetchone()[0],1)

    def test_cross_campaign_scope(self):
        with database(self.data) as conn:
            self.record(conn)
            _,clip=self.export(conn)
            with self.assertRaises(ValueError):
                revocation_impact(conn,self.other,self.sid)
            with self.assertRaises(ValueError):
                export_manifest(conn,self.other,clip)

    def test_cli_warning_roundtrip(self):
        from cliplard.__main__ import main
        from contextlib import redirect_stdout,redirect_stderr
        from io import StringIO
        with database(self.data) as conn:
            self.record(conn)
        out=StringIO()
        with redirect_stdout(out),redirect_stderr(StringIO()):
            code=main(["--data-dir",str(self.data),"permission-warnings",self.cid,"--days","7"])
        self.assertEqual(code,0)
        self.assertEqual(json.loads(out.getvalue())["total"],1)

    def test_desktop_review_summary_is_scoped_and_read_only(self):
        with database(self.data) as conn:
            self.record(conn)
            candidate,clip=self.export(conn)
            enqueue_transcribe(conn,self.cid,self.source,clock=lambda:16)
            enqueue_render(conn,self.cid,candidate,self.root/"next.mp4",clock=lambda:16)
            # Register same source in another campaign without granting rights there.
            conn.execute("INSERT INTO campaign_candidates VALUES (?,?)",(self.other,str(self.source)))
            conn.commit()
            from unittest.mock import patch
            changes=conn.total_changes
            with patch("cliplard.eligibility._fingerprint",side_effect=AssertionError("no file reads")):
                detail=source_detail(conn,self.cid,self.sid,clock=lambda:20)
            summary=detail["review_summary"]
            self.assertEqual(summary["campaign_counts"],permission_warnings(conn,self.cid,clock=lambda:20)["counts"])
            self.assertEqual(summary["campaign_total"],1)
            self.assertEqual(summary["transcripts"],1)
            self.assertEqual(summary["candidates"],1)
            self.assertEqual(summary["exports"],1)
            self.assertEqual(summary["queued_tasks"],2)
            self.assertEqual(summary["running_tasks"],0)
            self.assertFalse(summary["file_integrity_checked"])
            self.assertFalse(summary["publishing_enabled"])
            self.assertNotIn("private evidence",json.dumps(summary))
            self.assertNotIn(str(self.root),json.dumps(summary))
            self.assertEqual(conn.total_changes,changes)
            other_id=hashlib.sha256((self.other+"\0"+str(self.source)).encode()).hexdigest()
            other=source_detail(conn,self.other,other_id,clock=lambda:20)["review_summary"]
            self.assertEqual(other["campaign_counts"]["unverified"],1)
            self.assertEqual(other["transcripts"],0)
            self.assertEqual(other["media_tasks"],0)
