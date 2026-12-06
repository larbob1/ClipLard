"""Pure advisory coordinate tests; no media, encoder or production writes."""
import unittest
from dataclasses import FrozenInstanceError

from cliplard.clip_time_map import ClipTimeMap
from cliplard.long_clip_lineage import _project
from cliplard.segmented_audio import MergedAudio
from cliplard.transcription import Transcript,Segment,Word
from cliplard.captions import build_cues,build_emphasis_cues,encode_srt
from cliplard.long_transcription import _encode,_hash


class ClipTimeMapTests(unittest.TestCase):
    def test_roundtrip_and_nested_trim_after_legacy_limit(self):
        mapping=ClipTimeMap(7200000,6900000,7020000)
        self.assertEqual(mapping.duration_ms,120000)
        self.assertEqual(mapping.to_local(6900000,7020000),(0,120000))
        self.assertEqual(mapping.to_source(0,120000),(6900000,7020000))
        for start,end in ((0,1),(10,1001),(119999,120000)):
            self.assertEqual(mapping.to_local(*mapping.to_source(start,end)),(start,end))
        trimmed=mapping.trim(1000,6000)
        self.assertEqual((trimmed.source_start_ms,trimmed.source_end_ms),(6901000,6906000))
        self.assertEqual(trimmed.trim(100,1100),ClipTimeMap(7200000,6901100,6902100))
        self.assertEqual(mapping.trim_relative_span(1500,2000,trim_start_ms=1000,trim_end_ms=6000),(500,1000))
        with self.assertRaises(FrozenInstanceError):
            mapping.source_start_ms=0

    def test_invalid_map_and_spans_fail_closed(self):
        for args in ((0,0,1000),(7200001,0,1000),(2000,-1,1000),(2000,0,2001),
                     (2000,0,999),(200000,0,120001),(2000,1000,1000),(2000,1001,1000),
                     (True,0,1000),(2000,False,1000),(2000,0,1000.0)):
            with self.subTest(args=args),self.assertRaises(ValueError):
                ClipTimeMap(*args)
        mapping=ClipTimeMap(603000,600000,603000)
        for method,spans in ((mapping.to_source,((-1,1),(0,3001),(1,1),(True,2),(0,1.0))),
                             (mapping.to_local,((599999,600001),(602999,603001),(600001,600001),(0,1))),
                             (mapping.trim,((0,999),(0,3001),(2000,1000)))):
            for span in spans:
                with self.subTest(span=span),self.assertRaises(ValueError):
                    method(*span)
        for span in ((999,1500),(1500,2001),(0,1000),(2000,3000)):
            with self.assertRaises(ValueError):
                mapping.trim_relative_span(*span,trim_start_ms=1000,trim_end_ms=2000)

    def test_projected_caption_coordinates_and_digest_preserved(self):
        merged=MergedAudio("en",603000,(
            Segment(600000,601000,"First.",(Word(600100,600900,"First."),)),
            Segment(601500,603000,"Second.",(Word(601600,602900,"Second."),))),0,0)
        mapping=ClipTimeMap(603000,600000,603000)
        clip,digest=_project(merged,mapping.source_start_ms,mapping.source_end_ms)
        expected=Transcript("en",3000,(
            Segment(0,1000,"First.",(Word(100,900,"First."),)),
            Segment(1500,3000,"Second.",(Word(1600,2900,"Second."),))))
        self.assertEqual(clip,expected)
        self.assertEqual(digest,_hash(_encode(expected.to_dict())))
        cues=build_cues(clip,0,clip.audio_ms)
        self.assertEqual([(c.start_ms,c.end_ms) for c in cues],[(0,1000),(1500,3000)])
        self.assertEqual([mapping.to_source(c.start_ms,c.end_ms) for c in cues],
                         [(600000,601000),(601500,603000)])
        self.assertIn(b"00:00:01,500 --> 00:00:03,000",encode_srt(cues,duration_ms=3000))
        trimmed=mapping.trim(1000,3000)
        trimmed_cues=build_emphasis_cues(clip,1000,3000)
        self.assertEqual([(c.start_ms,c.end_ms) for c in trimmed_cues],[(600,1900)])
        self.assertEqual(trimmed.to_source(600,1900),(601600,602900))
        # A cut through the first word excludes it; no invented partial text.
        self.assertEqual(build_emphasis_cues(clip,500,1500),())
