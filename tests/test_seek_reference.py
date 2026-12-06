import hashlib
import unittest

from cliplard.seek_reference import compare_reference


class SeekReferenceTests(unittest.TestCase):
    def setUp(self):
        # Nonperiodic test bytes, no native tools or external media.
        self.reference=hashlib.shake_256(b"synthetic absolute timeline").digest(32000*3)

    def pcm(self,start,end):
        return self.reference[start*32:end*32]

    def test_exact_absolute_windows_and_digest_recheck(self):
        cases=((0,1000,self.pcm(0,1000)),(750,1750,self.pcm(750,1750)),
               (2000,3000,self.pcm(2000,3000)))
        first=compare_reference(self.reference,cases)
        self.assertTrue(first["all_cases_match"])
        self.assertEqual(first["case_count"],3)
        self.assertEqual(compare_reference(self.reference,cases,
            expected_reference_sha256=first["reference_sha256"]),
            {**first,"expected_reference_matched":True})
        for flag in ("reference_origin_verified","native_seek_verified","runtime_verified",
                     "trusted_producer_verified","admission_allowed","cache_authorized",
                     "rendering_enabled","publishing_enabled"):
            self.assertIs(first[flag],False)

    def test_equal_length_shift_and_single_sample_corruption_fail_match(self):
        shifted=compare_reference(self.reference,((1000,2000,self.pcm(1001,2001)),))
        self.assertFalse(shifted["all_cases_match"])
        expected=self.pcm(1000,2000)
        changed=bytes([expected[0]^1])+expected[1:]
        corrupted=compare_reference(self.reference,((1000,2000,changed),))
        self.assertFalse(corrupted["all_cases_match"])
        self.assertNotEqual(shifted["comparison_sha256"],corrupted["comparison_sha256"])

    def test_reference_digest_and_bounds_rejected(self):
        cases=((0,1000,self.pcm(0,1000)),)
        with self.assertRaises(ValueError):
            compare_reference(self.reference,cases,expected_reference_sha256="0"*64)
        for ref in (b"",self.reference+b"x",bytearray(self.reference),bytes(960032)):
            with self.subTest(length=len(ref)),self.assertRaises(ValueError):
                compare_reference(ref,cases)
        for invalid in ((),list(cases),((True,1000,self.pcm(1,1000)),),
                ((0,1000,b"x"),),((0,3001,self.reference),),
                cases+cases,((1000,2000,self.pcm(1000,2000)),)+cases):
            with self.subTest(case_type=type(invalid)),self.assertRaises(ValueError):
                compare_reference(self.reference,invalid)

    def test_aggregate_budget_and_silence_do_not_grant_authority(self):
        reference=bytes(960000)
        cases=tuple((i,i+10000,bytes(320000)) for i in range(4))
        with self.assertRaisesRegex(ValueError,"budget exceeded"):
            compare_reference(reference,cases)
        result=compare_reference(reference,((1000,2000,bytes(32000)),))
        self.assertTrue(result["all_cases_match"])
        self.assertFalse(result["native_seek_verified"])
