import unittest

from cliplard.metadata import (VideoMetadata, FixtureMetadataProvider,
                               MetadataFilter, select_metadata)


class MetadataTests(unittest.TestCase):
    def video(self, provider="fixture", source_id="1", creator_id="A",
              title="Interview", description="", duration_seconds=120):
        return VideoMetadata(provider, source_id, creator_id, title, description, duration_seconds)

    def test_discovery_does_not_grant_rights(self):
        self.assertEqual(self.video().rights_status, "unverified")

    def test_keywords_and_creator_precedence(self):
        rule = MetadataFilter(include=("interview",), exclude=("draft",),
                              allowed_creators=(("fixture", "A"), ("fixture", "B")),
                              blocked_creators=(("fixture", "B"),))
        self.assertTrue(rule.matches(self.video(title="INTERVIEW")))
        self.assertFalse(rule.matches(self.video(description="DRAFT")))
        self.assertFalse(rule.matches(self.video(creator_id="B")))
        self.assertFalse(rule.matches(self.video(provider="other")))

    def test_duration_unknown_is_not_assumed(self):
        rule = MetadataFilter(min_duration=60, max_duration=120)
        self.assertTrue(rule.matches(self.video()))
        self.assertFalse(rule.matches(self.video(duration_seconds=None)))
        self.assertFalse(rule.matches(self.video(duration_seconds=121)))

    def test_provider_scoped_deduplication_and_limit(self):
        a, b = self.video(), self.video(provider="other")
        provider = FixtureMetadataProvider((a, a, b))
        self.assertEqual(list(select_metadata(provider, MetadataFilter(), limit=2)), [a])
        self.assertEqual(list(select_metadata(provider, MetadataFilter())), [a, b])

    def test_invalid_fields_and_filter_limits(self):
        for duration in (-1, True):
            with self.assertRaises(ValueError):
                self.video(duration_seconds=duration)
        with self.assertRaises(ValueError):
            MetadataFilter(min_duration=120, max_duration=60)
        with self.assertRaises(ValueError):
            list(select_metadata(FixtureMetadataProvider(()), MetadataFilter(), limit=0))
