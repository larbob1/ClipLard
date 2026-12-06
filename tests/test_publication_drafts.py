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

    def test_desktop_export_inventory_recorded_only_and_scope(self):
        from cliplard.desktop_export_inventory import preview as inventory,report
        from unittest.mock import patch
        with database(self.data) as conn:
            self.export(conn,self.root/"prepared.mp4","prepared")
            self.export(conn,self.root/"failed.mp4","failed")
            other=create_campaign(conn,"Other").id
            conn.commit()
            self.source.unlink()
            self.output.unlink()
            before=conn.total_changes
            with (patch("cliplard.clip_library._integrity",side_effect=AssertionError("no media reads")),
                  patch("cliplard.publication_drafts._provenance",side_effect=AssertionError("no provenance check")),
                  patch("cliplard.mock_accounts.detail",side_effect=AssertionError("no account check"))):
                result=inventory(conn,self.cid,0)
                self.assertEqual(result,report(self.data,json.dumps({"campaign_id":self.cid,"page":0})))
            self.assertEqual(result["items"],[{"id":self.clip,"candidate_id":self.candidate,
                "output_sha256":hashlib.sha256(b"export bytes").hexdigest(),"size_bytes":12,
                "duration_ms":4000,"width":320,"height":180,"profile":"source-h264-aac-v1","created_at":15}])
            self.assertEqual(result["total"],1)
            self.assertEqual(inventory(conn,other,0)["items"],[])
            self.assertEqual(inventory(conn,self.cid,399)["page"],0)
            self.assertEqual(conn.total_changes,before)
            self.assertTrue(result["read_only"])
            self.assertTrue(result["recorded_only"])
            for key in ("truncated","media_integrity_checked","local_eligibility_checked",
                        "publication_permission_verified","publishing_enabled"):
                self.assertIs(result[key],False)
            self.assertNotIn(str(self.root),json.dumps(result))
            self.assertNotIn("filename",json.dumps(result))

    def test_desktop_export_inventory_order_pages_and_truncation(self):
        from cliplard.desktop_export_inventory import preview as inventory
        from unittest.mock import patch
        with database(self.data) as conn:
            ids=[self.clip]+[self.export(conn,self.root/f"export-{i}.mp4","exported") for i in range(25)]
            conn.execute("UPDATE rendered_clips SET created_at=16 WHERE id=?",(self.clip,))
            conn.commit()
            expected=[self.clip]+sorted(ids[1:])
            first,second=inventory(conn,self.cid,0),inventory(conn,self.cid,1)
            self.assertEqual(first["total"],26)
            self.assertEqual(len(first["items"]),25)
            self.assertEqual(len(second["items"]),1)
            self.assertEqual([row["id"] for row in first["items"]+second["items"]],expected)
            with patch("cliplard.desktop_export_inventory.MAX_EXPORTS",25):
                bounded=inventory(conn,self.cid,0)
                self.assertTrue(bounded["truncated"])
                self.assertEqual(bounded["capacity"],25)
                self.assertEqual(bounded["total"],25)
                self.assertEqual([row["id"] for row in bounded["items"]],expected[:25])
                with self.assertRaises(ValueError):
                    inventory(conn,self.cid,1)
            for invalid in (True,-1,400,0.0):
                with self.assertRaises(ValueError):
                    inventory(conn,self.cid,invalid)
            conn.execute("UPDATE rendered_clips SET output_sha256=? WHERE id=?",("!"*64,self.clip))
            conn.commit()
            with self.assertRaises(ValueError):
                inventory(conn,self.cid,0)

    def test_desktop_export_inventory_cli_strict_and_noncreating(self):
        from cliplard.desktop_export_inventory import report
        from cliplard.__main__ import main
        from contextlib import redirect_stdout,redirect_stderr
        from io import StringIO
        from unittest.mock import patch
        request={"campaign_id":self.cid,"page":0}
        expected=report(self.data,json.dumps(request))
        path=self.data/"cliplard.sqlite3"
        before=path.read_bytes()
        missing=self.root/"missing"
        with self.assertRaises(OSError):
            report(missing,json.dumps(request))
        self.assertFalse(missing.exists())
        for invalid in ({**request,"extra":"path"},{**request,"campaign_id":"bad"},
                        {**request,"page":True},{**request,"page":400}):
            with self.assertRaises(ValueError):
                report(self.data,json.dumps(invalid))
        for raw in ('{"campaign_id":"bad","page":0,"page":1}',"x"*513):
            with self.assertRaises(ValueError):
                report(self.data,raw)
        with (patch("cliplard.__main__.database",side_effect=AssertionError("no initializing opener")),
              patch("cliplard.activity.record",side_effect=AssertionError("no persistent diagnostics")),
              patch("cliplard.__main__.sys.stdin") as stdin,
              redirect_stdout(StringIO()) as out,redirect_stderr(StringIO())):
            stdin.buffer.read.return_value=json.dumps(request).encode()
            self.assertEqual(main(["--data-dir",str(self.data),"desktop-export-inventory"]),0)
            self.assertEqual(json.loads(out.getvalue()),expected)
        self.assertEqual(path.read_bytes(),before)

    def test_desktop_recovery_matches_record_not_creation_attempt(self):
        from cliplard.desktop_draft_create import report as creation
        from cliplard.desktop_draft_recovery import report as recovery
        from unittest.mock import patch
        with database(self.data) as conn:
            account=self.account(conn)
        request={"mode":"prepare","campaign_id":self.cid,"clip_id":self.clip,
                 "account_id":account["id"],"output_sha256":hashlib.sha256(b"export bytes").hexdigest(),
                 "account_revision":account["revision"],"platform":account["platform"],
                 "metadata":{"title":"Reviewed title","description":"Private fixture text"}}
        plan=creation(self.data,json.dumps(request),clock=self.clock)
        reference={key:plan[key] for key in ("campaign_id","clip_id","account_id","platform",
                                             "metadata_sha256","export_provenance_sha256")}
        path=self.data/"cliplard.sqlite3"
        before=path.read_bytes()
        absent=recovery(self.data,json.dumps(reference))
        self.assertEqual(absent["state"],"absent")
        self.assertIsNone(absent["record"])
        self.assertFalse(absent["payload_integrity_checked"])
        self.assertFalse(absent["absence_proves_failure"])
        self.assertEqual(path.read_bytes(),before)
        receipt=creation(self.data,json.dumps({**request,"mode":"create","confirmed":True,
                                                "plan_sha256":plan["plan_sha256"]}),clock=self.clock)
        # The historical row remains discoverable even after local media disappears
        # and the fixture is revoked. Recovery never requalifies the draft.
        self.source.unlink()
        self.output.unlink()
        with database(self.data) as conn:
            change(conn,json.dumps({"action":"revoke","id":account["id"],"revision":account["revision"],
                                    "confirmed":True}),clock=self.clock)
        before=path.read_bytes()
        with (patch("cliplard.publication_inspection.confirmed_write_database",side_effect=AssertionError("no writes")),
              patch("cliplard.publication_drafts._provenance",side_effect=AssertionError("no media check")),
              patch("cliplard.mock_accounts.detail",side_effect=AssertionError("no readiness check"))):
            result=recovery(self.data,json.dumps(reference))
            self.assertEqual(result["state"],"matching")
            self.assertEqual(result["reference"],reference)
            self.assertEqual(result["record"]["id"],receipt["draft"]["id"])
            self.assertTrue(result["payload_integrity_checked"])
            self.assertTrue(result["read_only"])
            for key in ("creation_attempt_verified","absence_proves_failure","media_integrity_checked",
                        "local_eligibility_checked","account_readiness_checked","publication_permission_verified",
                        "draft_written","publishing_enabled"):
                self.assertIs(result[key],False)
            for other in ({**reference,"metadata_sha256":"0"*64},
                          {**reference,"export_provenance_sha256":"0"*64},
                          {**reference,"platform":"tiktok"}):
                conflict=recovery(self.data,json.dumps(other))
                self.assertEqual(conflict["state"],"conflicting")
                self.assertEqual(conflict["record"],result["record"])
            self.assertNotIn("Private fixture text",json.dumps(result))
            self.assertNotIn(str(self.root),json.dumps(result))
        self.assertEqual(path.read_bytes(),before)

    def test_desktop_recovery_unavailable_scope_and_corrupt_record(self):
        from cliplard.desktop_draft_recovery import report as recovery
        with database(self.data) as conn:
            account=self.account(conn)
            draft=create(conn,self.request(account),clock=self.clock)
            provenance=conn.execute("SELECT provenance_sha256 FROM publication_drafts WHERE id=?",
                                    (draft["id"],)).fetchone()[0]
            other=create_campaign(conn,"Other").id
            conn.commit()
        reference={"campaign_id":self.cid,"clip_id":self.clip,"account_id":account["id"],
                   "platform":account["platform"],"metadata_sha256":draft["payload_sha256"],
                   "export_provenance_sha256":provenance}
        for invalid in ({**reference,"campaign_id":other},{**reference,"clip_id":"0"*32},
                        {**reference,"account_id":"0"*32},{**reference,"metadata_sha256":"bad"},
                        {**reference,"extra":"private"},{**reference,"platform":True}):
            with self.assertRaises(ValueError):
                recovery(self.data,json.dumps(invalid))
        # A malformed record must not be reported as absent or matching.
        for raw in ('{}','x'*16385,'{"description":"Offline fixture","title":"Example clip","title":"Example clip"}'):
            with database(self.data) as conn:
                conn.execute("UPDATE publication_drafts SET payload_json=?,payload_sha256=? WHERE id=?",
                             (raw,hashlib.sha256(raw.encode()).hexdigest(),draft["id"]))
            with self.assertRaises(ValueError):
                recovery(self.data,json.dumps(reference))

    def test_desktop_recovery_cli_strict_and_noncreating(self):
        from cliplard.desktop_draft_recovery import report as recovery
        from cliplard.__main__ import main
        from contextlib import redirect_stdout,redirect_stderr
        from io import StringIO
        from unittest.mock import patch
        with database(self.data) as conn:
            account=self.account(conn)
        reference={"campaign_id":self.cid,"clip_id":self.clip,"account_id":account["id"],
                   "platform":account["platform"],"metadata_sha256":"a"*64,"export_provenance_sha256":"b"*64}
        expected=recovery(self.data,json.dumps(reference))
        missing=self.root/"missing"
        with self.assertRaises(OSError):
            recovery(missing,json.dumps(reference))
        self.assertFalse(missing.exists())
        for raw in ('{"campaign_id":"a","campaign_id":"b"}',"x"*1025):
            with self.assertRaises(ValueError):
                recovery(self.data,raw)
        path=self.data/"cliplard.sqlite3"
        before=path.read_bytes()
        with (patch("cliplard.__main__.database",side_effect=AssertionError("no initializing opener")),
              patch("cliplard.activity.record",side_effect=AssertionError("no persistent diagnostics")),
              patch("cliplard.__main__.sys.stdin") as stdin,
              redirect_stdout(StringIO()) as out,redirect_stderr(StringIO())):
            stdin.buffer.read.return_value=json.dumps(reference).encode()
            self.assertEqual(main(["--data-dir",str(self.data),"desktop-draft-recovery"]),0)
            self.assertEqual(json.loads(out.getvalue()),expected)
        self.assertEqual(path.read_bytes(),before)

    def test_desktop_draft_prepare_and_explicit_creation(self):
        from cliplard.desktop_draft_create import report
        from unittest.mock import patch
        with database(self.data) as conn:
            account=self.account(conn)
        request={"mode":"prepare","campaign_id":self.cid,"clip_id":self.clip,
                 "account_id":account["id"],"output_sha256":hashlib.sha256(b"export bytes").hexdigest(),
                 "account_revision":account["revision"],"platform":account["platform"],"metadata":{"title":"Reviewed title","description":"Local fixture"}}
        path=self.data/"cliplard.sqlite3"
        before=path.read_bytes()
        with (patch("cliplard.publication_inspection.confirmed_write_database",side_effect=AssertionError("no writable connection")),
              patch("socket.create_connection",side_effect=AssertionError("no platform contact"))):
            prepared=report(self.data,json.dumps(request),clock=self.clock)
            self.assertEqual(prepared,report(self.data,json.dumps(request),clock=self.clock))
        self.assertTrue(prepared["read_only"])
        self.assertFalse(prepared["draft_written"])
        self.assertEqual(prepared["account_revision"],account["revision"])
        self.assertEqual(prepared["output_sha256"],request["output_sha256"])
        for invalid in ({**request,"output_sha256":"0"*64},{**request,"account_revision":1},
                        {**request,"platform":"tiktok"},{**request,"account_revision":True}):
            with self.assertRaises(ValueError):
                report(self.data,json.dumps(invalid),clock=self.clock)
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
                 "account_id":account["id"],"output_sha256":hashlib.sha256(b"export bytes").hexdigest(),
                 "account_revision":account["revision"],"platform":account["platform"],"metadata":{"title":"Reviewed","description":""}}
        prepared=report(self.data,json.dumps(request),clock=self.clock)
        confirmed={**request,"mode":"create","confirmed":True,"plan_sha256":prepared["plan_sha256"]}
        with database(self.data) as conn:
            change(conn,json.dumps({"action":"refresh","id":account["id"],"revision":account["revision"],
                        "confirmed":True}),clock=self.clock)
        with self.assertRaises(ValueError):
            report(self.data,json.dumps(confirmed),clock=self.clock)
        with self.assertRaises(ValueError):
            report(self.data,json.dumps(request),clock=self.clock)
        request["account_revision"]+=1
        confirmed["account_revision"]=request["account_revision"]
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
                 "account_id":account["id"],"output_sha256":hashlib.sha256(b"export bytes").hexdigest(),
                 "account_revision":account["revision"],"platform":account["platform"],"metadata":{"title":"Fixture","description":""}}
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
            conn.execute("DROP TABLE local_write_recovery")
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

    def test_draft_journal_observation_is_transaction_owned_and_clock_bounded(self):
        from cliplard.desktop_draft_recovery import observe_locked,report
        from unittest.mock import patch
        with database(self.data) as conn:
            account=self.account(conn)
            draft=create(conn,self.request(account),clock=self.clock)
            provenance=conn.execute("SELECT provenance_sha256 FROM publication_drafts WHERE id=?",
                                    (draft["id"],)).fetchone()[0]
            reference={"campaign_id":self.cid,"clip_id":self.clip,"account_id":account["id"],
                       "platform":account["platform"],"metadata_sha256":draft["payload_sha256"],
                       "export_provenance_sha256":provenance}
            with self.assertRaisesRegex(ValueError,"active transaction"):
                observe_locked(conn,reference,20)
            expected=report(self.data,json.dumps(reference))
            self.source.unlink()
            self.output.unlink()
            with patch("cliplard.publication_drafts._provenance",side_effect=AssertionError("no media access")):
                conn.execute("BEGIN IMMEDIATE")
                result=observe_locked(conn,reference,20)
                self.assertEqual(result,{**expected,"observed_at":20})
                self.assertFalse(result["creation_attempt_verified"])
                self.assertNotIn("Offline fixture",json.dumps(result))
                for invalid in (19,True,-1):
                    with self.assertRaises(ValueError):
                        observe_locked(conn,reference,invalid)
                    self.assertTrue(conn.in_transaction)
                # Uncommitted fixture drift must be observed, not committed.
                conn.execute("UPDATE publication_drafts SET created_at=21 WHERE id=?",(draft["id"],))
                with self.assertRaises(ValueError):
                    observe_locked(conn,reference,20)
                self.assertEqual(observe_locked(conn,reference,21)["record"]["created_at"],21)
                self.assertTrue(conn.in_transaction)
                conn.rollback()
            self.assertEqual(report(self.data,json.dumps(reference)),expected)

    def test_staged_expanded_draft_review_and_legacy_writer_exclusion(self):
        from cliplard import local_write_recovery as journal
        from cliplard.desktop_draft_create import report
        with database(self.data) as conn:
            account=self.account(conn)
        request={"mode":"prepare","campaign_id":self.cid,"clip_id":self.clip,
                 "account_id":account["id"],"output_sha256":hashlib.sha256(b"export bytes").hexdigest(),
                 "account_revision":account["revision"],"platform":account["platform"],
                 "metadata":{"title":"Example clip","description":"Offline fixture"}}
        plan=report(self.data,json.dumps(request),clock=self.clock)
        reference={k:plan[k] for k in ("campaign_id","clip_id","account_id","platform",
                                       "metadata_sha256","export_provenance_sha256")}
        with database(self.data) as conn:
            def admit():
                with conn:
                    conn.execute("BEGIN IMMEDIATE")
                    slot=journal.read_locked(conn,expanded=True)["draft"]
                    return journal._admit_locked(conn,"draft",reference,
                        expected_generation=slot["generation"],admitted_at=20,expanded=True)
            def ack(review):
                return journal.acknowledge_intent(conn,"draft",generation=review["generation"],
                    reviewed_at=review["observation"]["observed_at"],review_sha256=review["review_sha256"],
                    confirmed=True,now=21,expanded=True)
            admit()
            with self.assertRaisesRegex(ValueError,"Local recovery slot unavailable"):
                create(conn,self.request(account),clock=self.clock)
            self.assertFalse(conn.in_transaction)
            absent=journal.review_intent(conn,"draft",now=20,expanded=True)
            self.assertEqual(absent["observation"]["state"],"absent")
            self.assertFalse(absent["observation"]["creation_attempt_verified"])
            from cliplard.desktop_journal_recovery import report as journal_report
            inventory=journal_report(self.data,'{"mode":"inventory"}',clock=self.clock)["result"]
            self.assertEqual(inventory["inventory"]["draft"],1)
            self.assertEqual(inventory["supported_kinds"],list(journal.KINDS_48))
            self.assertEqual(journal_report(self.data,'{"mode":"review","kind":"draft"}',clock=self.clock)["result"],absent)
            self.assertTrue(ack(absent)["acknowledged"])
            created=create(conn,self.request(account),clock=self.clock)
            admit()
            matching=journal.review_intent(conn,"draft",now=20,expanded=True)
            self.assertEqual(matching["observation"]["record"]["id"],created["id"])
            self.assertEqual(matching["observation"]["state"],"matching")
            with conn:
                conn.execute("UPDATE publication_drafts SET created_at=21 WHERE id=?",(created["id"],))
            with self.assertRaisesRegex(ValueError,"observation changed"):
                ack(matching)
            fresh=journal.review_intent(conn,"draft",now=21,expanded=True)
            self.assertFalse(ack(fresh)["retry_authorized"])
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM publication_drafts").fetchone()[0],1)

    def test_staged_fenced_draft_body_revalidates_reference_and_rolls_back(self):
        from cliplard import publication_drafts as drafts,local_write_recovery as journal
        from cliplard.desktop_draft_create import report
        with database(self.data) as conn:
            account=self.account(conn)
        selection={"output_sha256":hashlib.sha256(b"export bytes").hexdigest(),
                   "account_revision":account["revision"],"platform":account["platform"]}
        metadata={"title":"Example clip","description":"Offline fixture"}
        request={"mode":"prepare","campaign_id":self.cid,"clip_id":self.clip,
                 "account_id":account["id"],"metadata":metadata,**selection}
        plan=report(self.data,json.dumps(request),clock=self.clock)
        reference=drafts._write_reference(plan)
        with database(self.data) as conn:
            def admit(ref):
                return journal.admit(conn,"draft",ref,expected_generation=journal.inspect(conn)["draft"]["generation"],admitted_at=20)
            def fence(record):
                return journal.fenced_database_write(conn,"draft",record["reference"],generation=record["generation"],admitted_at=20)
            def body(ref):
                return drafts._create_locked(conn,self.cid,self.clip,account["id"],metadata,clock=self.clock,
                        expected_plan_sha256=plan["plan_sha256"],expected_selection=selection,expected_reference=ref)
            def clear():
                review=journal.review_intent(conn,"draft",now=20)
                journal.acknowledge_intent(conn,"draft",generation=review["generation"],reviewed_at=20,
                    review_sha256=review["review_sha256"],confirmed=True,now=20)
            with self.assertRaisesRegex(ValueError,"active transaction"):
                body(reference)
            wrong=admit({**reference,"metadata_sha256":"0"*64})
            with self.assertRaisesRegex(ValueError,"admission reference changed"):
                with fence(wrong):
                    body(wrong["reference"])
            self.assertEqual(journal.inspect(conn)["draft"]["phase"],"spent")
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM publication_drafts").fetchone()[0],0)
            clear()
            record=admit(reference)
            with self.assertRaisesRegex(RuntimeError,"synthetic rollback"):
                with fence(record):
                    body(reference)
                    self.assertTrue(conn.in_transaction)
                    raise RuntimeError("synthetic rollback")
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM publication_drafts").fetchone()[0],0)
            with self.assertRaises(ValueError),fence(record):
                self.fail("Spent draft admission replayed")
            clear()
            record=admit(reference)
            with fence(record):
                created=body(reference)
                evidence=journal._review_locked(conn,"draft",20)["observation"]
                self.assertEqual(evidence["state"],"matching")
                self.assertEqual(evidence["record"]["id"],created["id"])
                self.assertFalse(evidence["creation_attempt_verified"])
            self.assertEqual(journal.inspect(conn)["draft"]["phase"],"spent")
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM publication_drafts").fetchone()[0],1)
            clear()

    def test_atomic_draft_admission_and_bounded_receipt(self):
        from cliplard import desktop_pair_admission as admission,local_write_recovery as journal
        from unittest.mock import patch
        from cliplard.desktop_draft_create import report
        with database(self.data) as conn:
            account=self.account(conn)
        request={"mode":"prepare","campaign_id":self.cid,"clip_id":self.clip,
                 "account_id":account["id"],"output_sha256":hashlib.sha256(b"export bytes").hexdigest(),
                 "account_revision":account["revision"],"platform":account["platform"],
                 "metadata":{"title":"Example clip","description":"Offline fixture"}}
        plan=report(self.data,json.dumps(request),clock=self.clock)
        confirmed={**request,"mode":"create","confirmed":True,"plan_sha256":plan["plan_sha256"]}
        raw=json.dumps(confirmed)
        with database(self.data) as conn:
            before=journal.inspect(conn)
            def admit():
                return admission.admit_fresh(conn,"draft",raw,clock=self.clock)
            def execute(record,clock=self.clock):
                return admission.execute_admitted(conn,"draft",raw,reference=record["reference"],
                    generation=record["generation"],admitted_at=record["admitted_at"],clock=clock)
            def clear(expected):
                review=journal.review_intent(conn,"draft",now=20)
                self.assertEqual(review["observation"]["state"],expected)
                receipt=journal.acknowledge_intent(conn,"draft",generation=review["generation"],reviewed_at=20,
                    review_sha256=review["review_sha256"],confirmed=True,now=20)
                self.assertFalse(receipt["retry_authorized"])
            with self.assertRaises(ValueError):
                admission.admit_fresh(conn,"draft",json.dumps({**confirmed,"plan_sha256":"0"*64}),clock=self.clock)
            times=iter((20,19))
            with self.assertRaisesRegex(ValueError,"clock regressed"):
                admission.admit_fresh(conn,"draft",raw,clock=lambda:next(times))
            self.assertEqual(journal.inspect(conn),before)
            record=admit()
            with self.assertRaisesRegex(ValueError,"slot unavailable"):
                admit()
            with self.assertRaisesRegex(ValueError,"clock regressed"):
                execute(record,clock=lambda:19)
            self.assertEqual(journal.inspect(conn)["draft"]["phase"],"spent")
            clear("absent")
            record=admit()
            with patch.object(admission,"MAX_RECEIPT",1):
                with self.assertRaisesRegex(ValueError,"receipt too large"):
                    execute(record)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM publication_drafts").fetchone()[0],0)
            clear("absent")
            record=admit()
            result=execute(record)
            self.assertTrue(result["draft_written"])
            self.assertFalse(result["publishing_enabled"])
            self.assertEqual(journal.inspect(conn)["draft"]["phase"],"spent")
            with self.assertRaises(ValueError):
                execute(record)
            clear("matching")
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM publication_drafts").fetchone()[0],1)

    def test_fixed_draft_cli_retains_intent_until_explicit_acknowledgement(self):
        from cliplard.desktop_draft_create import report
        from cliplard.__main__ import main
        from contextlib import redirect_stdout,redirect_stderr
        from io import StringIO
        from unittest.mock import patch
        from cliplard import local_write_recovery as journal
        with database(self.data) as conn:
            account=self.account(conn)
        request={"mode":"prepare","campaign_id":self.cid,"clip_id":self.clip,
                 "account_id":account["id"],"output_sha256":hashlib.sha256(b"export bytes").hexdigest(),
                 "account_revision":account["revision"],"platform":account["platform"],
                 "metadata":{"title":"Example clip","description":"Offline fixture"}}
        plan=report(self.data,json.dumps(request),clock=self.clock)
        confirmed={**request,"mode":"create","confirmed":True,"plan_sha256":plan["plan_sha256"]}
        def call(command,payload,expected=0):
            with (patch("cliplard.desktop_draft_create.report",wraps=lambda data,raw:report(data,raw,clock=self.clock)),
                  patch("cliplard.desktop_journal_recovery.time.time",return_value=20),
                  patch("cliplard.__main__.sys.stdin") as stdin,
                  redirect_stdout(StringIO()) as out,redirect_stderr(StringIO())):
                stdin.buffer.read.return_value=json.dumps(payload).encode()
                self.assertEqual(main(["--data-dir",str(self.data),command]),expected)
                return json.loads(out.getvalue()) if expected==0 else None
        def clear(expected_state,phase):
            counts=call("desktop-journal-recovery",{"mode":"inventory"})["result"]["inventory"]
            self.assertEqual(counts["draft"],1)
            review=call("desktop-journal-recovery",{"mode":"review","kind":"draft"})["result"]
            self.assertEqual(review["phase"],phase)
            self.assertEqual(review["observation"]["state"],expected_state)
            ack={"mode":"acknowledge","kind":"draft","generation":review["generation"],
                 "reviewed_at":20,"review_sha256":review["review_sha256"],"confirmed":True}
            call("desktop-journal-recovery",{**ack,"confirmed":False},1)
            self.assertFalse(call("desktop-journal-recovery",ack)["result"]["retry_authorized"])
            call("desktop-journal-recovery",ack,1)
            self.assertEqual(call("desktop-journal-recovery",{"mode":"inventory"})["result"]["inventory"]["draft"],0)
        with patch("cliplard.desktop_pair_admission.execute_admitted",side_effect=ValueError("synthetic interrupted admission")):
            call("desktop-draft-create",confirmed,1)
        with database(self.data) as conn:
            self.assertEqual(journal.inspect(conn)["draft"]["phase"],"ready")
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM publication_drafts").fetchone()[0],0)
        call("desktop-draft-create",confirmed,1)
        clear("absent","ready")
        result=call("desktop-draft-create",confirmed)
        self.assertTrue(result["draft_written"])
        self.assertFalse(result["publishing_enabled"])
        call("desktop-draft-create",confirmed,1)
        clear("matching","spent")
        with database(self.data) as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM publication_drafts").fetchone()[0],1)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM mock_publication_attempts").fetchone()[0],0)

    def test_draft_admission_cross_connection_fence_and_acknowledgement_collision(self):
        import sqlite3
        from contextlib import closing
        from types import SimpleNamespace
        from unittest.mock import patch
        from cliplard import desktop_pair_admission as admission,local_write_recovery as journal
        from cliplard.desktop_draft_create import report
        with database(self.data) as conn:
            account=self.account(conn)
        request={"mode":"prepare","campaign_id":self.cid,"clip_id":self.clip,
                 "account_id":account["id"],"output_sha256":hashlib.sha256(b"export bytes").hexdigest(),
                 "account_revision":account["revision"],"platform":account["platform"],
                 "metadata":{"title":"Example clip","description":"Offline fixture"}}
        plan=report(self.data,json.dumps(request),clock=self.clock)
        raw=json.dumps({**request,"mode":"create","confirmed":True,
                        "plan_sha256":plan["plan_sha256"]})
        with database(self.data) as conn,closing(sqlite3.connect(self.data/"cliplard.sqlite3",timeout=0)) as other:
            samples=[]
            def locked_clock():
                self.assertTrue(conn.in_transaction)
                with self.assertRaises(sqlite3.OperationalError):
                    other.execute("BEGIN IMMEDIATE")
                self.assertFalse(other.in_transaction)
                samples.append(20)
                return 20
            admitted=admission.admit_fresh(conn,"draft",raw,clock=locked_clock)
            self.assertEqual(samples,[20,20])
            before=journal.inspect(other)
            self.assertEqual(before["draft"],admitted)
            with self.assertRaisesRegex(ValueError,"slot unavailable"):
                admission.admit_fresh(other,"draft",raw,clock=self.clock)
            review=journal.review_intent(other,"draft",now=20)
            def clear():
                return journal.acknowledge_intent(other,"draft",generation=review["generation"],reviewed_at=20,
                    review_sha256=review["review_sha256"],confirmed=True,now=20)
            with patch.object(journal.uuid,"uuid4",return_value=SimpleNamespace(hex=before["metadata"]["generation"])):
                with self.assertRaisesRegex(ValueError,"did not advance"):
                    clear()
            self.assertEqual(journal.inspect(other),before)
            self.assertTrue(clear()["acknowledged"])
            # Acknowledgement wins before the original writer enters its body.
            with self.assertRaisesRegex(ValueError,"admission unavailable"):
                admission.execute_admitted(conn,"draft",raw,reference=admitted["reference"],
                    generation=admitted["generation"],admitted_at=20,clock=self.clock)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM publication_drafts").fetchone()[0],0)
            self.assertEqual(journal.inspect(conn)["draft"]["phase"],"idle")
            self.assertFalse(conn.in_transaction)
