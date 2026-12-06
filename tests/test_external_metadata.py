import json
from pathlib import Path
import tempfile
import unittest

from cliplard.campaigns import create_campaign, set_paused
from cliplard.external_store import import_metadata, list_external
from cliplard.metadata import FixtureMetadataProvider, MetadataFilter, VideoMetadata
from cliplard.metadata_parsers import parse_youtube, parse_video_rss
from cliplard.storage import database
from cliplard.migrations import SCHEMA_VERSION


class ParserTests(unittest.TestCase):
    def test_youtube_video_resource(self):
        data = {"items": [{"id": "fixture-video", "snippet": {"channelId": "fixture-channel",
                "title": "Interview", "description": "Example"}, "contentDetails": {"duration": "PT1H2M3S"}}]}
        result = parse_youtube(json.dumps(data).encode())[0]
        self.assertEqual(result.duration_seconds, 3723)
        self.assertEqual(result.rights_status, "unverified")
        self.assertEqual(result.creator_id, "fixture-channel")

    def test_youtube_invalid_page(self):
        for data in (b"[]", b'{"items":[{}]}', b'{"items":[{"snippet":{}}]}'):
            with self.assertRaises(ValueError):
                parse_youtube(data)

    def test_rss_video_only_and_scoped_identity(self):
        data = b"""<rss xmlns:itunes="http://www.itunes.com/dtds/podcast-1.0.dtd"><channel>
            <item><guid>1</guid><title>Video episode</title><itunes:duration>1:02:03</itunes:duration>
            <enclosure type="video/mp4" url="https://example.invalid/private"/></item>
            <item><guid>2</guid><title>Audio episode</title><enclosure type="audio/mpeg" url="https://example.invalid/audio"/></item>
            </channel></rss>"""
        first = parse_video_rss(data, "feed-a")
        self.assertEqual(len(first), 1)
        self.assertEqual(first[0].duration_seconds, 3723)
        self.assertNotEqual(first[0].identity, parse_video_rss(data, "feed-b")[0].identity)
        self.assertNotIn("example.invalid", repr(first))

    def test_rss_rejects_declarations_and_large_inputs(self):
        for data in (b'<!DOCTYPE rss [<!ENTITY x "x">]><rss><channel/></rss>',
                     b"<rss>", b"x" * (2 * 1024 * 1024 + 1)):
            with self.assertRaises(ValueError):
                parse_video_rss(data, "feed")


class StoreTests(unittest.TestCase):
    def test_persistence_dedup_and_campaign_isolation(self):
        with tempfile.TemporaryDirectory() as tmp:
            data = Path(tmp)
            with database(data) as conn:
                a = create_campaign(conn, "First")
                b = create_campaign(conn, "Second")
                set_paused(conn, a.id, False)
                video = VideoMetadata("fixture", "1", "creator", "Interview")
                provider = FixtureMetadataProvider((video, video))
                self.assertEqual(import_metadata(conn, a.id, provider, MetadataFilter(), now=10), 1)
                self.assertEqual(import_metadata(conn, a.id, provider, MetadataFilter(), now=20), 1)
                self.assertEqual(list_external(conn, b.id), [])
                with self.assertRaises(ValueError):
                    import_metadata(conn, b.id, provider, MetadataFilter(), now=20)
            with database(data) as conn:
                rows = list_external(conn, a.id)
                self.assertEqual(len(rows), 1)
                self.assertEqual(rows[0]["first_seen"], 10)
                self.assertEqual(rows[0]["last_seen"], 20)
                self.assertEqual(rows[0]["rights_status"], "unverified")

    def test_stale_update_and_filter(self):
        with tempfile.TemporaryDirectory() as tmp:
            with database(Path(tmp)) as conn:
                campaign = create_campaign(conn, "Example")
                set_paused(conn, campaign.id, False)
                for now, title in [(20, "New interview"), (10, "Old interview")]:
                    provider = FixtureMetadataProvider((VideoMetadata("fixture", "1", "creator", title),
                                                        VideoMetadata("fixture", "2", "creator", "Advertisement")))
                    import_metadata(conn, campaign.id, provider, MetadataFilter(include=("interview",)), now=now)
                rows = list_external(conn, campaign.id)
                self.assertEqual(len(rows), 1)
                self.assertEqual(rows[0]["title"], "New interview")

    def test_v5_upgrade(self):
        with tempfile.TemporaryDirectory() as tmp:
            data = Path(tmp)
            with database(data) as conn:
                campaign = create_campaign(conn, "Preserve")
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
                conn.execute("DROP TABLE branding_templates")
                conn.execute("DROP TABLE export_caption_revisions")
                conn.execute("DROP TABLE caption_revisions")
                conn.execute("DROP TABLE timeline_revisions")
                conn.execute("DROP TABLE crop_generation_policies")
                conn.execute("DROP TABLE crop_generation_tasks")
                conn.execute("DROP TABLE transcription_cache")
                conn.execute("DROP TABLE transcription_cache_stats")
                conn.execute("DROP TABLE campaign_model_preferences")
                conn.execute("DROP TABLE local_models")
                conn.execute("DROP TABLE long_transcription_windows")
                conn.execute("DROP TABLE long_transcription_runs")
                conn.execute("DROP TABLE inspection_runs")
                conn.execute("DROP TABLE highlight_deferrals")
                conn.execute("DROP TABLE transcription_runs")
                conn.execute("DROP TABLE transcription_policies")
                conn.execute("DROP TABLE render_runs")
                conn.execute("DROP TABLE render_policies")
                conn.execute("DROP TABLE highlight_runs")
                conn.execute("DROP TABLE workflow_policies")
                conn.execute("DROP TABLE media_tasks")
                conn.execute("DROP TABLE crop_plans")
                conn.execute("DROP TABLE media_slots")
                conn.execute("DROP TABLE rendered_clips")
                conn.execute("DROP TABLE clip_candidates")
                conn.execute("DROP TABLE transcripts")
                conn.execute("DROP TABLE local_permissions")
                conn.execute("DROP TABLE campaign_external_candidates")
                conn.execute("DROP TABLE external_metadata")
                conn.execute("DROP TABLE IF EXISTS synthetic_learning_revisions")
                conn.execute("PRAGMA user_version=5")
            with database(data) as conn:
                self.assertEqual(list_external(conn, campaign.id), [])
                self.assertEqual(conn.execute("PRAGMA user_version").fetchone()[0], SCHEMA_VERSION)
