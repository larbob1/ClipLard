import contextlib
import io
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch

from cliplard.__main__ import main
from cliplard.database_retention import report, CHECKS
from cliplard.campaigns import create_campaign
from cliplard.storage import database


class DatabaseRetentionTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)
        self.data=self.root/"db"
        self.path=self.data/"cliplard.sqlite3"

    def counts(self,result):
        return {row["group"]:row for row in result["groups"]}

    def test_empty_and_read_only(self):
        with database(self.data):
            pass
        before=self.path.read_bytes()
        with patch("cliplard.storage.migrate",side_effect=AssertionError("no migration")):
            result=report(self.data,before=100)
        self.assertEqual(result["status"],"complete")
        self.assertEqual(len(result["groups"]),len(CHECKS))
        self.assertTrue(all(g["matches_at_least"]==0 and g["count_exact"] for g in result["groups"]))
        self.assertFalse(result["safe_to_delete_verified"])
        self.assertEqual(self.path.read_bytes(),before)

    def test_age_boundary_and_unlinked_records(self):
        with database(self.data) as conn:
            cid=create_campaign(conn,"PRIVATE_CAMPAIGN").id
            conn.executemany("INSERT INTO source_videos VALUES (?,1,1,'unverified')",
                             [("PRIVATE_LINKED",),("PRIVATE_UNLINKED",)])
            conn.execute("INSERT INTO campaign_candidates VALUES (?,?)",(cid,"PRIVATE_LINKED"))
            for key,last in (("old_linked",99),("old_unlinked",99),("boundary",100)):
                conn.execute("INSERT INTO external_metadata VALUES ('youtube',?,'PRIVATE_CREATOR','private title','',NULL,0,?)",(key,last))
            conn.execute("INSERT INTO campaign_external_candidates VALUES (?,'youtube','old_linked')",(cid,))
        result=report(self.data,before=100)
        groups=self.counts(result)
        self.assertEqual(groups["old_external_metadata"]["matches_at_least"],2)
        self.assertEqual(groups["old_unlinked_external_metadata"]["matches_at_least"],1)
        self.assertEqual(groups["unlinked_source_records"]["matches_at_least"],1)
        self.assertFalse(result["counts_additive"])
        self.assertNotIn("PRIVATE",json.dumps(result))
        self.assertNotIn("old_linked",json.dumps(result))

    def test_worker_slots_and_terminal_tasks_are_review_only(self):
        with database(self.data) as conn:
            cid=create_campaign(conn,"fixture").id
            conn.executemany("INSERT INTO media_slots VALUES (?,'transcribe',10)",[("linked",),("unlinked",)])
            for key,state,slot in (("running","running","linked"),("done","completed",None),
                                   ("review","review_required",None),("queued","queued",None)):
                conn.execute("""INSERT INTO media_tasks
                    (id,campaign_id,kind,request_json,request_sha256,state,priority,attempts,created_at,slot_id)
                    VALUES (?,?,'transcribe','{}',?,?,50,1,10,?)""",
                    (key,cid,(str(len(key))+key).ljust(64,"a"),state,slot))
        result=report(self.data,before=100)
        groups=self.counts(result)
        self.assertEqual(groups["old_slots_without_task_links"]["matches_at_least"],1)
        self.assertEqual(groups["old_terminal_media_tasks"]["matches_at_least"],1)
        self.assertIn("unlinked_slots_may_be_active_synchronous_workers",result["limitations"])
        self.assertFalse(result["recovery_performed"])
        with database(self.data) as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM media_slots").fetchone()[0],2)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM media_tasks").fetchone()[0],4)

    def test_capped_counts_not_reported_exact(self):
        with database(self.data) as conn:
            conn.executemany("INSERT INTO source_videos VALUES (?,1,1,'unverified')",[(str(i),) for i in range(4)])
        with patch("cliplard.database_retention.MAX_MATCHES",3):
            group=self.counts(report(self.data,before=100))["unlinked_source_records"]
        self.assertEqual(group["matches_at_least"],3)
        self.assertFalse(group["count_exact"])

    def test_missing_incompatible_invalid_and_budget(self):
        self.assertEqual(report(self.data,before=0)["status"],"missing")
        self.assertFalse(self.data.exists())
        self.data.mkdir()
        with contextlib.closing(sqlite3.connect(self.path)) as conn:
            conn.execute("PRAGMA user_version=1")
        self.assertEqual(report(self.data,before=0)["status"],"incompatible")
        with database(self.data):
            pass
        for value in (True,-1,4102444801,"100"):
            with self.assertRaises(ValueError):
                report(self.data,before=value)
        with patch("cliplard.database_retention.MAX_SECONDS",0):
            result=report(self.data,before=100)
        self.assertEqual(result["status"],"incomplete")
        self.assertEqual(result["reason"],"check_budget_exceeded")

    def test_cli_no_activity_record(self):
        with database(self.data):
            pass
        with contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(main(["--data-dir",str(self.data),"database-retention-preview","--before-utc","100"]),0)
            self.assertEqual(json.loads(out.getvalue())["status"],"complete")
        with database(self.data) as conn:
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM activity_events").fetchone()[0],0)
