from datetime import datetime,timezone
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from zoneinfo import ZoneInfo,ZoneInfoNotFoundError

from cliplard.migrations import SCHEMA_VERSION
from cliplard.campaigns import create_campaign,update_campaign,set_paused
from cliplard.scheduler import status,control,tick
from cliplard.scheduler_config import configure,preview
from cliplard.resources import Resources,GIB
from cliplard.storage import database


def utc(year,month,day,hour=0,minute=0):
    return int(datetime(year,month,day,hour,minute,tzinfo=timezone.utc).timestamp())


class ScheduleTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.data=Path(tmp.name).resolve()
        self.sample=lambda destination:Resources(30*GIB,8*GIB,10)
        with database(self.data) as conn:
            self.ids=[]
            for name in ("One","Two"):
                cid=create_campaign(conn,name).id
                update_campaign(conn,cid,automation_mode="semi_automatic")
                set_paused(conn,cid,False)
                self.ids.append(cid)
            self.ids.sort()
        self.cid,self.other=self.ids
        self.config={"timezone":"UTC","windows":[{"days":[0],"start_minute":1320,"end_minute":360}],
                     "min_interval_seconds":300,"max_active_tasks":1}

    def save(self,conn,**changes):
        return configure(conn,self.cid,{**self.config,**changes},expected_revision=0,confirmed=True)

    def start(self,conn):
        return control(conn,"start",expected_revision=status(conn)["revision"],confirmed=True)

    def test_default_unconfigured_and_overnight_boundaries(self):
        with database(self.data) as conn:
            self.assertTrue(preview(conn,self.cid,at_utc=utc(2026,1,5,12))["allowed"])
            self.save(conn)
            for at,allowed in ((utc(2026,1,5,21,59),False),(utc(2026,1,5,22),True),
                               (utc(2026,1,6,0),True),(utc(2026,1,6,5,59),True),
                               (utc(2026,1,6,6),False),(utc(2026,1,6,22),False)):
                with self.subTest(at=at):
                    result=preview(conn,self.cid,at_utc=at)
                    self.assertEqual(result["allowed"],allowed)
                    self.assertEqual(result["reasons"],[] if allowed else ["outside_window"])
            self.assertTrue(preview(conn,self.other,at_utc=utc(2026,1,5,12))["allowed"])

    def test_daytime_full_day_and_week_wrap(self):
        with database(self.data) as conn:
            self.save(conn,windows=[{"days":[6],"start_minute":1380,"end_minute":60},
                                    {"days":[2],"start_minute":0,"end_minute":1440}])
            for at,allowed in ((utc(2026,1,4,23),True),(utc(2026,1,5,0,59),True),
                               (utc(2026,1,5,1),False),(utc(2026,1,7,23,59),True),
                               (utc(2026,1,8,0),False)):
                self.assertEqual(preview(conn,self.cid,at_utc=at)["allowed"],allowed)

    def test_dst_repeated_wall_time(self):
        try:
            ZoneInfo("America/New_York")
        except ZoneInfoNotFoundError:
            self.skipTest("Local IANA zone data unavailable")
        with database(self.data) as conn:
            self.save(conn,timezone="America/New_York",windows=[{"days":[6],"start_minute":60,"end_minute":120}])
            first=preview(conn,self.cid,at_utc=utc(2026,11,1,5,30))
            second=preview(conn,self.cid,at_utc=utc(2026,11,1,6,30))
            self.assertTrue(first["allowed"])
            self.assertTrue(second["allowed"])
            self.assertTrue(first["local_time"].endswith("-04:00"))
            self.assertTrue(second["local_time"].endswith("-05:00"))
            self.assertFalse(preview(conn,self.cid,at_utc=utc(2026,11,1,7))["allowed"])

    def test_validation_and_revision_conflicts(self):
        with database(self.data) as conn:
            for changes in ({"timezone":"../bad"},{"timezone":"Not/A_Zone"},{"max_active_tasks":True},
                            {"min_interval_seconds":-1},{"windows":[{"days":[0,0],"start_minute":60,"end_minute":120}]},
                            {"windows":[{"days":[True],"start_minute":60,"end_minute":60}]}):
                with self.subTest(changes=changes),self.assertRaises(ValueError):
                    self.save(conn,**changes)
            self.save(conn)
            with self.assertRaises(ValueError):
                self.save(conn)
            with self.assertRaises(ValueError):
                configure(conn,self.cid,self.config,expected_revision=1)
            with self.assertRaises(ValueError):
                preview(conn,self.cid,at_utc=True)
            self.assertEqual(preview(conn,self.cid,at_utc=utc(2026,1,5,22))["revision"],1)

    def test_pacing_persisted_and_rotation_past_deferred_campaign(self):
        at=utc(2026,1,5,22)
        with database(self.data) as conn:
            self.save(conn)
            self.start(conn)
            with patch("cliplard.scheduler.automation_tick",return_value={}) as run:
                self.assertEqual(tick(conn,self.sample,clock=lambda:at)["campaign_id"],self.cid)
                self.assertEqual(tick(conn,self.sample,clock=lambda:at)["campaign_id"],self.other)
                self.assertEqual(run.call_count,2)
        with database(self.data) as conn:
            with patch("cliplard.scheduler.automation_tick",return_value={}) as run:
                result=tick(conn,self.sample,clock=lambda:at+299)
                self.assertEqual(result["outcome"],"schedule_deferred")
                self.assertEqual(result["schedule_reasons"],["pacing"])
                run.assert_not_called()
                self.assertEqual(tick(conn,self.sample,clock=lambda:at+300)["campaign_id"],self.other)
                self.assertEqual(tick(conn,self.sample,clock=lambda:at+300)["campaign_id"],self.cid)
            self.assertEqual(preview(conn,self.cid,at_utc=at+299)["reasons"],["clock_regressed"])
            self.assertEqual(preview(conn,self.cid,at_utc=at+600)["last_dispatch"],at+300)

    def test_concurrency_and_active_supervisor_edit_gate(self):
        at=utc(2026,1,5,22)
        with database(self.data) as conn:
            self.save(conn)
            self.start(conn)
            with patch("cliplard.scheduler_config._active",return_value=1):
                self.assertEqual(preview(conn,self.cid,at_utc=at)["reasons"],["campaign_concurrency"])
                self.assertEqual(tick(conn,self.sample,clock=lambda:at)["outcome"],"schedule_deferred")
            def dispatch(*args,**kwargs):
                with database(self.data) as other:
                    with self.assertRaises(ValueError):
                        configure(other,self.cid,self.config,expected_revision=1,confirmed=True)
                return {}
            with patch("cliplard.scheduler.automation_tick",side_effect=dispatch):
                tick(conn,self.sample,clock=lambda:at)

    def test_corrupt_schedule_fails_closed_without_blocking_other_campaign(self):
        at=utc(2026,1,5,22)
        with database(self.data) as conn:
            self.save(conn)
            conn.execute("UPDATE scheduler_campaign_schedules SET payload_json='{}'")
            conn.commit()
            self.start(conn)
            with patch("cliplard.scheduler.automation_tick",return_value={}) as run:
                self.assertEqual(tick(conn,self.sample,clock=lambda:at)["schedule_reasons"],["schedule_unavailable"])
                run.assert_not_called()
                self.assertEqual(tick(conn,self.sample,clock=lambda:at)["campaign_id"],self.other)
                run.assert_called_once()

    def test_schema28_upgrade_preserves_scheduler_and_defaults(self):
        with database(self.data) as conn:
            self.start(conn)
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
            conn.execute("DROP TABLE mock_accounts")
            conn.execute("DROP TABLE activity_events")
            conn.execute("DROP TABLE scheduler_campaign_schedules")
            conn.execute("DROP TABLE IF EXISTS synthetic_learning_revisions")
            conn.execute("PRAGMA user_version=28")
        with database(self.data) as conn:
            self.assertEqual(conn.execute("PRAGMA user_version").fetchone()[0],SCHEMA_VERSION)
            self.assertEqual(status(conn)["state"],"ready")
            self.assertFalse(preview(conn,self.cid,at_utc=utc(2026,1,5))["configured"])

    def test_readiness_matches_rotation_and_window_without_dispatch(self):
        from cliplard.scheduler_readiness import preview as readiness
        at=utc(2026,1,5,22)
        with database(self.data) as conn:
            self.save(conn)
            self.start(conn)
            before=conn.total_changes
            with patch("cliplard.scheduler.automation_tick",side_effect=AssertionError("no dispatch")):
                result=readiness(conn,self.cid,at_utc=at,sample=self.sample(None))
                other=readiness(conn,self.other,at_utc=at)
                outside=readiness(conn,self.cid,at_utc=at-60)
            self.assertEqual(result["next_campaign_id"],self.cid)
            self.assertTrue(result["dispatch_policy_matches"])
            self.assertTrue(result["cpu_admission_advisory"]["allowed"])
            self.assertFalse(result["launch_authorized"])
            self.assertIn("not_next_campaign",other["dispatch_blockers"])
            self.assertIn("outside_window",outside["dispatch_blockers"])
            self.assertEqual(conn.total_changes,before)
            self.assertEqual(status(conn)["cursor"],"")
            self.assertIsNone(preview(conn,self.cid,at_utc=at)["last_dispatch"])

    def test_readiness_preserves_durable_owner_and_unlinked_reservation(self):
        from cliplard.scheduler_readiness import preview as readiness
        with database(self.data) as conn:
            conn.execute("UPDATE scheduler_state SET state='running',token='private-token',campaign_id=?,cursor=?,revision=1",(self.cid,self.cid))
            conn.execute("INSERT INTO media_slots VALUES ('private-slot','render',10)")
            conn.commit()
            before=conn.total_changes
            result=readiness(conn,self.cid,at_utc=999999)
            self.assertEqual(result["global_media_reservations"],1)
            self.assertEqual(result["global_unlinked_media_reservations"],1)
            self.assertEqual(result["global_admission_running_count"],1)
            self.assertTrue(result["supervisor"]["requires_stopped_confirmation"])
            self.assertIn("worker_limit",result["cpu_admission_advisory"]["reasons"])
            self.assertIn("supervisor_not_ready",result["dispatch_blockers"])
            self.assertFalse(result["process_liveness_verified"])
            self.assertFalse(result["recovery_performed"])
            self.assertNotIn("private-token",str(result))
            self.assertNotIn("private-slot",str(result))
            self.assertEqual(conn.total_changes,before)
            self.assertEqual(status(conn)["state"],"running")

    def test_readiness_corrupt_schedule_and_inactive_campaign(self):
        from cliplard.scheduler_readiness import preview as readiness
        at=utc(2026,1,5,22)
        with database(self.data) as conn:
            self.save(conn)
            self.start(conn)
            conn.execute("UPDATE scheduler_campaign_schedules SET payload_json='{}'")
            set_paused(conn,self.cid,True)
            conn.commit()
            result=readiness(conn,self.cid,at_utc=at)
            self.assertEqual(result["next_campaign_id"],self.other)
            self.assertIn("schedule_unavailable",result["dispatch_blockers"])
            self.assertFalse(result["dispatch_policy_matches"])
            self.assertTrue(result["campaign_paused"])
            with self.assertRaises(ValueError):
                readiness(conn,self.cid,at_utc=True)
            with self.assertRaises(ValueError):
                readiness(conn,"f"*32,at_utc=at)

    def test_readiness_cli_does_not_initialize_or_mutate(self):
        from cliplard.__main__ import main
        from contextlib import redirect_stdout,redirect_stderr
        from io import StringIO
        import json
        missing=self.data/"absent"
        args=["scheduler-readiness",self.cid,"--at-utc",str(utc(2026,1,5,22))]
        with redirect_stdout(StringIO()),redirect_stderr(StringIO()):
            self.assertEqual(main(["--data-dir",str(missing),*args]),1)
        self.assertFalse(missing.exists())
        before=(self.data/"cliplard.sqlite3").read_bytes()
        with redirect_stdout(StringIO()) as out,redirect_stderr(StringIO()):
            self.assertEqual(main(["--data-dir",str(self.data),*args]),0)
        result=json.loads(out.getvalue())
        self.assertEqual(result["supervisor"]["state"],"stopped")
        self.assertFalse(result["resource_sample_measured"])
        self.assertFalse(result["dispatch_performed"])
        self.assertEqual((self.data/"cliplard.sqlite3").read_bytes(),before)

    def test_readiness_grouped_queue_queries_match_independent_counts(self):
        from cliplard.scheduler_readiness import preview as readiness
        at=utc(2026,1,5,22)
        with database(self.data) as conn:
            self.start(conn)
            # A reservation without a queue record remains independently counted.
            conn.execute("INSERT INTO media_slots VALUES ('fixture-slot','render',10)")
            conn.commit()
            before=conn.total_changes
            statements=[]
            conn.set_trace_callback(statements.append)
            try:
                result=readiness(conn,self.cid,at_utc=at)
            finally:
                conn.set_trace_callback(None)
            queues=result["campaign_queue_records"]
            self.assertEqual(len(queues),12)
            self.assertEqual(set(queues.values()),{0})
            self.assertEqual(result["global_admission_running_count"],1)
            # Distinguish queue group statements from global reservation counts.
            grouped=[s for s in statements if "GROUP BY state" in s or "GROUP BY w.state" in s]
            self.assertEqual(len(grouped),3)
            self.assertEqual(sum("COUNT(CASE WHEN j.state='queued'" in s for s in statements),1)
            self.assertEqual(conn.total_changes,before)
            self.assertFalse(result["launch_authorized"])
            self.assertFalse(conn.in_transaction)

    def test_readiness_mixed_state_lease_boundaries_and_global_admission(self):
        from cliplard.scheduler_readiness import preview as readiness
        from cliplard.media_slots import running_count,reservation_counts,reservation_diagnostics
        from cliplard.scheduler_config import _active
        at=utc(2026,1,5,22)
        with database(self.data) as conn:
            self.save(conn)
            self.start(conn)
            # Disposable database-only fixtures: no worker or media execution.
            entries=[
                ("ready",self.cid,"queued",at,None),
                ("delayed",self.cid,"queued",at+1,None),
                ("leased",self.cid,"running",at-10,at+1),
                ("expired",self.cid,"running",at-10,at),
                ("older",self.cid,"running",at-10,at-1),
                ("finished",self.cid,"completed",at-10,None),
                ("other",self.other,"running",at-10,at+5),
            ]
            for label,cid,state,available,lease in entries:
                conn.execute("INSERT INTO campaign_sources VALUES (?,?,?,?,?,1)",
                             (label,cid,str(self.data/label),"[]","[]"))
                conn.execute("""INSERT INTO jobs
                    (id,source_id,state,priority,created_at,available_at,attempts,max_attempts,lease_token,lease_until)
                    VALUES (?,?,?,?,?,?,?,?,?,?)""",
                    (label,label,state,50,at-20,available,int(lease is not None),3,
                     "fixture-"+label if lease is not None else None,lease))
            for slot in ("linked","unlinked"):
                conn.execute("INSERT INTO media_slots VALUES (?, 'render', ?)",(slot,at-10))
            for i,(cid,state,slot) in enumerate(((self.cid,"queued",None),(self.cid,"running","linked"),
                     (self.cid,"review_required",None),(self.cid,"completed",None),(self.other,"queued",None))):
                conn.execute("""INSERT INTO media_tasks
                    (id,campaign_id,kind,request_json,request_sha256,state,priority,created_at,slot_id)
                    VALUES (?,?,'render','{}',?,?,50,?,?)""",
                    (str(i),cid,f"{i:064x}",state,at-20,slot))
            conn.commit()
            before=conn.total_changes
            self.assertEqual(reservation_counts(conn,at),(2,2))
            self.assertEqual(running_count(conn,at),4)
            self.assertEqual(running_count(conn,at+1),3)
            # Verify statement reductions independently of SQLite planner text.
            statements=[]
            conn.set_trace_callback(statements.append)
            try:
                self.assertEqual(_active(conn,self.cid,at),2)
            finally:
                conn.set_trace_callback(None)
            self.assertEqual(sum(s.lstrip().upper().startswith("SELECT") for s in statements),1)
            self.assertEqual(_active(conn,self.cid,at+1),1)
            self.assertEqual(_active(conn,self.other,at),1)
            statements=[]
            conn.set_trace_callback(statements.append)
            try:
                self.assertEqual(reservation_diagnostics(conn,at),(2,2,1))
            finally:
                conn.set_trace_callback(None)
            self.assertEqual(sum(s.lstrip().upper().startswith("SELECT") for s in statements),1)
            self.assertEqual(reservation_diagnostics(conn,at+1),(2,1,1))
            with patch("cliplard.scheduler.automation_tick",side_effect=AssertionError("no dispatch")):
                result=readiness(conn,self.cid,at_utc=at)
            q=result["campaign_queue_records"]
            self.assertEqual(q,{"media_queued":1,"media_running":1,"media_review_required":1,
                "crop_queued":0,"crop_running":0,"long_windows_queued":0,"long_windows_running":0,
                "inspection_running_records":0,"discovery_queued_ready":1,
                "discovery_queued_delayed":1,"discovery_running_leased":1,"discovery_running_expired":2})
            self.assertEqual(result["schedule"]["active_tasks"],2)
            self.assertIn("campaign_concurrency",result["dispatch_blockers"])
            self.assertEqual(result["global_media_reservations"],2)
            self.assertEqual(result["global_unlinked_media_reservations"],1)
            self.assertEqual(result["global_admission_running_count"],4)
            self.assertFalse(result["launch_authorized"])
            self.assertEqual(conn.total_changes,before)
            self.assertFalse(conn.in_transaction)

    def test_reservation_diagnostics_empty_slots_preserve_discovery_leases(self):
        from cliplard.media_slots import reservation_diagnostics,reservation_counts
        at=utc(2026,1,5,22)
        with database(self.data) as conn:
            self.assertEqual(reservation_diagnostics(conn,at),(0,0,0))
            conn.execute("INSERT INTO campaign_sources VALUES (?,?,?,?,?,1)",
                         ("source",self.cid,str(self.data/"fixture"),"[]","[]"))
            conn.execute("""INSERT INTO jobs
                (id,source_id,state,priority,created_at,available_at,attempts,max_attempts,lease_token,lease_until)
                VALUES ('job','source','running',50,?,?,1,3,'fixture',?)""",(at-20,at-10,at+1))
            conn.commit()
            before=conn.total_changes
            self.assertEqual(reservation_diagnostics(conn,at),(0,1,0))
            self.assertEqual(reservation_diagnostics(conn,at)[:2],reservation_counts(conn,at))
            self.assertEqual(reservation_diagnostics(conn,at+1),(0,0,0))
            self.assertEqual(conn.total_changes,before)
            self.assertFalse(conn.in_transaction)
