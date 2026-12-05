import sqlite3
import unittest

from cliplard.status import dashboard_status


class StatusTests(unittest.TestCase):
    def setUp(self):
        self.conn = sqlite3.connect(":memory:")
        self.addCleanup(self.conn.close)
        self.conn.execute("CREATE TABLE source_videos (rights_status TEXT NOT NULL)")

    def test_empty_status_is_not_fake_pipeline_data(self):
        result = dashboard_status(self.conn)
        self.assertEqual(result["schema_version"], 1)
        self.assertEqual(result["source_videos"], 0)
        self.assertIsNone(result["generated_clips"])
        self.assertIsNone(result["queued_jobs"])
        self.assertIsNone(result["published_posts"])
        self.assertFalse(result["publishing_enabled"])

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
