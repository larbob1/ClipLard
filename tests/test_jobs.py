from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from cliplard.campaigns import create_campaign, update_campaign, set_paused
from cliplard.campaign_discovery import add_source, enable_source
from cliplard.jobs import (enqueue_due, claim, finish, recover_expired, get_job,
                          list_jobs, cancel, execute_claimed, renew)
from cliplard.storage import database


class JobsTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.data = self.root / "db"
        with database(self.data) as conn:
            self.campaign = create_campaign(conn, "Queue")
            update_campaign(conn, self.campaign.id, automation_mode="semi_automatic", discovery_interval_minutes=5)
            set_paused(conn, self.campaign.id, False)
            self.source = self.add(conn, "media")

    def add(self, conn, name):
        folder = self.root / name
        folder.mkdir()
        (folder / "clip.mp4").touch()
        source = add_source(conn, self.campaign.id, folder)
        enable_source(conn, source.id, True)
        return source

    def test_dedup_and_restart(self):
        with database(self.data) as conn:
            ids = enqueue_due(conn, 1000)
            self.assertEqual(len(ids), 1)
            self.assertEqual(enqueue_due(conn, 1001), [])
        with database(self.data) as conn:
            job = claim(conn, 1002)
            self.assertEqual(job["id"], ids[0])
            self.assertIsNone(claim(conn, 1003))
            self.assertNotIn("lease_token", list_jobs(conn)[0])

    def test_priority_order(self):
        with database(self.data) as conn:
            low = enqueue_due(conn, 1000, priority=10)[0]
            self.add(conn, "higher")
            high = enqueue_due(conn, 1001, priority=90)[0]
            first=claim(conn, 1001)
            self.assertEqual(first["id"], high)
            self.assertIsNone(claim(conn, 1001))
            finish(conn,high,first["lease_token"],True,1001)
            self.assertEqual(claim(conn, 1001)["id"], low)

    def test_retry_limits(self):
        with database(self.data) as conn:
            job_id = enqueue_due(conn, 1000, max_attempts=2)[0]
            job = claim(conn, 1000)
            self.assertEqual(finish(conn, job_id, job["lease_token"], False, 1001), "queued")
            self.assertIsNone(claim(conn, 1030))
            job = claim(conn, 1031)
            self.assertEqual(job["attempts"], 2)
            self.assertEqual(finish(conn, job_id, job["lease_token"], False, 1032), "failed")
            self.assertEqual(enqueue_due(conn, 1033), [])
            self.assertEqual(len(enqueue_due(conn, 1332)), 1)

    def test_expired_worker_cannot_finish(self):
        with database(self.data) as conn:
            job_id = enqueue_due(conn, 1000)[0]
            old = claim(conn, 1000, lease_seconds=10)
        with database(self.data) as conn:
            self.assertEqual(recover_expired(conn, 1010), 1)
            new = claim(conn, 1010)
            self.assertNotEqual(old["lease_token"], new["lease_token"])
            with self.assertRaises(ValueError):
                finish(conn, job_id, old["lease_token"], True, 1011)
            self.assertEqual(finish(conn, job_id, new["lease_token"], True, 1011), "completed")

    def test_final_expiry_is_terminal(self):
        with database(self.data) as conn:
            job_id = enqueue_due(conn, 1000, max_attempts=1)[0]
            claim(conn, 1000, lease_seconds=5)
            recover_expired(conn, 1005)
            self.assertEqual(get_job(conn, job_id)["state"], "failed")

    def test_paused_or_disabled_not_claimed(self):
        with database(self.data) as conn:
            enqueue_due(conn, 1000)
            set_paused(conn, self.campaign.id, True)
            self.assertIsNone(claim(conn, 1001))
            set_paused(conn, self.campaign.id, False)
            enable_source(conn, self.source.id, False)
            self.assertIsNone(claim(conn, 1001))

    def test_cancel_queued(self):
        with database(self.data) as conn:
            job_id = enqueue_due(conn, 1000)[0]
            cancel(conn, job_id)
            self.assertIsNone(claim(conn, 1001))
            self.assertEqual(get_job(conn, job_id)["state"], "cancelled")

    def test_execute_local_scan(self):
        with patch("cliplard.jobs.time.time", return_value=1000):
            with database(self.data) as conn:
                job_id = enqueue_due(conn)[0]
                job = claim(conn)
            with database(self.data) as conn:
                result = execute_claimed(conn, job_id, job["lease_token"])
                self.assertEqual(result["state"], "completed")
                self.assertEqual(result["run"]["matched"], 1)
                self.assertEqual(conn.execute("SELECT rights_status FROM source_videos").fetchone()[0], "unverified")
                self.assertEqual(enqueue_due(conn), [])

    def test_policy_change_after_claim(self):
        with patch("cliplard.jobs.time.time", return_value=1000):
            with database(self.data) as conn:
                job_id = enqueue_due(conn)[0]
                job = claim(conn)
                set_paused(conn, self.campaign.id, True)
            with database(self.data) as conn:
                self.assertTrue(execute_claimed(conn, job_id, job["lease_token"])["blocked"])
                self.assertEqual(get_job(conn, job_id)["attempts"], 0)
                self.assertEqual(conn.execute("SELECT COUNT(*) FROM source_videos").fetchone()[0], 0)

    def test_renewal_and_stale_lease(self):
        with database(self.data) as conn:
            job_id = enqueue_due(conn, 1000)[0]
            job = claim(conn, 1000, lease_seconds=10)
            self.assertEqual(renew(conn, job_id, job["lease_token"], 1005, lease_seconds=30), 1035)
            self.assertEqual(recover_expired(conn, 1010), 0)
            with self.assertRaises(ValueError):
                renew(conn, job_id, job["lease_token"], 1035)

    def test_walker_runs_without_writer_transaction(self):
        with patch("cliplard.jobs.time.time", return_value=1000):
            with database(self.data) as conn:
                job_id = enqueue_due(conn)[0]
                job = claim(conn)
            with database(self.data) as conn:
                def walk(root, *, on_progress):
                    self.assertFalse(conn.in_transaction)
                    with database(self.data) as other:
                        other.execute("UPDATE campaigns SET topic='changed' WHERE id=?", (self.campaign.id,))
                    yield root / "clip.mp4"
                    self.assertFalse(conn.in_transaction)
                    on_progress()
                with patch("cliplard.jobs.discover_local", side_effect=walk):
                    result = execute_claimed(conn, job_id, job["lease_token"], batch_size=1)
                self.assertEqual(result["state"], "completed")
                self.assertEqual(result["run"]["matched"], 1)

    def test_partial_batch_survives_failure_and_retry_deduplicates(self):
        with patch("cliplard.jobs.time.time", return_value=1000):
            with database(self.data) as conn:
                job_id = enqueue_due(conn)[0]
                job = claim(conn)
            with database(self.data) as conn:
                def walk(root, *, on_progress):
                    yield root / "clip.mp4"
                    raise OSError("synthetic scan failure")
                with patch("cliplard.jobs.discover_local", side_effect=walk):
                    result = execute_claimed(conn, job_id, job["lease_token"], batch_size=1)
                self.assertEqual(result["state"], "queued")
                self.assertEqual(result["run"]["outcome"], "failed")
                self.assertEqual(result["run"]["matched"], 1)
                self.assertEqual(conn.execute("SELECT COUNT(*) FROM campaign_candidates").fetchone()[0], 1)
        with patch("cliplard.jobs.time.time", return_value=1030):
            with database(self.data) as conn:
                job = claim(conn)
            with database(self.data) as conn:
                self.assertEqual(execute_claimed(conn, job_id, job["lease_token"])["state"], "completed")
                self.assertEqual(conn.execute("SELECT COUNT(*) FROM campaign_candidates").fetchone()[0], 1)

    def test_pause_between_batches(self):
        with patch("cliplard.jobs.time.time", return_value=1000):
            with database(self.data) as conn:
                job_id = enqueue_due(conn)[0]
                job = claim(conn)
            with database(self.data) as conn:
                def walk(root, *, on_progress):
                    yield root / "clip.mp4"
                    with database(self.data) as other:
                        set_paused(other, self.campaign.id, True)
                    yield root / "clip.mp4"
                with patch("cliplard.jobs.discover_local", side_effect=walk):
                    result = execute_claimed(conn, job_id, job["lease_token"], batch_size=1)
                self.assertTrue(result["blocked"])
                self.assertEqual(get_job(conn, job_id)["state"], "queued")
                self.assertEqual(conn.execute("SELECT COUNT(*) FROM campaign_candidates").fetchone()[0], 1)

    def test_direct_scan_cannot_overlap_queue(self):
        from cliplard.campaign_discovery import scan_source
        with database(self.data) as conn:
            enqueue_due(conn, 1000)
            with self.assertRaises(ValueError):
                scan_source(conn, self.source.id, 1000)
            self.assertIsNone(scan_source(conn, self.source.id, 1000, scheduled=True))

    def test_worker_limit_across_connections(self):
        from cliplard.settings import write_setting
        with database(self.data) as conn:
            self.add(conn,"second")
            enqueue_due(conn,1000)
            first=claim(conn,1000)
        with database(self.data) as conn:
            self.assertIsNone(claim(conn,1001))
            write_setting(conn,"max_local_jobs",2)
        with database(self.data) as conn:
            second=claim(conn,1001)
            self.assertNotEqual(first["id"],second["id"])

    def test_resource_denial_does_not_consume_attempt(self):
        from cliplard.resources import Resources,GIB
        with database(self.data) as conn:
            job_id=enqueue_due(conn,1000)[0]
            self.assertIsNone(claim(conn,1000,resources=Resources(GIB,8*GIB,10)))
            self.assertEqual(get_job(conn,job_id)["attempts"],0)
            self.assertIsNotNone(claim(conn,1000,resources=Resources(30*GIB,8*GIB,10)))

    def test_gaming_and_idle_modes(self):
        from cliplard.settings import write_setting
        from cliplard.resources import Resources,GIB
        with database(self.data) as conn:
            enqueue_due(conn,1000)
            write_setting(conn,"resource_mode","gaming")
            self.assertIsNone(claim(conn,1000))
            write_setting(conn,"resource_mode","idle_only")
            self.assertIsNone(claim(conn,1000))
            self.assertIsNone(claim(conn,1000,resources=Resources(30*GIB,8*GIB,10,idle=False)))
            self.assertIsNotNone(claim(conn,1000,resources=Resources(30*GIB,8*GIB,10,idle=True)))

    def test_enqueue_selection_batches_checks_and_preserves_cooldowns(self):
        from cliplard.campaign_discovery import due_sources, enqueueable_sources
        now=1000
        with database(self.data) as conn:
            sources={name:self.add(conn,name).id for name in
                     ("ready","delayed","running","expired","recent-fail","boundary-fail",
                      "recent-run","boundary-run","disabled","cancelled")}
            for label,state,available,lease in (
                    ("delayed","queued",now+10,None),("running","running",now-10,now+1),
                    ("expired","running",now-10,now),("recent-fail","failed",now-299,None),
                    ("boundary-fail","failed",now-300,None),("cancelled","cancelled",now-1,None)):
                conn.execute("""INSERT INTO jobs
                    (id,source_id,state,priority,created_at,available_at,attempts,max_attempts,lease_token,lease_until)
                    VALUES (?,?,?,20,?,?,1,2,?,?)""",
                    (label,sources[label],state,now-400,available,
                     "fixture-"+label if lease is not None else None,lease))
            for label,started in (("recent-run",now-299),("boundary-run",now-300)):
                conn.execute("INSERT INTO discovery_runs VALUES (?,?,?,'completed',0)",
                             (label,sources[label],started))
            enable_source(conn,sources["disabled"],False)
            other=create_campaign(conn,"Paused").id
            update_campaign(conn,other,automation_mode="semi_automatic")
            conn.execute("INSERT INTO campaign_sources VALUES ('paused-source',?,?, '[]','[]',1)",
                         (other,str(self.root/"paused")))
            conn.commit()
            with self.assertRaises(ValueError):
                enqueueable_sources(conn,now)
            due=due_sources(conn,now)
            self.assertIn(sources["delayed"],due)
            self.assertIn(sources["recent-fail"],due)
            self.assertNotIn(sources["recent-run"],due)
            expected=sorted([self.source.id]+[sources[k] for k in
                            ("ready","boundary-fail","boundary-run","cancelled")])
            statements=[]
            conn.set_trace_callback(statements.append)
            try:
                ids=enqueue_due(conn,now,priority=90,max_attempts=5)
            finally:
                conn.set_trace_callback(None)
            self.assertEqual(sum(s.lstrip().upper().startswith("SELECT") for s in statements),1)
            self.assertEqual([get_job(conn,i)["source_id"] for i in ids],expected)
            self.assertTrue(all(get_job(conn,i)["priority"]==90 and
                                get_job(conn,i)["max_attempts"]==5 for i in ids))
            self.assertEqual(enqueue_due(conn,now),[])
            self.assertEqual(get_job(conn,"delayed")["priority"],20)
            self.assertEqual(get_job(conn,"expired")["state"],"running")
            self.assertEqual(get_job(conn,"expired")["lease_until"],now)
            self.assertEqual(get_job(conn,"recent-fail")["state"],"failed")
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM source_videos").fetchone()[0],0)
