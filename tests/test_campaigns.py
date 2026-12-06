import contextlib
import io
import json
from pathlib import Path
import sqlite3
import tempfile
import unittest

from cliplard.__main__ import main
from cliplard.campaigns import (create_campaign, get_campaign, list_campaigns,
                                update_campaign, duplicate_campaign, set_paused)
from cliplard.storage import database
from cliplard.migrations import SCHEMA_VERSION
from cliplard.settings import write_setting, read_settings


class CampaignTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)

    def test_safe_defaults_and_persistence(self):
        with database(self.root) as conn:
            campaign = create_campaign(conn, "Podcasts", "Interviews")
            self.assertTrue(campaign.paused)
            self.assertEqual(campaign.automation_mode, "manual")
        with database(self.root) as conn:
            self.assertEqual(list_campaigns(conn), [campaign])

    def test_independent_settings(self):
        with database(self.root) as conn:
            first = create_campaign(conn, "First")
            second = create_campaign(conn, "Second")
            updated = update_campaign(conn, first.id, daily_post_limit=3, discovery_interval_minutes=15)
            self.assertEqual(updated.daily_post_limit, 3)
            self.assertEqual(get_campaign(conn, second.id), second)

    def test_mode_change_pauses_and_resume_is_explicit(self):
        with database(self.root) as conn:
            campaign = create_campaign(conn, "Demo")
            self.assertFalse(set_paused(conn, campaign.id, False).paused)
            self.assertTrue(update_campaign(conn, campaign.id, automation_mode="autonomous").paused)
            self.assertFalse(set_paused(conn, campaign.id, False).paused)
            self.assertTrue(set_paused(conn, campaign.id, True).paused)

    def test_duplicate_resets_mode_and_pause(self):
        with database(self.root) as conn:
            original = create_campaign(conn, "Original", "Topic")
            update_campaign(conn, original.id, automation_mode="autonomous", daily_post_limit=4)
            set_paused(conn, original.id, False)
            copy = duplicate_campaign(conn, original.id, "Copy")
            self.assertNotEqual(copy.id, original.id)
            self.assertTrue(copy.paused)
            self.assertEqual(copy.automation_mode, "manual")
            self.assertEqual(copy.daily_post_limit, 4)
            self.assertEqual(copy.topic, "Topic")

    def test_invalid_edits_do_not_change_data(self):
        with database(self.root) as conn:
            campaign = create_campaign(conn, "Valid")
            for change in ({"name": " "}, {"daily_post_limit": 0}, {"daily_post_limit": True},
                           {"automation_mode": "bad"}, {"discovery_interval_minutes": 1},
                           {"paused": False}, {"publishing_enabled": True}):
                with self.assertRaises(ValueError):
                    update_campaign(conn, campaign.id, **change)
            self.assertEqual(get_campaign(conn, campaign.id), campaign)
            with self.assertRaises(ValueError):
                get_campaign(conn, "missing")

    def test_v2_upgrade_preserves_settings(self):
        with database(self.root) as conn:
            write_setting(conn, "gpu_busy_percent", 55)
            for table in ("local_write_recovery","long_window_execution_observations","advisory_caption_generation","advisory_caption_revisions","advisory_edit_drafts","advisory_clip_lineage", "long_window_attempt_evidence", "synthetic_daily_metrics", "translation_revisions", "metadata_revisions", "mock_publication_attempts", "mock_publication_slots", "publication_drafts", "mock_accounts", "activity_events", "scheduler_campaign_schedules", "scheduler_state", "branding_templates", "export_caption_revisions", "caption_revisions", "timeline_revisions", "crop_generation_policies", "crop_generation_tasks", "transcription_cache", "transcription_cache_stats", "campaign_model_preferences", "local_models", "long_transcription_windows", "long_transcription_runs", "inspection_runs", "highlight_deferrals", "transcription_runs", "transcription_policies", "render_runs", "render_policies", "highlight_runs", "workflow_policies", "media_tasks", "crop_plans", "media_slots", "rendered_clips", "clip_candidates", "transcripts", "local_permissions", "campaign_external_candidates", "external_metadata", "jobs", "campaign_candidates", "discovery_runs", "campaign_sources", "campaigns"):
                conn.execute(f"DROP TABLE {table}")
            conn.execute("DROP TABLE IF EXISTS media_runtime_attempts")
            conn.execute("DROP TABLE IF EXISTS synthetic_learning_revisions")
            conn.execute("PRAGMA user_version=2")
        with database(self.root) as conn:
            self.assertEqual(conn.execute("PRAGMA user_version").fetchone()[0], SCHEMA_VERSION)
            self.assertEqual(read_settings(conn)["gpu_busy_percent"], 55)
            self.assertEqual(list_campaigns(conn), [])

    def test_cli_creation_and_list(self):
        prefix = ["--data-dir", str(self.root)]
        with contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(main(prefix + ["campaign-create", "Test"]), 0)
            created = json.loads(out.getvalue())
        with contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(main(prefix + ["campaign-list"]), 0)
            self.assertEqual(json.loads(out.getvalue())["campaigns"], [created])
