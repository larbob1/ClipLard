import unittest

from cliplard.crop_planner import SubjectBox
from cliplard.speaker_scene import AssociatedSubject, SceneBoundary, SpeakerObservation
from cliplard.crop_tracking import TrackingPolicy, preview_tracking


def subject(label, x, confidence=.9):
    return AssociatedSubject(label, SubjectBox(x,.2,.1,.3,confidence))


class TrackingTests(unittest.TestCase):
    def test_continuity_over_confidence_changes_and_motion_limit(self):
        obs = (SpeakerObservation(0,(subject("a",.05),subject("b",.8,.8))),
               SpeakerObservation(100,(subject("a",.4,.7),subject("b",.8,.99))))
        result = preview_tracking(1920,1080,obs)
        self.assertEqual([d.label for d in result.decisions], ["a","a"])
        self.assertEqual(result.decisions[1].reason, "continued")
        self.assertGreater(result.points[1].x,result.points[0].x)
        self.assertLessEqual(result.points[1].x-result.points[0].x,60)
        self.assertTrue(result.simulated)

    def test_hold_then_reacquire(self):
        obs = (SpeakerObservation(0,(subject("a",.05),)),
               SpeakerObservation(500,(subject("b",.8),)),
               SpeakerObservation(1501,(subject("b",.8),)))
        result = preview_tracking(1920,1080,obs)
        self.assertEqual([d.reason for d in result.decisions],["acquired","held_missing","acquired"])
        self.assertEqual(result.points[0].x,result.points[1].x)
        self.assertGreater(result.points[2].x,result.points[1].x)

    def test_missing_timeout_recenters_gradually(self):
        obs = (SpeakerObservation(0,(subject("a",.05),)),SpeakerObservation(500),
               SpeakerObservation(1600),SpeakerObservation(1700))
        result = preview_tracking(1920,1080,obs)
        self.assertEqual(result.decisions[2].reason,"centering")
        self.assertIsNone(result.decisions[2].label)
        self.assertGreater(result.points[2].x,result.points[1].x)
        self.assertLessEqual(result.points[3].x,662)

    def test_scene_reset_removes_previous_association_and_smoothing(self):
        obs = (SpeakerObservation(0,(subject("a",.05),)),
               SpeakerObservation(100,(subject("a",.05,.8),subject("b",.8,.99))))
        result = preview_tracking(1920,1080,obs,scenes=(SceneBoundary(50),))
        self.assertEqual(result.decisions[1].label,"b")
        self.assertEqual(result.decisions[1].shot,1)
        self.assertEqual(result.decisions[1].reason,"shot_reset_acquired")
        self.assertGreater(result.points[1].x,1000)

    def test_scene_reset_missing_centers_and_multiple_boundaries(self):
        obs = (SpeakerObservation(0,(subject("a",.05),)),SpeakerObservation(100))
        result = preview_tracking(1920,1080,obs,scenes=(SceneBoundary(20),SceneBoundary(50)))
        self.assertEqual(result.points[1].x,662)
        self.assertEqual(result.decisions[1].shot,2)
        self.assertIsNone(result.decisions[1].label)

    def test_deterministic_ties_and_bounds(self):
        a,b = subject("a",.05),subject("b",.8)
        first = preview_tracking(1920,1080,(SpeakerObservation(0,(b,a)),))
        second = preview_tracking(1920,1080,(SpeakerObservation(0,(a,b)),))
        self.assertEqual(first,second)
        for p in first.points:
            self.assertEqual(p.width*16,p.height*9)
            self.assertEqual(p.x%2,0)
            self.assertLessEqual(p.x+p.width,1920)

    def test_invalid_policy_observations_and_scenes(self):
        for kwargs in ({"hold_ms":True},{"speed":0},{"confidence":float("nan")},{"hold_ms":10001}):
            with self.assertRaises(ValueError):
                TrackingPolicy(**kwargs)
        for obs in ((),(SpeakerObservation(0),SpeakerObservation(0))):
            with self.assertRaises(ValueError):
                preview_tracking(1920,1080,obs)
        for scenes in ((SceneBoundary(0),),(SceneBoundary(101),),(SceneBoundary(50),SceneBoundary(50))):
            with self.assertRaises(ValueError):
                preview_tracking(1920,1080,(SpeakerObservation(100),),scenes=scenes)

    def test_low_confidence_does_not_change_target(self):
        obs = (SpeakerObservation(0,(subject("a",.05),)),
               SpeakerObservation(100,(subject("a",.8,.1),subject("b",.8))))
        result = preview_tracking(1920,1080,obs)
        self.assertEqual(result.decisions[1].reason,"held_missing")
        self.assertEqual(result.points[0].x,result.points[1].x)
