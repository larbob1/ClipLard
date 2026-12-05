import unittest

from cliplard.crop_planner import SubjectBox
from cliplard.speaker_scene import (SpeakerTurn, SceneBoundary, SpeakerTimeline,
    FixtureDiarizer, AssociatedSubject, SpeakerObservation, review_turns, plan_speaker_crop)


class SpeakerSceneTests(unittest.TestCase):
    def setUp(self):
        self.left = AssociatedSubject("a", SubjectBox(.05,.2,.1,.3,.7))
        self.right = AssociatedSubject("b", SubjectBox(.85,.2,.1,.3,.99))
        self.timeline = SpeakerTimeline(5000, (SpeakerTurn(0,2000,"a"),
            SpeakerTurn(2000,4000,"b")), (SceneBoundary(2500),))

    def test_fixture_duration_and_provenance(self):
        provider = FixtureDiarizer(self.timeline)
        self.assertIs(provider.analyze(5000), self.timeline)
        self.assertTrue(self.timeline.simulated)
        with self.assertRaises(ValueError):
            provider.analyze(4999)

    def test_union_overlap_and_short_turns(self):
        t = SpeakerTimeline(5000, (SpeakerTurn(0,2000,"a"),
            SpeakerTurn(1000,2500,"a"), SpeakerTurn(1500,3000,"b"),
            SpeakerTurn(4000,4200,"c")))
        q = review_turns(t)
        self.assertEqual((q.speech_ms,q.overlap_ms,q.silence_ms,q.short_turns,q.distinct_labels),
                         (3200,1000,1800,1,3))

    def test_active_speaker_overrides_higher_confidence_and_switches(self):
        result = plan_speaker_crop(1920,1080,self.timeline,(
            SpeakerObservation(0,(self.left,self.right)),
            SpeakerObservation(2000,(self.left,self.right)),
            SpeakerObservation(4000,(self.left,self.right))))
        self.assertEqual(result.decisions,("active_speaker","active_speaker","no_active_speaker"))
        self.assertEqual(result.points[0].x,0)
        self.assertGreater(result.points[1].x, result.points[0].x)
        self.assertEqual(result.points[2].x,result.points[1].x)
        self.assertTrue(result.simulated)
        for p in result.points:
            self.assertEqual(p.width*16,p.height*9)
            self.assertLessEqual(p.x+p.width,1920)

    def test_ambiguous_and_missing_speaker_hold(self):
        t = SpeakerTimeline(5000,(SpeakerTurn(0,3000,"a"),SpeakerTurn(1000,2000,"b")))
        result = plan_speaker_crop(1920,1080,t,(
            SpeakerObservation(0,(self.left,)),SpeakerObservation(1000,(self.left,self.right)),
            SpeakerObservation(2000,(self.right,))))
        self.assertEqual(result.decisions,("active_speaker","overlapping_speakers","speaker_not_visible"))
        self.assertEqual(len({p.x for p in result.points}),1)

    def test_initial_missing_is_centered(self):
        result = plan_speaker_crop(1920,1080,self.timeline,(SpeakerObservation(0),))
        self.assertEqual(result.points[0].x,662)

    def test_invalid_timeline_and_scene_metadata(self):
        for args in ((0,()),(1000,(SpeakerTurn(0,2000,"a"),)),
                     (5000,(SpeakerTurn(2000,3000,"a"),SpeakerTurn(0,1000,"b"))),
                     (5000,(),(SceneBoundary(5000),)),(5000,(),(SceneBoundary(2000),SceneBoundary(1000))),
                     (5000,(),(),False)):
            with self.assertRaises(ValueError):
                SpeakerTimeline(*args)
        with self.assertRaises(ValueError):
            SpeakerTurn(0,100,"bad label")

    def test_invalid_observations_and_thresholds(self):
        for obs in ((SpeakerObservation(5000),),(SpeakerObservation(0),SpeakerObservation(0)),()):
            with self.assertRaises(ValueError):
                plan_speaker_crop(1920,1080,self.timeline,obs)
        with self.assertRaises(ValueError):
            SpeakerObservation(0,(self.left,self.left))
        with self.assertRaises(ValueError):
            plan_speaker_crop(1920,1080,self.timeline,(SpeakerObservation(0),),confidence=True)
