import hashlib
import json
from pathlib import Path
import tempfile
import unittest
from datetime import datetime,timezone
from zoneinfo import ZoneInfo,ZoneInfoNotFoundError

from cliplard.migrations import SCHEMA_VERSION
from cliplard.campaigns import create_campaign,set_paused,update_campaign
from cliplard.clip_candidates import generate_candidates,review_candidate,_row
from cliplard.clip_library import record_prepared,mark_export
from cliplard.eligibility import record_local_permission,revoke_local_permission
from cliplard.media_tools import MediaInfo
from cliplard.storage import database,register_candidate
from cliplard.transcription import Transcript,Segment
from cliplard.mock_accounts import change
from cliplard.publication_drafts import create,preview,list_drafts
from cliplard.mock_publication_schedule import reserve,calendar


class PublicationScheduleTests(unittest.TestCase):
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

    def desktop_request(self,draft,stamp=600,**overrides):
        return {"mode":"prepare","campaign_id":self.cid,"draft_id":draft["id"],
                "draft_sha256":draft["payload_sha256"],"scheduled_at":stamp,
                "timezone":"UTC","spacing_seconds":300,**overrides}

    def recovery_reference(self,plan):
        return {k:plan[k] for k in ("campaign_id","draft_id","account_id","platform","draft_sha256",
                                    "export_provenance_sha256","scheduled_at","timezone","spacing_seconds")}

    def test_desktop_slot_recovery_historical_matching_conflicting_absent(self):
        from cliplard.desktop_slot_reservation import report as reservation
        from cliplard.desktop_slot_recovery import report as recovery
        from unittest.mock import patch
        with database(self.data) as conn:
            draft=self.draft(conn)
        request=self.desktop_request(draft)
        plan=reservation(self.data,json.dumps(request),clock=self.clock)
        reference=self.recovery_reference(plan)
        path=self.data/"cliplard.sqlite3"
        before=path.read_bytes()
        absent=recovery(self.data,json.dumps(reference))
        self.assertEqual(absent["state"],"absent")
        self.assertIsNone(absent["record"])
        self.assertFalse(absent["absence_proves_failure"])
        self.assertEqual(path.read_bytes(),before)
        confirmed={**request,"mode":"reserve","confirmed":True,"plan_sha256":plan["plan_sha256"]}
        receipt=reservation(self.data,json.dumps(confirmed),clock=lambda:21)
        self.source.unlink()
        self.output.unlink()
        with database(self.data) as conn:
            change(conn,json.dumps({"action":"revoke","id":draft["account_id"],
                                    "revision":plan["account_revision"],"confirmed":True}),clock=lambda:1000)
            set_paused(conn,self.cid,True)
        before=path.read_bytes()
        with (patch("cliplard.publication_inspection.confirmed_write_database",side_effect=AssertionError("no write")),
              patch("cliplard.publication_drafts._provenance",side_effect=AssertionError("no media check")),
              patch("cliplard.mock_accounts.detail",side_effect=AssertionError("no readiness check")),
              patch("socket.create_connection",side_effect=AssertionError("no network"))):
            result=recovery(self.data,json.dumps(reference))
            self.assertEqual(result["state"],"matching")
            self.assertEqual(result["reference"],reference)
            self.assertEqual(result["record"]["slot"],receipt["slot"])
            self.assertTrue(result["read_only"])
            self.assertTrue(result["draft_payload_integrity_checked"])
            for key in ("reservation_attempt_verified","absence_proves_failure","media_integrity_checked",
                        "local_eligibility_checked","account_readiness_checked","attempt_history_checked",
                        "reservation_written","dispatch_performed","publication_permission_verified","published","publishing_enabled"):
                self.assertIs(result[key],False)
            for changed in ({"scheduled_at":601},{"spacing_seconds":60},{"draft_sha256":"0"*64},
                            {"export_provenance_sha256":"0"*64},{"platform":"tiktok"}):
                conflict=recovery(self.data,json.dumps({**reference,**changed}))
                self.assertEqual(conflict["state"],"conflicting")
                self.assertEqual(conflict["record"],result["record"])
            self.assertNotIn("Example clip",json.dumps(result))
            self.assertNotIn(str(self.root),json.dumps(result))
        self.assertEqual(path.read_bytes(),before)

    def test_desktop_slot_recovery_rejects_bad_scope_and_records(self):
        from cliplard.desktop_slot_reservation import report as reservation
        from cliplard.desktop_slot_recovery import report as recovery
        with database(self.data) as conn:
            draft=self.draft(conn)
            other=create_campaign(conn,"Other").id
        request=self.desktop_request(draft)
        plan=reservation(self.data,json.dumps(request),clock=self.clock)
        reference=self.recovery_reference(plan)
        for changed in ({"campaign_id":other},{"draft_id":"0"*32},{"account_id":"0"*32},
                        {"draft_sha256":"0"*64},{"platform":"tiktok"},{"scheduled_at":True},
                        {"timezone":"invalid/zone"},{"spacing_seconds":59},{"extra":"private"}):
            with self.assertRaises(ValueError):
                recovery(self.data,json.dumps({**reference,**changed}))
        reservation(self.data,json.dumps({**request,"mode":"reserve","confirmed":True,
                                            "plan_sha256":plan["plan_sha256"]}),clock=self.clock)
        with database(self.data) as conn:
            conn.execute("UPDATE mock_publication_slots SET created_at=1 WHERE draft_id=?",(draft["id"],))
        with self.assertRaises(ValueError):
            recovery(self.data,json.dumps(reference))
        with database(self.data) as conn:
            conn.execute("UPDATE mock_publication_slots SET created_at=20 WHERE draft_id=?",(draft["id"],))
            raw="{}"
            conn.execute("UPDATE publication_drafts SET payload_json=?,payload_sha256=? WHERE id=?",
                         (raw,hashlib.sha256(raw.encode()).hexdigest(),draft["id"]))
        with self.assertRaises(ValueError):
            recovery(self.data,json.dumps(reference))

    def test_desktop_slot_recovery_cli_read_only_and_noncreating(self):
        from cliplard.desktop_slot_reservation import report as reservation
        from cliplard.desktop_slot_recovery import report as recovery
        from cliplard.__main__ import main
        from contextlib import redirect_stdout,redirect_stderr
        from io import StringIO
        from unittest.mock import patch
        with database(self.data) as conn:
            draft=self.draft(conn)
        plan=reservation(self.data,json.dumps(self.desktop_request(draft)),clock=self.clock)
        reference=self.recovery_reference(plan)
        raw=json.dumps(reference)
        expected=recovery(self.data,raw)
        missing=self.root/"missing"
        with self.assertRaises(OSError):
            recovery(missing,raw)
        self.assertFalse(missing.exists())
        for invalid in ('{"draft_id":"a","draft_id":"b"}',"x"*2049):
            with self.assertRaises(ValueError):
                recovery(self.data,invalid)
        path=self.data/"cliplard.sqlite3"
        before=path.read_bytes()
        with (patch("cliplard.__main__.database",side_effect=AssertionError("no initializing opener")),
              patch("cliplard.activity.record",side_effect=AssertionError("no persistent diagnostics")),
              patch("cliplard.__main__.sys.stdin") as stdin,
              redirect_stdout(StringIO()) as out,redirect_stderr(StringIO())):
            stdin.buffer.read.return_value=raw.encode()
            self.assertEqual(main(["--data-dir",str(self.data),"desktop-slot-recovery"]),0)
            self.assertEqual(json.loads(out.getvalue()),expected)
        self.assertEqual(path.read_bytes(),before)

    def test_desktop_reservation_prepare_confirm_and_no_dispatch(self):
        from cliplard.desktop_slot_reservation import report
        from unittest.mock import patch
        with database(self.data) as conn:
            draft=self.draft(conn)
        request=self.desktop_request(draft)
        path=self.data/"cliplard.sqlite3"
        before=path.read_bytes()
        with (patch("cliplard.publication_inspection.confirmed_write_database",side_effect=AssertionError("no writes")),
              patch("socket.create_connection",side_effect=AssertionError("no network"))):
            plan=report(self.data,json.dumps(request),clock=self.clock)
        self.assertEqual(path.read_bytes(),before)
        self.assertTrue(plan["read_only"])
        self.assertFalse(plan["reservation_written"])
        self.assertEqual(plan["daily_recorded_count"],0)
        self.assertEqual(plan["calendar_count"],0)
        self.assertEqual(plan["daily_post_limit"],1)
        self.assertEqual(plan["local_time"],"1970-01-01T00:10:00+00:00")
        later=report(self.data,json.dumps(request),clock=lambda:21)
        self.assertEqual(later["plan_sha256"],plan["plan_sha256"])
        self.assertEqual(later["observed_at"],21)
        confirmed={**request,"mode":"reserve","confirmed":True,"plan_sha256":plan["plan_sha256"]}
        for invalid in ({**confirmed,"confirmed":False},{**confirmed,"plan_sha256":"0"*64},
                        {**confirmed,"scheduled_at":601},{**confirmed,"draft_sha256":"0"*64},
                        {**confirmed,"timezone":"invalid/zone"},{**confirmed,"spacing_seconds":True},
                        {**request,"confirmed":True},{**confirmed,"extra":"private"}):
            with self.assertRaises(ValueError):
                report(self.data,json.dumps(invalid),clock=self.clock)
        self.assertEqual(path.read_bytes(),before)
        result=report(self.data,json.dumps(confirmed),clock=lambda:21)
        self.assertTrue(result["reservation_written"])
        self.assertEqual(result["slot"]["scheduled_at"],600)
        self.assertEqual(result["slot"]["created_at"],21)
        self.assertEqual(result["plan_sha256"],plan["plan_sha256"])
        for key in ("dispatch_performed","publication_permission_verified","published","publishing_enabled"):
            self.assertIs(result[key],False)
        with self.assertRaises(ValueError):
            report(self.data,json.dumps(confirmed),clock=self.clock)
        with database(self.data) as conn:
            self.assertEqual(len(calendar(conn,self.cid,clock=self.clock)["items"]),1)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM mock_publication_attempts").fetchone()[0],0)

    def test_desktop_reservation_rejects_changed_calendar_account_and_policy(self):
        from cliplard.desktop_slot_reservation import report
        with database(self.data) as conn:
            draft=self.draft(conn)
            other=self.draft(conn)
        request=self.desktop_request(draft,86400)
        def prepared():
            return report(self.data,json.dumps(request),clock=self.clock)
        def confirm(plan):
            return report(self.data,json.dumps({**request,"mode":"reserve","confirmed":True,
                                                "plan_sha256":plan["plan_sha256"]}),clock=self.clock)
        first=prepared()
        with database(self.data) as conn:
            self.slot(conn,other,600)
        with self.assertRaisesRegex(ValueError,"preparation changed"):
            confirm(first)
        second=prepared()
        self.assertEqual(second["calendar_count"],1)
        self.assertNotEqual(first["calendar_sha256"],second["calendar_sha256"])
        with database(self.data) as conn:
            update_campaign(conn,self.cid,daily_post_limit=2)
        with self.assertRaisesRegex(ValueError,"preparation changed"):
            confirm(second)
        third=prepared()
        with database(self.data) as conn:
            change(conn,json.dumps({"action":"refresh","id":draft["account_id"],
                                    "revision":third["account_revision"],"confirmed":True}),clock=self.clock)
        with self.assertRaisesRegex(ValueError,"preparation changed"):
            confirm(third)
        fourth=prepared()
        with database(self.data) as conn:
            set_paused(conn,self.cid,True)
        with self.assertRaisesRegex(ValueError,"paused"):
            confirm(fourth)
        with database(self.data) as conn:
            set_paused(conn,self.cid,False)
        self.output.write_bytes(b"changed")
        with self.assertRaises(ValueError):
            confirm(fourth)
        with database(self.data) as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM mock_publication_slots").fetchone()[0],1)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM mock_publication_attempts").fetchone()[0],0)

    def test_desktop_reservation_cli_noncreating_and_conflicts(self):
        from cliplard.desktop_slot_reservation import report
        from cliplard.__main__ import main
        from contextlib import redirect_stdout,redirect_stderr
        from io import StringIO
        from unittest.mock import patch
        with database(self.data) as conn:
            draft=self.draft(conn)
            other=self.draft(conn)
            self.slot(conn,other,600)
        for extra in ({"scheduled_at":600},{"scheduled_at":19},{"scheduled_at":20+31*86400},
                      {"scheduled_at":86400,"spacing_seconds":60},{"scheduled_at":86400,"timezone":"invalid/zone"}):
            with self.assertRaises(ValueError):
                report(self.data,json.dumps(self.desktop_request(draft,**extra)),clock=self.clock)
        request=self.desktop_request(draft,86400)
        expected=report(self.data,json.dumps(request),clock=self.clock)
        missing=self.root/"missing"
        with self.assertRaises(OSError):
            report(missing,json.dumps(request),clock=self.clock)
        self.assertFalse(missing.exists())
        for raw in ('{"mode":"prepare","mode":"reserve"}',"x"*2049):
            with self.assertRaises(ValueError):
                report(self.data,raw,clock=self.clock)
        path=self.data/"cliplard.sqlite3"
        before=path.read_bytes()
        with (patch("cliplard.__main__.database",side_effect=AssertionError("no initializing opener")),
              patch("cliplard.activity.record",side_effect=AssertionError("no persistent diagnostics")),
              patch("cliplard.desktop_slot_reservation.report",wraps=lambda data,raw:report(data,raw,clock=self.clock)),
              patch("cliplard.__main__.sys.stdin") as stdin,
              redirect_stdout(StringIO()) as out,redirect_stderr(StringIO())):
            stdin.buffer.read.return_value=json.dumps(request).encode()
            self.assertEqual(main(["--data-dir",str(self.data),"desktop-slot-reservation"]),0)
            self.assertEqual(json.loads(out.getvalue()),expected)
        self.assertEqual(path.read_bytes(),before)

    def test_persistence_and_elapsed_never_published(self):
        with database(self.data) as conn:
            draft=self.draft(conn)
            slot=self.slot(conn,draft,600)
            self.assertFalse(slot["published"])
        with database(self.data) as conn:
            report=calendar(conn,self.cid,clock=lambda:599)
            self.assertEqual(report["items"][0]["status"],"reserved")
            self.assertEqual(calendar(conn,self.cid,clock=lambda:600)["items"][0]["status"],"elapsed_unexecuted")
            self.assertFalse(calendar(conn,self.cid,clock=lambda:1000)["items"][0]["published"])

    def test_daily_cap_and_next_day(self):
        with database(self.data) as conn:
            first=self.draft(conn)
            second=self.draft(conn)
            self.slot(conn,first,600)
            with self.assertRaisesRegex(ValueError,"daily slot"):
                self.slot(conn,second,1200)
            self.slot(conn,second,86400)
            self.assertEqual(len(calendar(conn,self.cid)["items"]),2)

    def test_spacing_on_both_sides_and_midnight(self):
        with database(self.data) as conn:
            update_campaign(conn,self.cid,daily_post_limit=4)
            conn.commit()
            first,second,third=(self.draft(conn) for _ in range(3))
            self.slot(conn,first,86400)
            for stamp in (86200,86600):
                with self.assertRaisesRegex(ValueError,"spacing"):
                    self.slot(conn,second,stamp)
            self.slot(conn,second,86100)
            self.slot(conn,third,86700)

    def test_duplicate_and_policy_pinning(self):
        with database(self.data) as conn:
            first,second=(self.draft(conn) for _ in range(2))
            self.slot(conn,first,600)
            with self.assertRaisesRegex(ValueError,"already reserved"):
                self.slot(conn,first,86400)
            with self.assertRaisesRegex(ValueError,"differs"):
                self.slot(conn,second,86400,spacing_seconds=60)
            with self.assertRaises(ValueError):
                self.slot(conn,second,86400,timezone="not/a/zone")

    def test_invalid_and_unconfirmed_requests(self):
        with database(self.data) as conn:
            draft=self.draft(conn)
            for stamp,extra in ((19,{}),(20+31*86400,{}),(True,{}),(600,{"confirmed":False}),
                                (600,{"spacing_seconds":59}),(600,{"campaign_id":"bad"})):
                with self.subTest(stamp=stamp,extra=extra),self.assertRaises(ValueError):
                    self.slot(conn,draft,stamp,**extra)
            self.assertEqual(calendar(conn,self.cid)["items"],[])

    def test_revoked_permission_and_changed_output(self):
        with database(self.data) as conn:
            draft=self.draft(conn)
            self.output.write_bytes(b"changed")
            with self.assertRaises(ValueError):
                self.slot(conn,draft,600)
            self.output.write_bytes(b"export bytes")
            revoke_local_permission(conn,self.cid,self.source)
            conn.commit()
            with self.assertRaises(ValueError):
                self.slot(conn,draft,600)

    def test_timezone_local_day_and_dst(self):
        try:
            ZoneInfo("America/New_York")
        except ZoneInfoNotFoundError:
            self.skipTest("IANA timezone data unavailable")
        with database(self.data) as conn:
            first,second=(self.draft(conn) for _ in range(2))
            # 1970-01-01 23:00 UTC and 1970-01-02 04:00 UTC
            # both fall on Jan 1 in New York.
            self.slot(conn,first,82800,timezone="America/New_York")
            with self.assertRaisesRegex(ValueError,"daily slot"):
                self.slot(conn,second,100800,timezone="America/New_York")
            slot=self.slot(conn,second,104400,timezone="America/New_York")
            self.assertTrue(slot["local_time"].startswith("1970-01-02T00:00:00"))

    def test_schema32_upgrade(self):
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
            conn.execute("DROP TABLE IF EXISTS synthetic_learning_revisions")
            conn.execute("PRAGMA user_version=32")
        with database(self.data) as conn:
            self.assertEqual(conn.execute("PRAGMA user_version").fetchone()[0],SCHEMA_VERSION)
            self.assertEqual(calendar(conn,self.cid)["items"],[])

    def test_reservation_journal_observation_is_transaction_owned_and_clock_bounded(self):
        from cliplard.desktop_slot_reservation import report as reservation
        from cliplard.desktop_slot_recovery import observe_locked,report
        from unittest.mock import patch
        with database(self.data) as conn:
            draft=self.draft(conn)
        request=self.desktop_request(draft)
        plan=reservation(self.data,json.dumps(request),clock=self.clock)
        reference=self.recovery_reference(plan)
        with database(self.data) as conn:
            with self.assertRaisesRegex(ValueError,"active transaction"):
                observe_locked(conn,reference,20)
            conn.execute("BEGIN")
            self.assertEqual(observe_locked(conn,reference,20)["state"],"absent")
            with self.assertRaises(ValueError):
                observe_locked(conn,reference,19)
            self.assertTrue(conn.in_transaction)
            conn.rollback()
        reservation(self.data,json.dumps({**request,"mode":"reserve","confirmed":True,
                    "plan_sha256":plan["plan_sha256"]}),clock=lambda:21)
        expected=report(self.data,json.dumps(reference))
        self.source.unlink()
        self.output.unlink()
        with database(self.data) as conn:
            with patch("cliplard.publication_drafts._provenance",side_effect=AssertionError("no media access")):
                conn.execute("BEGIN IMMEDIATE")
                result=observe_locked(conn,reference,21)
                self.assertEqual(result,{**expected,"observed_at":21})
                self.assertFalse(result["reservation_attempt_verified"])
                self.assertFalse(result["dispatch_performed"])
                self.assertNotIn("Offline fixture",json.dumps(result))
                for invalid in (20,True,-1):
                    with self.assertRaises(ValueError):
                        observe_locked(conn,reference,invalid)
                    self.assertTrue(conn.in_transaction)
                conn.execute("UPDATE mock_publication_slots SET created_at=22 WHERE draft_id=?",(draft["id"],))
                with self.assertRaises(ValueError):
                    observe_locked(conn,reference,21)
                self.assertEqual(observe_locked(conn,reference,22)["record"]["slot"]["created_at"],22)
                self.assertTrue(conn.in_transaction)
                conn.rollback()
            self.assertEqual(report(self.data,json.dumps(reference)),expected)

    def test_staged_expanded_reservation_review_and_legacy_writer_exclusion(self):
        from cliplard import local_write_recovery as journal
        from cliplard.desktop_slot_reservation import report
        with database(self.data) as conn:
            draft=self.draft(conn)
        request=self.desktop_request(draft)
        plan=report(self.data,json.dumps(request),clock=self.clock)
        reference=self.recovery_reference(plan)
        payload=json.dumps({k:request[k] for k in ("campaign_id","draft_id","scheduled_at","timezone","spacing_seconds")}|
                           {"confirmed":True})
        with database(self.data) as conn:
            def admit():
                with conn:
                    conn.execute("BEGIN IMMEDIATE")
                    slot=journal.read_locked(conn,expanded=True)["reservation"]
                    return journal._admit_locked(conn,"reservation",reference,
                        expected_generation=slot["generation"],admitted_at=20,expanded=True)
            def ack(review):
                return journal.acknowledge_intent(conn,"reservation",generation=review["generation"],
                    reviewed_at=review["observation"]["observed_at"],review_sha256=review["review_sha256"],
                    confirmed=True,now=22,expanded=True)
            admit()
            with self.assertRaisesRegex(ValueError,"Local recovery slot unavailable"):
                reserve(conn,payload,clock=self.clock)
            self.assertFalse(conn.in_transaction)
            absent=journal.review_intent(conn,"reservation",now=20,expanded=True)
            self.assertEqual(absent["observation"]["state"],"absent")
            self.assertFalse(absent["observation"]["reservation_attempt_verified"])
            from cliplard.desktop_journal_recovery import report as journal_report
            inventory=journal_report(self.data,'{"mode":"inventory"}',clock=self.clock)["result"]
            self.assertEqual(inventory["inventory"]["reservation"],1)
            self.assertEqual(inventory["supported_kinds"],list(journal.KINDS_49))
            self.assertEqual(journal_report(self.data,'{"mode":"review","kind":"reservation"}',clock=self.clock)["result"],absent)
            self.assertTrue(ack(absent)["acknowledged"])
            created=reserve(conn,payload,clock=lambda:21)
            admit()
            matching=journal.review_intent(conn,"reservation",now=21,expanded=True)
            self.assertEqual(matching["observation"]["state"],"matching")
            self.assertEqual(matching["observation"]["record"]["slot"],created)
            with conn:
                conn.execute("UPDATE mock_publication_slots SET created_at=22 WHERE draft_id=?",(draft["id"],))
            with self.assertRaisesRegex(ValueError,"observation changed"):
                ack(matching)
            fresh=journal.review_intent(conn,"reservation",now=22,expanded=True)
            self.assertFalse(ack(fresh)["retry_authorized"])
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM mock_publication_slots").fetchone()[0],1)

    def test_staged_fenced_reservation_body_revalidates_reference_and_rolls_back(self):
        from cliplard import mock_publication_schedule as schedule,local_write_recovery as journal
        from cliplard.desktop_slot_reservation import report
        with database(self.data) as conn:
            draft=self.draft(conn)
        request=self.desktop_request(draft)
        plan=report(self.data,json.dumps(request),clock=self.clock)
        reference=schedule._write_reference(plan)
        data={k:request[k] for k in ("campaign_id","draft_id","scheduled_at","timezone","spacing_seconds")}
        with database(self.data) as conn:
            def admit(ref):
                return journal.admit(conn,"reservation",ref,expected_generation=journal.inspect(conn)["reservation"]["generation"],admitted_at=20)
            def fence(record):
                return journal.fenced_database_write(conn,"reservation",record["reference"],generation=record["generation"],admitted_at=20)
            def body(ref):
                return schedule._reserve_locked(conn,data,20,expected_draft_sha256=plan["draft_sha256"],
                    expected_plan_sha256=plan["plan_sha256"],expected_reference=ref)
            def clear():
                review=journal.review_intent(conn,"reservation",now=20)
                journal.acknowledge_intent(conn,"reservation",generation=review["generation"],reviewed_at=20,
                    review_sha256=review["review_sha256"],confirmed=True,now=20)
            with self.assertRaisesRegex(ValueError,"active transaction"):
                body(reference)
            wrong=admit({**reference,"scheduled_at":reference["scheduled_at"]+1})
            with self.assertRaisesRegex(ValueError,"admission reference changed"):
                with fence(wrong):
                    body(wrong["reference"])
            self.assertEqual(journal.inspect(conn)["reservation"]["phase"],"spent")
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM mock_publication_slots").fetchone()[0],0)
            clear()
            record=admit(reference)
            with self.assertRaisesRegex(RuntimeError,"synthetic rollback"):
                with fence(record):
                    body(reference)
                    self.assertTrue(conn.in_transaction)
                    raise RuntimeError("synthetic rollback")
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM mock_publication_slots").fetchone()[0],0)
            with self.assertRaises(ValueError),fence(record):
                self.fail("Spent reservation admission replayed")
            clear()
            record=admit(reference)
            with fence(record):
                created=body(reference)
                evidence=journal._review_locked(conn,"reservation",20)["observation"]
                self.assertEqual(evidence["state"],"matching")
                self.assertEqual(evidence["record"]["slot"],created)
                self.assertFalse(evidence["dispatch_performed"])
            self.assertEqual(journal.inspect(conn)["reservation"]["phase"],"spent")
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM mock_publication_slots").fetchone()[0],1)
            clear()

    def test_atomic_reservation_admission_and_bounded_receipt(self):
        from cliplard import desktop_pair_admission as admission,local_write_recovery as journal
        from unittest.mock import patch
        from cliplard.desktop_slot_reservation import report
        with database(self.data) as conn:
            draft=self.draft(conn)
        request=self.desktop_request(draft)
        plan=report(self.data,json.dumps(request),clock=self.clock)
        confirmed={**request,"mode":"reserve","confirmed":True,"plan_sha256":plan["plan_sha256"]}
        raw=json.dumps(confirmed)
        with database(self.data) as conn:
            before=journal.inspect(conn)
            def admit():
                return admission.admit_fresh(conn,"reservation",raw,clock=self.clock)
            def execute(record,clock=self.clock):
                return admission.execute_admitted(conn,"reservation",raw,reference=record["reference"],
                    generation=record["generation"],admitted_at=record["admitted_at"],clock=clock)
            def clear(expected):
                review=journal.review_intent(conn,"reservation",now=20)
                self.assertEqual(review["observation"]["state"],expected)
                receipt=journal.acknowledge_intent(conn,"reservation",generation=review["generation"],reviewed_at=20,
                    review_sha256=review["review_sha256"],confirmed=True,now=20)
                self.assertFalse(receipt["retry_authorized"])
            with self.assertRaises(ValueError):
                admission.admit_fresh(conn,"reservation",json.dumps({**confirmed,"plan_sha256":"0"*64}),clock=self.clock)
            times=iter((20,19))
            with self.assertRaisesRegex(ValueError,"clock regressed"):
                admission.admit_fresh(conn,"reservation",raw,clock=lambda:next(times))
            self.assertEqual(journal.inspect(conn),before)
            record=admit()
            with self.assertRaisesRegex(ValueError,"slot unavailable"):
                admit()
            with self.assertRaisesRegex(ValueError,"clock regressed"):
                execute(record,clock=lambda:19)
            self.assertEqual(journal.inspect(conn)["reservation"]["phase"],"spent")
            clear("absent")
            record=admit()
            with patch.object(admission,"MAX_RECEIPT",1):
                with self.assertRaisesRegex(ValueError,"receipt too large"):
                    execute(record)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM mock_publication_slots").fetchone()[0],0)
            clear("absent")
            record=admit()
            result=execute(record)
            self.assertTrue(result["reservation_written"])
            self.assertFalse(result["publishing_enabled"])
            self.assertEqual(journal.inspect(conn)["reservation"]["phase"],"spent")
            with self.assertRaises(ValueError):
                execute(record)
            clear("matching")
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM mock_publication_slots").fetchone()[0],1)

    def test_fixed_reservation_cli_retains_intent_until_explicit_acknowledgement(self):
        from cliplard.desktop_slot_reservation import report
        from cliplard.__main__ import main
        from contextlib import redirect_stdout,redirect_stderr
        from io import StringIO
        from unittest.mock import patch
        from cliplard import local_write_recovery as journal
        with database(self.data) as conn:
            draft=self.draft(conn)
        request=self.desktop_request(draft)
        plan=report(self.data,json.dumps(request),clock=self.clock)
        confirmed={**request,"mode":"reserve","confirmed":True,"plan_sha256":plan["plan_sha256"]}
        def call(command,payload,expected=0):
            with (patch("cliplard.desktop_slot_reservation.report",wraps=lambda data,raw:report(data,raw,clock=self.clock)),
                  patch("cliplard.desktop_journal_recovery.time.time",return_value=20),
                  patch("cliplard.__main__.sys.stdin") as stdin,
                  redirect_stdout(StringIO()) as out,redirect_stderr(StringIO())):
                stdin.buffer.read.return_value=json.dumps(payload).encode()
                self.assertEqual(main(["--data-dir",str(self.data),command]),expected)
                return json.loads(out.getvalue()) if expected==0 else None
        def clear(expected_state,phase):
            counts=call("desktop-journal-recovery",{"mode":"inventory"})["result"]["inventory"]
            self.assertEqual(counts["reservation"],1)
            review=call("desktop-journal-recovery",{"mode":"review","kind":"reservation"})["result"]
            self.assertEqual(review["phase"],phase)
            self.assertEqual(review["observation"]["state"],expected_state)
            ack={"mode":"acknowledge","kind":"reservation","generation":review["generation"],
                 "reviewed_at":20,"review_sha256":review["review_sha256"],"confirmed":True}
            call("desktop-journal-recovery",{**ack,"confirmed":False},1)
            self.assertFalse(call("desktop-journal-recovery",ack)["result"]["retry_authorized"])
            call("desktop-journal-recovery",ack,1)
            self.assertEqual(call("desktop-journal-recovery",{"mode":"inventory"})["result"]["inventory"]["reservation"],0)
        with patch("cliplard.desktop_pair_admission.execute_admitted",side_effect=ValueError("synthetic interrupted admission")):
            call("desktop-slot-reservation",confirmed,1)
        with database(self.data) as conn:
            self.assertEqual(journal.inspect(conn)["reservation"]["phase"],"ready")
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM mock_publication_slots").fetchone()[0],0)
        call("desktop-slot-reservation",confirmed,1)
        clear("absent","ready")
        result=call("desktop-slot-reservation",confirmed)
        self.assertTrue(result["reservation_written"])
        self.assertFalse(result["publishing_enabled"])
        call("desktop-slot-reservation",confirmed,1)
        clear("matching","spent")
        with database(self.data) as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM mock_publication_slots").fetchone()[0],1)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM mock_publication_attempts").fetchone()[0],0)

    def test_reservation_admission_cross_connection_fence_and_acknowledgement_collision(self):
        import sqlite3
        from contextlib import closing
        from types import SimpleNamespace
        from unittest.mock import patch
        from cliplard import desktop_pair_admission as admission,local_write_recovery as journal
        from cliplard.desktop_slot_reservation import report
        with database(self.data) as conn:
            draft=self.draft(conn)
        request=self.desktop_request(draft)
        plan=report(self.data,json.dumps(request),clock=self.clock)
        raw=json.dumps({**request,"mode":"reserve","confirmed":True,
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
            admitted=admission.admit_fresh(conn,"reservation",raw,clock=locked_clock)
            self.assertEqual(samples,[20,20])
            before=journal.inspect(other)
            self.assertEqual(before["reservation"],admitted)
            with self.assertRaisesRegex(ValueError,"slot unavailable"):
                admission.admit_fresh(other,"reservation",raw,clock=self.clock)
            review=journal.review_intent(other,"reservation",now=20)
            def clear():
                return journal.acknowledge_intent(other,"reservation",generation=review["generation"],reviewed_at=20,
                    review_sha256=review["review_sha256"],confirmed=True,now=20)
            with patch.object(journal.uuid,"uuid4",return_value=SimpleNamespace(hex=before["metadata"]["generation"])):
                with self.assertRaisesRegex(ValueError,"did not advance"):
                    clear()
            self.assertEqual(journal.inspect(other),before)
            self.assertTrue(clear()["acknowledged"])
            # Acknowledgement wins before the original writer enters its body.
            with self.assertRaisesRegex(ValueError,"admission unavailable"):
                admission.execute_admitted(conn,"reservation",raw,reference=admitted["reference"],
                    generation=admitted["generation"],admitted_at=20,clock=self.clock)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM mock_publication_slots").fetchone()[0],0)
            self.assertEqual(journal.inspect(conn)["reservation"]["phase"],"idle")
            self.assertFalse(conn.in_transaction)
