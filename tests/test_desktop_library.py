import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from cliplard.storage import database,register_candidate
from cliplard.campaigns import create_campaign,set_paused
from cliplard.eligibility import record_local_permission,revoke_local_permission
from cliplard.clip_candidates import generate_candidates,_row
from cliplard.clip_library import record_prepared,mark_export
from cliplard.media_tools import MediaInfo
from cliplard.transcription import Transcript,Segment
from cliplard.desktop_library import library_page,candidate_preview,desktop_review,desktop_verify


class DesktopLibraryTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name).resolve()
        self.data=self.root/"db"
        self.source=self.root/"source.mp4"
        self.source.write_bytes(b"synthetic")
        with database(self.data) as conn:
            self.campaign=create_campaign(conn,"Alpha").id
            self.other=create_campaign(conn,"Other").id
            set_paused(conn,self.campaign,False)
            register_candidate(conn,self.source)
            conn.execute("INSERT INTO campaign_candidates VALUES (?,?)",(self.campaign,str(self.source)))
            record_local_permission(conn,self.campaign,self.source,"private evidence",now=10,expires_at=100)
            digest=conn.execute("SELECT sha256 FROM local_permissions").fetchone()[0]
            transcript=Transcript("en",30000,(Segment(0,30000,"Synthetic example."),))
            conn.execute("INSERT INTO transcripts VALUES (?,?,?,?,?,?,?,?,?,?)",
                ("fixture-production",self.campaign,str(self.source),digest,"test-provider","test",0,30000,11,
                 json.dumps(transcript.to_dict())))
        with database(self.data) as conn:
            self.candidate=generate_candidates(conn,self.campaign,"fixture-production",clock=lambda:12)[0]["id"]

    def candidate_item(self,conn):
        return library_page(conn,view="candidates")["items"][0]

    def approve(self,conn):
        item=self.candidate_item(conn)
        return desktop_review(conn,self.campaign,self.candidate,"approved",item["revision"],
                              confirmed=True,clock=lambda:14)

    def test_sources_permission_records_are_historical_and_private(self):
        with database(self.data) as conn:
            page=library_page(conn,view="sources",clock=lambda:20)
            self.assertEqual(page["items"][0]["state"],"recorded")
            self.assertEqual(page["items"][0]["filename"],"source.mp4")
            self.assertNotIn(str(self.source),json.dumps(page))
            self.assertNotIn("private evidence",json.dumps(page))
            self.assertEqual(library_page(conn,view="sources",clock=lambda:100)["items"][0]["state"],"expired")
            self.source.unlink()
            self.assertEqual(library_page(conn,view="sources",clock=lambda:20)["items"][0]["state"],"recorded")

    def test_preview_and_explicit_review(self):
        with database(self.data) as conn:
            item=self.candidate_item(conn)
            preview=candidate_preview(conn,self.campaign,self.candidate,clock=lambda:13)
            self.assertEqual(preview["excerpt"],"Synthetic example.")
            self.assertEqual(preview["revision"],item["revision"])
            with self.assertRaises(ValueError):
                desktop_review(conn,self.campaign,self.candidate,"approved",item["revision"],
                               confirmed=False,clock=lambda:14)
            self.assertEqual(self.approve(conn)["state"],"approved")
            with self.assertRaises(ValueError):
                desktop_review(conn,self.campaign,self.candidate,"rejected",item["revision"],
                               confirmed=True,clock=lambda:15)

    def test_revocation_blocks_preview_and_approval_not_rejection(self):
        with database(self.data) as conn:
            item=self.candidate_item(conn)
            revoke_local_permission(conn,self.campaign,self.source)
            conn.commit()
            with self.assertRaises(ValueError):
                candidate_preview(conn,self.campaign,self.candidate,clock=lambda:13)
            with self.assertRaises(ValueError):
                self.approve(conn)
            self.assertEqual(desktop_review(conn,self.campaign,self.candidate,"rejected",item["revision"],
                                          confirmed=True,clock=lambda:14)["state"],"rejected")

    def test_cross_campaign_and_invalid_filters(self):
        with database(self.data) as conn:
            self.assertEqual(library_page(conn,view="candidates",search="Other")["total"],0)
            with self.assertRaises(ValueError):
                candidate_preview(conn,self.other,self.candidate,clock=lambda:13)
            for kwargs in ({"view":"exports","state":"approved"},{"view":"sources","page":True},
                           {"view":"sources","search":"x"*101}):
                with self.assertRaises(ValueError):
                    library_page(conn,**kwargs)

    def test_export_list_and_integrity(self):
        output=self.root/"export.mp4"
        output.write_bytes(b"export fixture")
        with database(self.data) as conn:
            self.approve(conn)
            identifier=record_prepared(conn,_row(conn,self.campaign,self.candidate),output,
                hashlib.sha256(output.read_bytes()).hexdigest(),output.stat().st_size,
                MediaInfo(30,320,180,25,True),now=15)
            mark_export(conn,identifier,"exported")
            conn.commit()
            page=library_page(conn,view="exports")
            self.assertEqual(page["items"][0]["id"],identifier)
            self.assertNotIn(str(output),json.dumps(page))
            self.assertTrue(desktop_verify(conn,self.campaign,identifier,clock=lambda:16)["local_processing_eligible"])
            output.write_bytes(b"changed")
            self.assertEqual(desktop_verify(conn,self.campaign,identifier,clock=lambda:16)["integrity"],"changed")

    def test_cli_library_list(self):
        from cliplard.__main__ import main
        from contextlib import redirect_stdout,redirect_stderr
        from io import StringIO
        out=StringIO()
        with redirect_stdout(out),redirect_stderr(StringIO()):
            code=main(["--data-dir",str(self.data),"desktop-library","candidates","--search=Alpha"])
        self.assertEqual(code,0)
        self.assertEqual(json.loads(out.getvalue())["total"],1)
