from pathlib import Path
import tempfile
import unittest

from cliplard.campaigns import create_campaign, update_campaign, set_paused
from cliplard.campaign_discovery import (add_source, enable_source, list_sources,
                                        due_sources, scan_source, history)
from cliplard.storage import database
from cliplard.migrations import SCHEMA_VERSION


class CampaignDiscoveryTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.media = self.root / "media"
        self.media.mkdir()
        (self.media / "Interview.MP4").touch()
        (self.media / "Interview draft.mp4").touch()
        (self.media / "other.mp4").touch()
        self.data = self.root / "data"

    def prepare(self, conn):
        campaign = create_campaign(conn, "Test")
        source = add_source(conn, campaign.id, self.media, ["interview"], ["draft"])
        return campaign, source

    def test_disabled_defaults_and_independence(self):
        with database(self.data) as conn:
            campaign, source = self.prepare(conn)
            second = create_campaign(conn, "Other")
            self.assertFalse(source.enabled)
            self.assertEqual(list_sources(conn, second.id), [])
            self.assertEqual(due_sources(conn, 1000), [])
            with self.assertRaises(ValueError):
                scan_source(conn, source.id, 1000)

    def test_filters_and_deduplication(self):
        with database(self.data) as conn:
            campaign, source = self.prepare(conn)
            enable_source(conn, source.id, True)
            set_paused(conn, campaign.id, False)
            self.assertEqual(scan_source(conn, source.id, 1000)["matched"], 1)
            self.assertEqual(scan_source(conn, source.id, 1010)["matched"], 1)
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM campaign_candidates").fetchone()[0], 1)
            self.assertEqual(conn.execute("SELECT rights_status FROM source_videos").fetchone()[0], "unverified")
        with database(self.data) as conn:
            self.assertEqual(len(history(conn, source.id)), 2)

    def test_due_schedule_and_pause(self):
        with database(self.data) as conn:
            campaign, source = self.prepare(conn)
            enable_source(conn, source.id, True)
            set_paused(conn, campaign.id, False)
            self.assertEqual(due_sources(conn, 1000), [])  # manual
            update_campaign(conn, campaign.id, automation_mode="semi_automatic", discovery_interval_minutes=5)
            self.assertEqual(due_sources(conn, 1000), [])  # paused on mode change
            set_paused(conn, campaign.id, False)
            self.assertEqual(due_sources(conn, 1000), [source.id])
            scan_source(conn, source.id, 1000, scheduled=True)
            self.assertEqual(due_sources(conn, 1299), [])
            self.assertIsNone(scan_source(conn, source.id, 1299, scheduled=True))
            self.assertEqual(due_sources(conn, 1300), [source.id])
            enable_source(conn, source.id, False)
            self.assertEqual(due_sources(conn, 1300), [])

    def test_missing_folder_records_failure(self):
        with database(self.data) as conn:
            campaign, source = self.prepare(conn)
            enable_source(conn, source.id, True)
            set_paused(conn, campaign.id, False)
            self.media.rename(self.root / "moved")
            result = scan_source(conn, source.id, 1000)
            self.assertEqual(result["outcome"], "failed")
            self.assertEqual(result["matched"], 0)
            self.assertEqual(history(conn, source.id)[0], result)

    def test_invalid_filters(self):
        with database(self.data) as conn:
            campaign = create_campaign(conn, "Test")
            with self.assertRaises(ValueError):
                add_source(conn, campaign.id, self.media, [" "])
            self.assertEqual(list_sources(conn, campaign.id), [])

    def test_v3_upgrade(self):
        with database(self.data) as conn:
            campaign = create_campaign(conn, "Keep")
            for table in ("local_write_recovery","long_window_execution_observations","advisory_caption_generation","advisory_caption_revisions","advisory_edit_drafts","advisory_clip_lineage", "long_window_attempt_evidence", "synthetic_daily_metrics", "translation_revisions", "metadata_revisions", "mock_publication_attempts", "mock_publication_slots", "publication_drafts", "mock_accounts", "activity_events", "scheduler_campaign_schedules", "scheduler_state", "branding_templates", "export_caption_revisions", "caption_revisions", "timeline_revisions", "crop_generation_policies", "crop_generation_tasks", "transcription_cache", "transcription_cache_stats", "campaign_model_preferences", "local_models", "long_transcription_windows", "long_transcription_runs", "inspection_runs", "highlight_deferrals", "transcription_runs", "transcription_policies", "render_runs", "render_policies", "highlight_runs", "workflow_policies", "media_tasks", "crop_plans", "media_slots", "rendered_clips", "clip_candidates", "transcripts", "local_permissions", "campaign_external_candidates", "external_metadata", "jobs", "campaign_candidates", "discovery_runs", "campaign_sources"):
                conn.execute(f"DROP TABLE {table}")
            conn.execute("DROP TABLE IF EXISTS media_runtime_attempts")
            conn.execute("DROP TABLE IF EXISTS synthetic_learning_revisions")
            conn.execute("PRAGMA user_version=3")
        with database(self.data) as conn:
            self.assertEqual(conn.execute("PRAGMA user_version").fetchone()[0], SCHEMA_VERSION)
            self.assertEqual(list_sources(conn, campaign.id), [])
