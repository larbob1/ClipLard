import tempfile
from pathlib import Path
import unittest
from unittest.mock import patch

from cliplard.migrations import SCHEMA_VERSION
from cliplard.campaigns import create_campaign,update_campaign,set_paused
from cliplard.scheduler import status,control,tick
from cliplard.storage import database
from cliplard.resources import Resources,GIB


class SchedulerTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.data=Path(tmp.name).resolve()
        self.sample=lambda destination:Resources(30*GIB,8*GIB,10)
        with database(self.data) as conn:
            self.ids=[]
            for name in ("One","Two","Three"):
                cid=create_campaign(conn,name).id
                update_campaign(conn,cid,automation_mode="semi_automatic")
                set_paused(conn,cid,False)
                self.ids.append(cid)
            self.ids.sort()
            create_campaign(conn,"Manual")
            paused=create_campaign(conn,"Paused").id
            update_campaign(conn,paused,automation_mode="autonomous")

    def change(self,conn,action):
        return control(conn,action,expected_revision=status(conn)["revision"],confirmed=True)

    def test_default_stopped_and_explicit_start(self):
        with database(self.data) as conn:
            self.assertEqual(status(conn)["state"],"stopped")
            with patch("cliplard.scheduler.automation_tick") as dispatch:
                self.assertEqual(tick(conn,self.sample)["outcome"],"inactive")
                dispatch.assert_not_called()
            with self.assertRaises(ValueError):
                control(conn,"start",expected_revision=0)
            self.assertEqual(self.change(conn,"start")["state"],"ready")
            with self.assertRaises(ValueError):
                control(conn,"stop",expected_revision=0,confirmed=True)
            self.assertEqual(self.change(conn,"stop")["state"],"stopped")

    def test_round_robin_persists_across_connections(self):
        with database(self.data) as conn:
            self.change(conn,"start")
        seen=[]
        for _ in range(5):
            with database(self.data) as conn:
                with patch("cliplard.scheduler.automation_tick",return_value={"worker":{"state":"not_requested"}}) as dispatch:
                    result=tick(conn,self.sample)
                    seen.append(result["campaign_id"])
                    self.assertEqual(result["scheduler"]["state"],"ready")
                    dispatch.assert_called_once()
                    self.assertNotIn("work",dispatch.call_args.kwargs)
        self.assertEqual(seen,self.ids+self.ids[:2])

    def test_no_campaign_and_real_queue_only_tick(self):
        with database(self.data) as conn:
            self.change(conn,"start")
            result=tick(conn,self.sample)
            self.assertEqual(result["result"]["worker"]["state"],"not_requested")
            self.assertFalse(result["result"]["progress"]["publishing_enabled"])
            for cid in self.ids:
                set_paused(conn,cid,True)
            conn.commit()
            self.assertEqual(tick(conn,self.sample)["outcome"],"no_campaign")
            self.assertEqual(status(conn)["state"],"ready")

    def test_concurrent_tick_is_excluded(self):
        with database(self.data) as conn:
            self.change(conn,"start")
            def dispatch(*args,**kwargs):
                with database(self.data) as other:
                    self.assertEqual(status(other)["state"],"running")
                    self.assertEqual(tick(other,self.sample)["outcome"],"inactive")
                return {}
            with patch("cliplard.scheduler.automation_tick",side_effect=dispatch) as worker:
                tick(conn,self.sample)
                worker.assert_called_once()

    def test_stop_during_dispatch_persists(self):
        with database(self.data) as conn:
            self.change(conn,"start")
            def dispatch(*args,**kwargs):
                with database(self.data) as other:
                    self.assertEqual(self.change(other,"stop")["state"],"stopping")
                    self.assertEqual(tick(other,self.sample)["outcome"],"inactive")
                return {}
            with patch("cliplard.scheduler.automation_tick",side_effect=dispatch):
                result=tick(conn,self.sample)
            self.assertEqual(result["scheduler"]["state"],"stopped")
        with database(self.data) as conn:
            self.assertEqual(tick(conn,self.sample)["outcome"],"inactive")

    def test_interruption_requires_explicit_recovery(self):
        with database(self.data) as conn:
            self.change(conn,"start")
            with patch("cliplard.scheduler.automation_tick",side_effect=KeyboardInterrupt):
                with self.assertRaises(KeyboardInterrupt):
                    tick(conn,self.sample)
        with database(self.data) as conn:
            self.assertEqual(status(conn)["state"],"interrupted")
            self.assertEqual(tick(conn,self.sample)["outcome"],"inactive")
            with self.assertRaises(ValueError):
                self.change(conn,"start")
            with self.assertRaises(ValueError):
                control(conn,"recover",expected_revision=status(conn)["revision"])
            self.assertEqual(self.change(conn,"recover")["state"],"stopped")

    def test_abandoned_owner_does_not_expire_or_clear_downstream_slots(self):
        with database(self.data) as conn:
            conn.execute("UPDATE scheduler_state SET state='running',token='fixture',campaign_id=?,cursor=?,revision=1",(self.ids[0],self.ids[0]))
            conn.execute("INSERT INTO media_slots VALUES ('retained','render',10)")
        with database(self.data) as conn:
            self.assertEqual(tick(conn,self.sample,clock=lambda:999999)["outcome"],"inactive")
            self.change(conn,"recover")
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM media_slots").fetchone()[0],1)
            self.assertEqual(status(conn)["cursor"],self.ids[0])

    def test_schema27_upgrade_defaults_stopped(self):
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
            conn.execute("DROP TABLE mock_accounts")
            conn.execute("DROP TABLE activity_events")
            conn.execute("DROP TABLE scheduler_campaign_schedules")
            conn.execute("DROP TABLE scheduler_state")
            conn.execute("DROP TABLE IF EXISTS synthetic_learning_revisions")
            conn.execute("PRAGMA user_version=27")
        with database(self.data) as conn:
            self.assertEqual(conn.execute("PRAGMA user_version").fetchone()[0],SCHEMA_VERSION)
            self.assertEqual(status(conn)["state"],"stopped")
            self.assertEqual(status(conn)["revision"],0)

    def test_shared_next_campaign_lookup_and_readiness_agree_at_wraparound(self):
        from cliplard.scheduler import next_campaign
        from cliplard.scheduler_readiness import preview
        with database(self.data) as conn:
            self.change(conn,"start")
            for cursor,expected in (("",self.ids[0]),(self.ids[0],self.ids[1]),
                                     (self.ids[-1],self.ids[0])):
                conn.execute("UPDATE scheduler_state SET cursor=? WHERE id=1",(cursor,))
                conn.commit()
                statements=[]
                before=conn.total_changes
                conn.set_trace_callback(statements.append)
                try:
                    self.assertEqual(next_campaign(conn,cursor),expected)
                finally:
                    conn.set_trace_callback(None)
                self.assertEqual(sum(s.lstrip().upper().startswith("SELECT") for s in statements),1)
                report=preview(conn,self.ids[0],at_utc=20)
                self.assertEqual(report["next_campaign_id"],expected)
                self.assertEqual(conn.total_changes,before)
                self.assertFalse(report["dispatch_performed"])
                with patch("cliplard.scheduler.automation_tick",return_value={}) as dispatch:
                    self.assertEqual(tick(conn,self.sample,clock=lambda:20)["campaign_id"],expected)
                    dispatch.assert_called_once()
            for cid in self.ids:
                set_paused(conn,cid,True)
            conn.commit()
            self.assertIsNone(next_campaign(conn,""))
            self.assertIsNone(preview(conn,self.ids[0],at_utc=20)["next_campaign_id"])
            self.assertEqual(tick(conn,self.sample,clock=lambda:20)["outcome"],"no_campaign")
            self.assertFalse(conn.in_transaction)
