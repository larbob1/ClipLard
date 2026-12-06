import struct
import unittest
from unittest.mock import patch

from cliplard.mov_sample_timing import review_stts


def payload(*rows,flags=0):
    return struct.pack(">II",flags,len(rows))+b"".join(struct.pack(">II",*row) for row in rows)


class SampleTimingTests(unittest.TestCase):
    def review(self,data,**options):
        return review_stts(data,**{"expected_samples":25,"expected_ticks":12800,
            "expected_delta":512,**options})

    def test_constant_video_and_pcm_counts(self):
        result=self.review(payload((25,512)))
        self.assertEqual(result["status"],"matched")
        self.assertEqual(result["sample_count"],25)
        self.assertFalse(result["container_timing_verified"])
        self.assertTrue(self.review(payload((25,512)),expected_sha256=result["stts_sha256"])["expected_matched"])
        self.assertEqual(self.review(payload((10,512),(15,512)),expected_sha256=result["stts_sha256"])["reason"],
                         "stts_fingerprint_changed")
        pcm=self.review(payload((16000,1)),expected_samples=16000,expected_ticks=16000,expected_delta=1)
        self.assertEqual(pcm["status"],"matched")

    def test_bad_runs_and_coverage(self):
        for rows,reason in ((((0,512),),"zero_sample_count_or_duration"),
                            (((25,0),),"zero_sample_count_or_duration"),
                            (((25,511),),"sample_duration_differs"),
                            (((26,512),),"excess_sample_coverage"),
                            (((24,512),),"incomplete_sample_coverage")):
            self.assertEqual(self.review(payload(*rows))["reason"],reason)

    def test_bad_extents_versions_and_budget(self):
        self.assertEqual(self.review(payload((25,512),flags=1))["reason"],"stts_version_or_flags")
        self.assertEqual(self.review(payload((25,512))[:-1])["reason"],"stts_extent_invalid")
        self.assertEqual(self.review(payload())["reason"],"stts_extent_invalid")
        with patch("cliplard.mov_sample_timing.MAX_ENTRIES",1):
            self.assertEqual(self.review(payload((10,512),(15,512)))["reason"],"entry_budget_exceeded")
        with self.assertRaises(ValueError):
            self.review(payload((25,512)),expected_ticks=12801)
