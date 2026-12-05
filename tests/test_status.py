import sqlite3
import unittest

from cliplard.status import dashboard_status


class StatusTests(unittest.TestCase):
    def setUp(self):
        self.conn = sqlite3.connect(":memory:")
        self.addCleanup(self.conn.close)
        self.conn.execute("CREATE TABLE source_videos (rights_status TEXT NOT NULL)")
        self.conn.execute("CREATE TABLE jobs (state TEXT NOT NULL, lease_token TEXT)")

    def test_empty_status_is_not_fake_pipeline_data(self):
        result = dashboard_status(self.conn)
        self.assertEqual(result["schema_version"], 2)
        self.assertEqual(result["source_videos"], 0)
        self.assertIsNone(result["generated_clips"])
        self.assertIsNone(result["published_posts"])
        self.assertFalse(result["publishing_enabled"])
        for state in ("queued", "running", "completed", "failed", "cancelled"):
            self.assertEqual(result[f"{state}_jobs"], 0)

    def test_counts_and_privacy(self):
        self.conn.executemany("INSERT INTO source_videos VALUES (?)", [
            ("unverified",), ("unverified",), ("approved",), ("revoked",),
        ])
        result = dashboard_status(self.conn)
        self.assertEqual(result["source_videos"], 4)
        self.assertEqual(result["unverified_sources"], 2)
        self.assertEqual(result["approved_sources"], 1)
        self.assertEqual(result["revoked_sources"], 1)
        self.assertNotIn("path", result)

    def test_real_job_counts_without_lease_tokens(self):
        self.conn.executemany("INSERT INTO jobs VALUES (?, ?)", [
            ("queued", None), ("queued", None), ("running", "private-token"),
            ("completed", None), ("failed", None), ("cancelled", None),
        ])
        result = dashboard_status(self.conn)
        self.assertEqual([result[f"{s}_jobs"] for s in
                          ("queued", "running", "completed", "failed", "cancelled")],
                         [2, 1, 1, 1, 1])
        self.assertNotIn("private-token", str(result))
