import unittest

from cliplard.mov_chunk_layout import review_track_pair
from test_mov_chunk_layout import sizes,mapping,offsets


def track(positions,fixed=2):
    return {"stsz":sizes(len(positions),fixed),"stsc":mapping((1,1,1)),
        "offsets":offsets(*positions),"offset_width":4,"expected_samples":len(positions)}


class TrackPairTests(unittest.TestCase):
    def review(self,video=(100,104,108),audio=(102,106,110),**options):
        return review_track_pair(track(video),track(audio),source_size=200,
            mdat_ranges=((100,150),),**options)

    def test_interleaved_touching_ranges(self):
        report=self.review()
        self.assertEqual(report["status"],"matched")
        self.assertTrue(report["cross_track_layout_checked"])
        self.assertFalse(report["media_bytes_verified"])
        self.assertTrue(self.review(expected_sha256=report["pair_sha256"])["expected_matched"])
        self.assertEqual(self.review(audio=(102,106,112),expected_sha256=report["pair_sha256"])["reason"],
                         "pair_fingerprint_changed")

    def test_cross_track_overlap(self):
        for audio in ((101,106,110),(100,106,110),(102,105,110),(102,106,109)):
            self.assertEqual(self.review(audio=audio)["reason"],"cross_track_chunk_overlap")
        report=self.review(audio=(100,106,110))
        self.assertIsNone(report["pair_sha256"])
        self.assertFalse(report["cross_track_layout_checked"])

    def test_individual_failure_and_fixed_pcm(self):
        self.assertEqual(self.review(audio=(102,102,110))["reason"],"audio_chunk_overlap_or_order")
        report=review_track_pair(track((100,104)),track((102,106),fixed=1),
            source_size=200,mdat_ranges=((100,150),))
        self.assertEqual(report["reason"],"audio_fixed_sample_size_required")
