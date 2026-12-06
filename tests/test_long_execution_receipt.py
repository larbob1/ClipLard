import hashlib
import unittest

from cliplard.long_execution_receipt import (
    KIND, canonical_identity, compare_observation, observation_sha256, pcm_identity,
)


def fixture():
    return {"schema_version": 1, "kind": KIND, "campaign_id": "a"*32,
            "run_id": "b"*32, "window_index": 1, "attempt": 2,
            "source_audio_ms": 10000, "start_ms": 1000, "end_ms": 4000,
            "core_start_ms": 1200, "core_end_ms": 3800,
            "source_sha256": "c"*64, "source_size_bytes": 12345,
            "permission_sha256": "d"*64, "config_sha256": "e"*64,
            "runtime_review_sha256": "f"*64, "device": "cpu",
            **pcm_identity(b"\x00"*96000, 3000), "payload_sha256": "1"*64}


class ExecutionObservationTests(unittest.TestCase):
    def test_pcm_identity_exact_bytes(self):
        pcm = b"\x01\x02"*16
        self.assertEqual(pcm_identity(pcm, 1), {"pcm_sha256": hashlib.sha256(pcm).hexdigest(),
                                                "pcm_size_bytes": 32})
        for data, duration in ((pcm[:-1], 1), (pcm+b"x", 1), (bytearray(pcm), 1),
                               (pcm, True), (b"", 0), (b"", 600001)):
            with self.subTest(duration=duration), self.assertRaises(ValueError):
                pcm_identity(data, duration)

    def test_canonical_order_and_detached_copy(self):
        v = fixture()
        self.assertEqual(observation_sha256(v), observation_sha256(dict(reversed(list(v.items())))))
        detached = canonical_identity(v)
        detached["attempt"] = 3
        self.assertEqual(v["attempt"], 2)

    def test_strict_shape(self):
        v = fixture()
        for bad in ({**v, "path": "/private"}, {**v, "runtime_verified": True},
                    {k: x for k, x in v.items() if k != "pcm_sha256"}, list(v.items())):
            with self.subTest(kind=type(bad)), self.assertRaises(ValueError):
                canonical_identity(bad)

    def test_invalid_values(self):
        for field, value in (("schema_version", True), ("kind", "other"), ("campaign_id", "A"*32),
                             ("attempt", True), ("attempt", 4), ("window_index", 256),
                             ("device", []), ("source_size_bytes", 0),
                             ("source_size_bytes", 2*1024**3+1), ("source_audio_ms", 7200001),
                             ("core_start_ms", 999), ("core_end_ms", 4001), ("end_ms", 1000),
                             ("pcm_size_bytes", 95999), ("payload_sha256", "G"*64),
                             ("runtime_review_sha256", None)):
            with self.subTest(field=field, value=value), self.assertRaises(ValueError):
                canonical_identity({**fixture(), field: value})

    def test_all_changed_valid_identities_reject_prior_digest(self):
        v = fixture()
        expected = observation_sha256(v)
        for field, value in (("campaign_id", "2"*32), ("run_id", "3"*32), ("window_index", 2),
                             ("attempt", 3), ("source_audio_ms", 10001), ("core_start_ms", 1201),
                             ("core_end_ms", 3799), ("source_sha256", "2"*64), ("source_size_bytes", 12346),
                             ("permission_sha256", "2"*64), ("config_sha256", "2"*64),
                             ("runtime_review_sha256", "2"*64), ("device", "cuda"),
                             ("pcm_sha256", "2"*64), ("payload_sha256", "2"*64)):
            with self.subTest(field=field), self.assertRaises(ValueError):
                compare_observation({**v, field: value}, expected_sha256=expected)
        with self.assertRaises(ValueError):
            compare_observation({**v, "start_ms": 1001, "pcm_size_bytes": 95968}, expected_sha256=expected)

    def test_match_never_grants_authority(self):
        v = fixture()
        result = compare_observation(v, expected_sha256=observation_sha256(v))
        self.assertIs(result["expected_observation_matched"], True)
        for key in ("trusted_producer_verified", "runtime_verified", "native_seek_verified",
                    "admission_allowed", "cache_authorized", "rendering_enabled", "publishing_enabled"):
            self.assertIs(result[key], False)
        with self.assertRaises(ValueError):
            compare_observation(v, expected_sha256=None)


if __name__ == "__main__":
    unittest.main()
