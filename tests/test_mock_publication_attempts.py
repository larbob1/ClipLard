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
from cliplard.publication_drafts import create
from cliplard.mock_publication_schedule import reserve
from cliplard.mock_publication_attempts import status,begin,reconcile


class AttemptTests(unittest.TestCase):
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


    def slot(self,conn,draft,stamp,**overrides):
        data={"campaign_id":self.cid,"draft_id":draft["id"],"scheduled_at":stamp,
              "timezone":"UTC","spacing_seconds":300,"confirmed":True,**overrides}
        return reserve(conn,json.dumps(data),clock=self.clock)


    def reserved(self,conn):
        d=self.draft(conn)
        self.slot(conn,d,600)
        return d["id"]

    def start(self,conn,did,n=0,now=600,confirmed=True):
        return begin(conn,self.cid,did,expected_attempt=n,confirmed=confirmed,clock=lambda:now)

    def observe(self,conn,did,outcome,n=1,expected="pending",now=610,cooldown=None):
        return reconcile(conn,self.cid,did,attempt=n,expected_state=expected,outcome=outcome,
                         cooldown_seconds=cooldown,confirmed=True,clock=lambda:now)

    def test_due_and_confirmation(self):
        with database(self.data) as conn:
            did=self.reserved(conn)
            self.assertEqual(status(conn,self.cid,did)["state"],"not_started")
            for now,confirmed in ((599,True),(600,False)):
                with self.assertRaises(ValueError):
                    self.start(conn,did,now=now,confirmed=confirmed)
            result=self.start(conn,did)
            self.assertTrue(result["requires_reconciliation"])
            self.assertFalse(result["published"])

    def test_pending_and_ambiguous_persist_across_restart(self):
        with database(self.data) as conn:
            did=self.reserved(conn)
            key=self.start(conn,did)["idempotency_key"]
        with database(self.data) as conn:
            with self.assertRaises(ValueError):
                self.start(conn,did,n=1)
            result=self.observe(conn,did,"ambiguous")
            self.assertTrue(result["requires_reconciliation"])
        with database(self.data) as conn:
            self.assertEqual(status(conn,self.cid,did)["idempotency_key"],key)
            with self.assertRaises(ValueError):
                self.start(conn,did,n=1,now=800)
            result=self.observe(conn,did,"accepted",expected="ambiguous",now=810)
            self.assertEqual(result["state"],"accepted")
            self.assertFalse(result["published"])
            with self.assertRaises(ValueError):
                self.start(conn,did,n=1,now=900)

    def test_rate_limit_and_retry_key(self):
        with database(self.data) as conn:
            did=self.reserved(conn)
            key=self.start(conn,did)["idempotency_key"]
            self.observe(conn,did,"rate_limited",cooldown=120)
            with self.assertRaises(ValueError):
                self.start(conn,did,n=1,now=729)
            result=self.start(conn,did,n=1,now=730)
            self.assertEqual([a["idempotency_key"] for a in result["attempts"]],[key,key])
            self.assertEqual(result["attempts"][0]["state"],"rate_limited")

    def test_bounded_retry_count_and_cooldown(self):
        with database(self.data) as conn:
            did=self.reserved(conn)
            for n in range(3):
                at=600+n*100
                self.start(conn,did,n=n,now=at)
                for cooldown in (None,True,59,86401):
                    with self.assertRaises(ValueError):
                        self.observe(conn,did,"not_found",n=n+1,now=at+1,cooldown=cooldown)
                self.observe(conn,did,"not_found",n=n+1,now=at+1,cooldown=60)
            self.assertFalse(status(conn,self.cid,did,clock=lambda:1000)["retry_window_open"])
            with self.assertRaises(ValueError):
                self.start(conn,did,n=3,now=1000)

    def test_terminal_rejection_and_stale_state(self):
        with database(self.data) as conn:
            did=self.reserved(conn)
            self.start(conn,did)
            with self.assertRaises(ValueError):
                self.start(conn,did)
            with self.assertRaises(ValueError):
                self.observe(conn,did,"accepted",expected="ambiguous")
            self.observe(conn,did,"rejected")
            with self.assertRaises(ValueError):
                self.observe(conn,did,"accepted")
            with self.assertRaises(ValueError):
                self.start(conn,did,n=1,now=800)

    def test_revocation_blocks_new_attempt_but_not_reconciliation(self):
        with database(self.data) as conn:
            did=self.reserved(conn)
            self.start(conn,did)
            revoke_local_permission(conn,self.cid,self.source)
            conn.commit()
            self.observe(conn,did,"not_found",cooldown=60)
            with self.assertRaises(ValueError):
                self.start(conn,did,n=1,now=700)
            self.assertEqual(len(status(conn,self.cid,did)["attempts"]),1)

    def test_scope_and_changed_provenance(self):
        with database(self.data) as conn:
            did=self.reserved(conn)
            other=create_campaign(conn,"Other").id
            conn.commit()
            with self.assertRaises(ValueError):
                status(conn,other,did)
            self.output.write_bytes(b"changed")
            with self.assertRaises(ValueError):
                self.start(conn,did)
            self.assertEqual(status(conn,self.cid,did)["attempts"],[])

    def test_schema33_upgrade(self):
        with database(self.data) as conn:
            did=self.reserved(conn)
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
            conn.execute("DROP TABLE IF EXISTS synthetic_learning_revisions")
            conn.execute("PRAGMA user_version=33")
        with database(self.data) as conn:
            self.assertEqual(conn.execute("PRAGMA user_version").fetchone()[0],SCHEMA_VERSION)
            self.assertEqual(status(conn,self.cid,did)["state"],"not_started")

    def test_calendar_review_due_reconciliation_and_terminal(self):
        from cliplard.calendar_review import preview
        from unittest.mock import patch
        with database(self.data) as conn:
            did=self.reserved(conn)
            self.assertEqual(preview(conn,self.cid,at_utc=599)["counts"]["future"],1)
            self.assertEqual(preview(conn,self.cid,at_utc=600)["counts"]["due_unstarted"],1)
            self.start(conn,did)
            before=conn.total_changes
            with patch("cliplard.publication_drafts._provenance",side_effect=AssertionError("no media reads")):
                result=preview(conn,self.cid,at_utc=600)
            self.assertEqual(result["counts"]["reconciliation_required"],1)
            self.assertTrue(result["items"][0]["requires_reconciliation"])
            self.assertFalse(result["retry_authorized"])
            self.assertEqual(conn.total_changes,before)
            self.observe(conn,did,"ambiguous")
            self.observe(conn,did,"accepted",expected="ambiguous",now=620)
            result=preview(conn,self.cid,at_utc=621)
            self.assertEqual(result["counts"]["accepted_fixture"],1)
            self.assertFalse(result["published"])
            self.assertFalse(result["items"][0]["published"])
            self.assertNotIn("idempotency_key",json.dumps(result))

    def test_calendar_review_cooldown_exhaustion_and_clock(self):
        from cliplard.calendar_review import preview
        with database(self.data) as conn:
            did=self.reserved(conn)
            self.start(conn,did)
            self.observe(conn,did,"rate_limited",cooldown=120)
            for now,state in ((609,"clock_regressed"),(610,"cooldown"),(729,"cooldown"),(730,"retry_window_open")):
                self.assertEqual(preview(conn,self.cid,at_utc=now)["counts"][state],1)
            self.start(conn,did,n=1,now=730)
            self.observe(conn,did,"not_found",n=2,now=731,cooldown=60)
            self.start(conn,did,n=2,now=791)
            self.observe(conn,did,"not_found",n=3,now=792,cooldown=60)
            result=preview(conn,self.cid,at_utc=900)
            self.assertEqual(result["counts"]["retry_exhausted"],1)
            self.assertEqual(result["items"][0]["attempt_count"],3)

    def test_calendar_review_invalid_history_and_scope(self):
        from cliplard.calendar_review import preview
        with database(self.data) as conn:
            did=self.reserved(conn)
            self.start(conn,did)
            conn.execute("UPDATE mock_publication_attempts SET idempotency_key=?",("a"*64,))
            other=create_campaign(conn,"Other").id
            conn.commit()
            result=preview(conn,self.cid,at_utc=600)
            self.assertEqual(result["counts"]["invalid_record"],1)
            self.assertEqual(result["total"],1)
            self.assertIsNone(result["items"][0]["draft_id"])
            self.assertEqual(preview(conn,other,at_utc=600)["total"],0)
            self.assertEqual(conn.execute("SELECT state FROM mock_publication_attempts").fetchone()[0],"pending")

    def test_legacy_calendar_and_attempt_cli_existing_database_only(self):
        from cliplard.__main__ import main
        from contextlib import redirect_stdout,redirect_stderr
        from io import StringIO
        from unittest.mock import patch
        with database(self.data) as conn:
            did=self.reserved(conn)
        path=self.data/"cliplard.sqlite3"
        before=path.read_bytes()
        missing=self.root/"missing"
        commands=[["mock-calendar",self.cid],["mock-attempt-status",self.cid,did]]
        with (patch("cliplard.__main__.database",side_effect=AssertionError("no writable opener")),
              patch("cliplard.activity.record",side_effect=AssertionError("no persistent diagnostics"))):
            for args in commands:
                with redirect_stdout(StringIO()) as out,redirect_stderr(StringIO()):
                    self.assertEqual(main(["--data-dir",str(self.data),*args]),0)
                self.assertFalse(json.loads(out.getvalue())["publishing_enabled"])
                with redirect_stdout(StringIO()),redirect_stderr(StringIO()):
                    self.assertEqual(main(["--data-dir",str(missing),*args]),1)
            with redirect_stdout(StringIO()),redirect_stderr(StringIO()):
                self.assertEqual(main(["--data-dir",str(self.data),"mock-attempt-status",self.cid,"0"*32]),1)
        self.assertFalse(missing.exists())
        self.assertEqual(path.read_bytes(),before)

    def test_calendar_review_cli_existing_database_only(self):
        from cliplard.__main__ import main
        from contextlib import redirect_stdout,redirect_stderr
        from io import StringIO
        with database(self.data) as conn:
            self.reserved(conn)
        missing=self.data/"absent"
        args=["mock-calendar-review",self.cid,"--at-utc","600"]
        with redirect_stdout(StringIO()),redirect_stderr(StringIO()):
            self.assertEqual(main(["--data-dir",str(missing),*args]),1)
        self.assertFalse(missing.exists())
        before=(self.data/"cliplard.sqlite3").read_bytes()
        with redirect_stdout(StringIO()) as out,redirect_stderr(StringIO()):
            self.assertEqual(main(["--data-dir",str(self.data),*args]),0)
        self.assertEqual(json.loads(out.getvalue())["counts"]["due_unstarted"],1)
        self.assertEqual((self.data/"cliplard.sqlite3").read_bytes(),before)

    def test_desktop_schedule_review_read_only_modes(self):
        from cliplard.desktop_schedule import report
        with database(self.data) as conn:
            did=self.reserved(conn)
            self.start(conn,did)
        path=self.data/"cliplard.sqlite3"
        before=path.read_bytes()
        selection={"campaign_id":self.cid,"mode":"calendar","page":0}
        result=report(self.data,json.dumps(selection),clock=lambda:600)
        self.assertTrue(result["read_only"])
        self.assertFalse(result["dispatch_performed"])
        self.assertEqual(result["report"]["counts"]["reconciliation_required"],1)
        self.assertEqual(result["report"]["daily_summary_scope"],"visible_page_dates")
        self.assertEqual(result["report"]["recorded_days"],1)
        from cliplard.desktop_attempt_detail import report as attempt_report
        reference=result["report"]["items"][0]["attempt_reference"]
        self.assertEqual(reference["draft_id"],did)
        self.assertEqual(attempt_report(self.data,json.dumps(reference),clock=lambda:600)["state"],"pending")
        from cliplard.calendar_review import report as legacy_report
        self.assertNotIn("attempt_reference",legacy_report(self.data,self.cid,at_utc=600)["items"][0])
        self.assertEqual(len(result["report"]["daily_recorded_counts"]),1)
        self.assertFalse(result["report"]["published"])
        self.assertNotIn("idempotency_key",json.dumps(result))
        scheduler=report(self.data,json.dumps({**selection,"mode":"scheduler"}),clock=lambda:600)
        self.assertFalse(scheduler["report"]["launch_authorized"])
        self.assertEqual(path.read_bytes(),before)

    def test_desktop_schedule_review_invalid_and_missing(self):
        from cliplard.desktop_schedule import report
        missing=self.root/"absent"
        selection={"campaign_id":self.cid,"mode":"calendar","page":0}
        for changes in ({"page":True},{"page":40},{"mode":"scheduler","page":1},{"mode":"retry"},{"campaign_id":"bad"}):
            with self.assertRaises(ValueError):
                report(missing,json.dumps({**selection,**changes}))
        with self.assertRaises(OSError):
            report(missing,json.dumps(selection))
        self.assertFalse(missing.exists())

    def attempt_detail_reference(self,conn,did):
        digest,provenance,aid=conn.execute(
            "SELECT payload_sha256,provenance_sha256,account_id FROM publication_drafts WHERE id=?",
            (did,)).fetchone()
        return {"campaign_id":self.cid,"draft_id":did,"account_id":aid,
                "platform":"youtube","draft_sha256":digest,"export_provenance_sha256":provenance,
                "scheduled_at":600,"timezone":"UTC","spacing_seconds":300}

    def test_exact_desktop_attempt_detail_history(self):
        from cliplard.desktop_attempt_detail import report
        from unittest.mock import patch
        with database(self.data) as conn:
            did=self.reserved(conn)
            ref=self.attempt_detail_reference(conn,did)
        self.assertEqual(report(self.data,json.dumps(ref),clock=lambda:599)["state"],"not_started")
        with database(self.data) as conn:
            self.start(conn,did)
            self.observe(conn,did,"rate_limited",cooldown=120)
            self.start(conn,did,n=1,now=730)
            self.observe(conn,did,"ambiguous",n=2,now=731)
            revoke_local_permission(conn,self.cid,self.source)
            conn.commit()
        path=self.data/"cliplard.sqlite3"
        before=path.read_bytes()
        with patch("cliplard.publication_drafts._provenance",side_effect=AssertionError("no media")):
            result=report(self.data,json.dumps(ref),clock=lambda:730)
        self.assertEqual(result["attempt_count"],2)
        self.assertEqual(result["state"],"ambiguous")
        self.assertTrue(result["clock_regressed"])
        self.assertTrue(result["requires_reconciliation"])
        self.assertEqual(result["attempts"][0]["retry_at"],730)
        self.assertNotIn("idempotency_key",json.dumps(result))
        self.assertFalse(result["retry_authorized"])
        self.assertFalse(result["published"])
        self.assertFalse(result["local_eligibility_checked"])
        for changed in ({"campaign_id":"0"*32},{"account_id":"0"*32},
                        {"scheduled_at":601},{"draft_sha256":"0"*64},
                        {"export_provenance_sha256":"0"*64},{"spacing_seconds":301}):
            with self.assertRaises(ValueError):
                report(self.data,json.dumps({**ref,**changed}))
        self.assertEqual(path.read_bytes(),before)

    def test_exact_desktop_attempt_detail_corrupt_and_missing(self):
        from cliplard.desktop_attempt_detail import report
        with database(self.data) as conn:
            did=self.reserved(conn)
            ref=self.attempt_detail_reference(conn,did)
            self.start(conn,did)
            conn.execute("UPDATE mock_publication_attempts SET started_at=599")
            conn.commit()
        with self.assertRaises(ValueError):
            report(self.data,json.dumps(ref))
        with database(self.data) as conn:
            conn.execute("UPDATE mock_publication_attempts SET started_at=600,idempotency_key=?",("0"*64,))
            conn.commit()
        with self.assertRaises(ValueError):
            report(self.data,json.dumps(ref))
        missing=self.root/"missing-attempt"
        with self.assertRaises(OSError):
            report(missing,json.dumps(ref))
        self.assertFalse(missing.exists())
        with self.assertRaises(ValueError):
            report(missing,json.dumps({**ref,"retry":True}))
