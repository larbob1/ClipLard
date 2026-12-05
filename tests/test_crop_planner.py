import unittest
from cliplard.crop_planner import SubjectBox,Observation,plan_crop


class CropTests(unittest.TestCase):
    def test_center_and_exact_ratio(self):
        point=plan_crop(1920,1080,(Observation(0),))[0]
        self.assertEqual(point.width*16,point.height*9)
        self.assertEqual((point.x,point.y),(662,12))

    def test_subject_shift_and_hold(self):
        left=SubjectBox(.05,.2,.1,.3,.9)
        right=SubjectBox(.85,.2,.1,.3,.9)
        result=plan_crop(1920,1080,(Observation(0,(left,)),Observation(100,(right,)),Observation(200)))
        self.assertEqual(result[0].x,0)
        self.assertGreater(result[1].x,result[0].x)
        self.assertLessEqual(result[1].x,60)
        self.assertEqual(result[2].x,result[1].x)

    def test_confidence_and_bounds(self):
        low=SubjectBox(.01,.01,.1,.1,.2)
        high=SubjectBox(.9,.9,.1,.1,.9)
        point=plan_crop(1920,1080,(Observation(0,(low,high)),))[0]
        self.assertGreater(point.x,1000)
        self.assertLessEqual(point.x+point.width,1920)
        self.assertLessEqual(point.y+point.height,1080)
        self.assertEqual(point.x%2,0)

    def test_invalid_observations(self):
        with self.assertRaises(ValueError):
            SubjectBox(.9,.1,.5,.5,.9)
        with self.assertRaises(ValueError):
            plan_crop(1920,1080,(Observation(10),Observation(10)))
        with self.assertRaises(ValueError):
            plan_crop(1920,1080,())

