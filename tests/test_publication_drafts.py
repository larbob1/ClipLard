import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from cliplard.migrations import SCHEMA_VERSION
from cliplard.campaigns import create_campaign,set_paused
from cliplard.clip_candidates import generate_candidates,review_candidate,_row
from cliplard.clip_library import record_prepared,mark_export
from cliplard.eligibility import record_local_permission,revoke_local_permission
from cliplard.media_tools import MediaInfo
from cliplard.storage import database,register_candidate
from cliplard.transcription import Transcript,Segment
from cliplard.mock_accounts import change
from cliplard.publication_drafts import create,preview,list_drafts


class DraftTests(unittest.TestCase):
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


    def account(self,conn,platform="youtube"):
        a=change(conn,json.dumps({"action":"create","platform":platform,"confirmed":True}),clock=lambda:16)
        return change(conn,json.dumps({"action":"authorize","id":a["id"],"revision":a["revision"],"confirmed":True}),clock=lambda:17)

    def request(self,account,**overrides):
        return json.dumps({"campaign_id":self.cid,"clip_id":self.clip,"account_id":account["id"],
                           "metadata":{"title":"Example clip","description":"Offline fixture"},
                           "confirmed":True,**overrides})

    def draft(self,conn):
        return create(conn,self.request(self.account(conn)),clock=self.clock)

    def test_desktop_inventory_identity_only_and_scope(self):
        from cliplard.desktop_draft_inventory import preview as inventory,report
        from unittest.mock import patch
        with database(self.data) as conn:
            draft=self.draft(conn)
            other=create_campaign(conn,"Other").id
            conn.commit()
            conn.execute("UPDATE publication_drafts SET payload_json='{}' WHERE id=?",(draft["id"],))
            conn.commit()
            self.source.unlink()
            self.output.unlink()
            before=conn.total_changes
            with (patch("cliplard.publication_drafts._decode",side_effect=AssertionError("no payload decode")),
                  patch("cliplard.publication_drafts._provenance",side_effect=AssertionError("no media check")),
                  patch("cliplard.mock_accounts.detail",side_effect=AssertionError("no account readiness check"))):
                found=inventory(conn,self.cid,0)
                self.assertEqual(found,report(self.data,json.dumps({"campaign_id":self.cid,"page":0})))
            self.assertEqual(found["items"],[{key:draft[key] for key in ("id","clip_id","account_id","platform","created_at")}])
            self.assertEqual(found["total"],1)
            self.assertEqual(inventory(conn,other,0)["items"],[])
            self.assertEqual(inventory(conn,self.cid,39)["page"],0)
            self.assertEqual(conn.total_changes,before)
            for key in ("payload_integrity_checked","local_eligibility_checked","account_readiness_checked",
                        "publication_permission_verified","publishing_enabled"):
                self.assertIs(found[key],False)
            self.assertNotIn("metadata",str(found))

    def test_desktop_inventory_pagination_and_strict_request(self):
        from cliplard.desktop_draft_inventory import preview as inventory,report
        with database(self.data) as conn:
            # Real fixture accounts and one exported clip; each draft is unique per account.
            for i in range(26):
                create(conn,self.request(self.account(conn)),clock=self.clock)
            first=inventory(conn,self.cid,0)
            second=inventory(conn,self.cid,1)
            self.assertEqual(first["total"],26)
            self.assertEqual(len(first["items"]),25)
            self.assertEqual(len(second["items"]),1)
            ids=[row["id"] for row in first["items"]+second["items"]]
            self.assertEqual(ids,sorted(set(ids)))
            for invalid in (True,-1,40,0.0):
                with self.assertRaises(ValueError):
                    inventory(conn,self.cid,invalid)
        for request in ({"campaign_id":self.cid,"page":True},{"campaign_id":self.cid,"page":0,"extra":1},
                        {"campaign_id":"bad","page":0}):
            with self.assertRaises(ValueError):
                report(self.data,json.dumps(request))
        missing=self.root/"missing"
        with self.assertRaises(OSError):
            report(missing,json.dumps({"campaign_id":self.cid,"page":0}))
        self.assertFalse(missing.exists())

    def test_legacy_draft_cli_inspections_are_read_only(self):
        from contextlib import redirect_stdout,redirect_stderr
        from io import StringIO
        from unittest.mock import patch
        from cliplard.__main__ import main
        from cliplard.activity import record
        from cliplard.publication_inspection import database as inspection_database
        import sqlite3
        with database(self.data) as conn:
            draft=self.draft(conn)
            record(conn,"settings.completed",clock=self.clock)
        db=self.data/"cliplard.sqlite3"
        before=db.read_bytes()
        commands=[["mock-drafts",self.cid],["mock-draft-preview",self.cid,draft["id"]]]
        def call(data,args):
            out,err=StringIO(),StringIO()
            with redirect_stdout(out),redirect_stderr(err):
                code=main(["--data-dir",str(data),*args])
            self.assertNotIn(str(self.root),err.getvalue())
            return code,out.getvalue()
        with (patch("cliplard.__main__.database",side_effect=AssertionError("no writable database opener")),
              patch("cliplard.activity.record",side_effect=AssertionError("no persistent diagnostics"))):
            for args in commands:
                code,out=call(self.data,args)
                self.assertEqual(code,0)
                self.assertFalse(json.loads(out)["publishing_enabled"])
                missing=self.root/"missing"
                self.assertEqual(call(missing,args)[0],1)
                self.assertFalse(missing.exists())
            self.assertEqual(call(self.data,["mock-draft-preview",self.cid,"0"*32])[0],1)
        self.assertEqual(db.read_bytes(),before)
        with inspection_database(self.data) as conn:
            self.assertEqual(conn.execute("PRAGMA query_only").fetchone()[0],1)
            self.assertEqual(conn.execute("PRAGMA trusted_schema").fetchone()[0],0)
            with self.assertRaises(sqlite3.OperationalError):
                conn.execute("DELETE FROM publication_drafts")
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM publication_drafts").fetchone()[0],1)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM activity_events").fetchone()[0],1)

    def test_legacy_inspection_rejects_incompatible_schema_without_migration(self):
        from contextlib import redirect_stdout,redirect_stderr,closing
        from io import StringIO
        from cliplard.__main__ import main
        import sqlite3
        with database(self.data) as conn:
            draft=self.draft(conn)
        db=self.data/"cliplard.sqlite3"
        with database(self.data) as conn:
            conn.execute("PRAGMA user_version=1")
        before=db.read_bytes()
        with redirect_stdout(StringIO()),redirect_stderr(StringIO()):
            self.assertEqual(main(["--data-dir",str(self.data),"mock-drafts",self.cid]),1)
            self.assertEqual(main(["--data-dir",str(self.data),"mock-draft-preview",self.cid,draft["id"]]),1)
        self.assertEqual(db.read_bytes(),before)
        with closing(sqlite3.connect(db.as_uri()+"?mode=ro",uri=True)) as conn:
            self.assertEqual(conn.execute("PRAGMA user_version").fetchone()[0],1)

    def test_desktop_draft_prepare_and_explicit_creation(self):
        from cliplard.desktop_draft_create import report
        from unittest.mock import patch
        with database(self.data) as conn:
            account=self.account(conn)
        request={"mode":"prepare","campaign_id":self.cid,"clip_id":self.clip,
                 "account_id":account["id"],"metadata":{"title":"Reviewed title","description":"Local fixture"}}
        path=self.data/"cliplard.sqlite3"
        before=path.read_bytes()
        with (patch("cliplard.publication_inspection.confirmed_write_database",side_effect=AssertionError("no writable connection")),
              patch("socket.create_connection",side_effect=AssertionError("no platform contact"))):
            prepared=report(self.data,json.dumps(request),clock=self.clock)
            self.assertEqual(prepared,report(self.data,json.dumps(request),clock=self.clock))
        self.assertTrue(prepared["read_only"])
        self.assertFalse(prepared["draft_written"])
        self.assertEqual(prepared["account_revision"],account["revision"])
        self.assertEqual(path.read_bytes(),before)
        confirmed={**request,"mode":"create","confirmed":True,"plan_sha256":prepared["plan_sha256"]}
        for invalid in ({**confirmed,"confirmed":False},{**confirmed,"plan_sha256":"0"*64},
                        {**confirmed,"metadata":{"title":"Changed","description":"Local fixture"}},
                        {**confirmed,"extra":True},{**request,"confirmed":True}):
            with self.assertRaises(ValueError):
                report(self.data,json.dumps(invalid),clock=self.clock)
        self.assertEqual(path.read_bytes(),before)
        result=report(self.data,json.dumps(confirmed),clock=self.clock)
        self.assertTrue(result["draft_written"])
        self.assertFalse(result["published"])
        self.assertFalse(result["publication_permission_verified"])
        self.assertFalse(result["publishing_enabled"])
        self.assertEqual(result["draft"]["metadata"],request["metadata"])
        self.assertEqual(result["draft"]["payload_sha256"],prepared["metadata_sha256"])
        self.assertEqual(result["plan_sha256"],prepared["plan_sha256"])
        with self.assertRaises(ValueError):
            report(self.data,json.dumps(confirmed),clock=self.clock)
        with database(self.data) as conn:
            self.assertEqual(len(list_drafts(conn,self.cid)["items"]),1)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM mock_publication_slots").fetchone()[0],0)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM mock_publication_attempts").fetchone()[0],0)

    def test_desktop_draft_plan_rejects_stale_account_and_provenance(self):
        from cliplard.desktop_draft_create import report
        with database(self.data) as conn:
            account=self.account(conn)
        request={"mode":"prepare","campaign_id":self.cid,"clip_id":self.clip,
                 "account_id":account["id"],"metadata":{"title":"Reviewed","description":""}}
        prepared=report(self.data,json.dumps(request),clock=self.clock)
        confirmed={**request,"mode":"create","confirmed":True,"plan_sha256":prepared["plan_sha256"]}
        with database(self.data) as conn:
            change(conn,json.dumps({"action":"refresh","id":account["id"],"revision":account["revision"],
                        "confirmed":True}),clock=self.clock)
        with self.assertRaises(ValueError):
            report(self.data,json.dumps(confirmed),clock=self.clock)
        newer=report(self.data,json.dumps(request),clock=self.clock)
        self.assertNotEqual(newer["plan_sha256"],prepared["plan_sha256"])
        confirmed["plan_sha256"]=newer["plan_sha256"]
        self.output.write_bytes(b"changed")
        with self.assertRaises(ValueError):
            report(self.data,json.dumps(confirmed),clock=self.clock)
        self.output.write_bytes(b"export bytes")
        with database(self.data) as conn:
            revoke_local_permission(conn,self.cid,self.source)
        with self.assertRaises(ValueError):
            report(self.data,json.dumps(confirmed),clock=self.clock)
        with database(self.data) as conn:
            self.assertEqual(list_drafts(conn,self.cid)["items"],[])

    def test_desktop_draft_cli_noncreating_and_strict(self):
        from cliplard.desktop_draft_create import report
        from cliplard.__main__ import main
        from contextlib import redirect_stdout,redirect_stderr
        from io import StringIO
        from unittest.mock import patch
        with database(self.data) as conn:
            account=self.account(conn)
        request={"mode":"prepare","campaign_id":self.cid,"clip_id":self.clip,
                 "account_id":account["id"],"metadata":{"title":"Fixture","description":""}}
        prepared=report(self.data,json.dumps(request),clock=self.clock)
        confirmed={**request,"mode":"create","confirmed":True,"plan_sha256":prepared["plan_sha256"]}
        missing=self.root/"missing"
        for raw in (json.dumps(request),json.dumps(confirmed)):
            with self.assertRaises(OSError):
                report(missing,raw,clock=self.clock)
        self.assertFalse(missing.exists())
        for raw in ('{"mode":"prepare","mode":"create"}',"x"*16385):
            with self.assertRaises(ValueError):
                report(self.data,raw,clock=self.clock)
        with (patch("cliplard.__main__.database",side_effect=AssertionError("no initializing opener")),
              patch("cliplard.activity.record",side_effect=AssertionError("no persistent diagnostics")),
              patch("cliplard.desktop_draft_create.report",wraps=lambda data,raw:report(data,raw,clock=self.clock)),
              patch("cliplard.__main__.sys.stdin") as stdin,
              redirect_stdout(StringIO()) as out,redirect_stderr(StringIO())):
            stdin.buffer.read.return_value=json.dumps(request).encode()
            self.assertEqual(main(["--data-dir",str(self.data),"desktop-draft-create"]),0)
            self.assertEqual(json.loads(out.getvalue()),prepared)

    def test_persistence_and_preview(self):
        with database(self.data) as conn:
            draft=self.draft(conn)
        with database(self.data) as conn:
            self.assertEqual(list_drafts(conn,self.cid)["items"],[draft])
            result=preview(conn,self.cid,draft["id"],clock=self.clock)
            self.assertTrue(result["mock_ready"])
            self.assertFalse(result["publication_permission_verified"])
            self.assertFalse(result["published"])
            self.assertFalse(result["publishing_enabled"])
            self.assertNotIn(str(self.root),json.dumps(result))

    def test_duplicate_and_invalid_metadata(self):
        with database(self.data) as conn:
            account=self.account(conn,"snapchat")
            for metadata in ({"title":"x"*81,"description":""},{"title":"","description":"x"},
                             {"title":"x\u0000","description":""},{"title":"x","description":"x"*251},
                             {"title":"x","description":"","token":"bad"}):
                with self.assertRaises(ValueError):
                    create(conn,self.request(account,metadata=metadata),clock=self.clock)
            create(conn,self.request(account),clock=self.clock)
            with self.assertRaises(ValueError):
                create(conn,self.request(account),clock=self.clock)
            self.assertEqual(len(list_drafts(conn,self.cid)["items"]),1)

    def test_changed_export_blocks_preview(self):
        with database(self.data) as conn:
            draft=self.draft(conn)
            self.output.write_bytes(b"changed")
            result=preview(conn,self.cid,draft["id"],clock=self.clock)
            self.assertFalse(result["mock_ready"])
            self.assertIn("local_eligibility_or_integrity_failed",result["reasons"])

    def test_revoked_permission_blocks_preview(self):
        with database(self.data) as conn:
            draft=self.draft(conn)
            revoke_local_permission(conn,self.cid,self.source)
            conn.commit()
            result=preview(conn,self.cid,draft["id"],clock=self.clock)
            self.assertFalse(result["mock_ready"])

    def test_expired_mock_account_and_pause(self):
        with database(self.data) as conn:
            draft=self.draft(conn)
            self.assertIn("mock_account_not_ready",preview(conn,self.cid,draft["id"],clock=lambda:3617)["reasons"])
            set_paused(conn,self.cid,True)
            conn.commit()
            self.assertFalse(preview(conn,self.cid,draft["id"],clock=self.clock)["mock_ready"])

    def test_campaign_scope_and_confirmation(self):
        with database(self.data) as conn:
            account=self.account(conn)
            with self.assertRaises(ValueError):
                create(conn,self.request(account,confirmed=False),clock=self.clock)
            draft=create(conn,self.request(account),clock=self.clock)
            other=create_campaign(conn,"Other").id
            conn.commit()
            self.assertEqual(list_drafts(conn,other)["items"],[])
            with self.assertRaises(ValueError):
                preview(conn,other,draft["id"],clock=self.clock)

    def test_tampered_metadata_rejected(self):
        with database(self.data) as conn:
            draft=self.draft(conn)
            conn.execute("UPDATE publication_drafts SET payload_json='{}' WHERE id=?",(draft["id"],))
            conn.commit()
            with self.assertRaises(ValueError):
                preview(conn,self.cid,draft["id"],clock=self.clock)

    def test_schema31_upgrade(self):
        with database(self.data) as conn:
            conn.execute("DROP TABLE long_window_execution_observations")
            conn.execute("DROP TABLE advisory_caption_generation")
            conn.execute("DROP TABLE advisory_caption_revisions")
            conn.execute("DROP INDEX advisory_draft_campaign_identity")
            conn.execute("DROP TABLE advisory_edit_drafts")
            conn.execute("DROP TABLE advisory_clip_lineage")
            conn.execute("DROP INDEX long_run_campaign_identity")
            conn.execute("DROP TABLE long_window_attempt_evidence")
            conn.execute("DROP TABLE IF EXISTS media_runtime_attempts")
            conn.execute("DROP TABLE synthetic_daily_metrics")
            conn.execute("DROP TABLE translation_revisions")
            conn.execute("DROP TABLE metadata_revisions")
            conn.execute("DROP TABLE mock_publication_attempts")
            conn.execute("DROP TABLE mock_publication_slots")
            conn.execute("DROP TABLE publication_drafts")
            conn.execute("DROP TABLE IF EXISTS synthetic_learning_revisions")
            conn.execute("PRAGMA user_version=31")
        with database(self.data) as conn:
            self.assertEqual(conn.execute("PRAGMA user_version").fetchone()[0],SCHEMA_VERSION)
            self.assertEqual(list_drafts(conn,self.cid)["items"],[])
