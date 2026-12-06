"""Canonical observation data only; no trusted producer or admission authority.

An exact digest comparison detects drift relative to a separately retained
identity. It does not prove who produced the observation or what executed.
"""
import hashlib
import json
import re

KIND = "long-window-observation-v1"
MAX_SOURCE_BYTES = 2 * 1024**3
MAX_AUDIO_MS = 7200000
MAX_WINDOW_MS = 600000
PCM_BYTES_PER_MS = 32  # mono, 16 kHz, signed 16-bit little-endian
_FIELDS = frozenset(("schema_version", "kind", "campaign_id", "run_id",
    "window_index", "attempt", "source_audio_ms", "start_ms", "end_ms",
    "core_start_ms", "core_end_ms", "source_sha256", "source_size_bytes",
    "permission_sha256", "config_sha256", "runtime_review_sha256", "device",
    "pcm_sha256", "pcm_size_bytes", "payload_sha256"))
_DIGEST_FIELDS = ("source_sha256", "permission_sha256", "config_sha256",
                  "runtime_review_sha256", "pcm_sha256", "payload_sha256")


def _hex(value, length):
    return type(value) is str and re.fullmatch(r"[0-9a-f]{%d}" % length, value) is not None


def _integer(value, minimum, maximum):
    return type(value) is int and minimum <= value <= maximum


def pcm_identity(pcm, duration_ms):
    """Hash exact raw PCM bytes, not the WAV wrapper or a requested seek."""
    if (not _integer(duration_ms, 1, MAX_WINDOW_MS) or type(pcm) is not bytes
            or len(pcm) != duration_ms * PCM_BYTES_PER_MS):
        raise ValueError("Invalid observed PCM length or format")
    return {"pcm_sha256": hashlib.sha256(pcm).hexdigest(), "pcm_size_bytes": len(pcm)}


def canonical_identity(fields):
    """Validate a closed, scalar-only identity and return a detached copy."""
    if type(fields) is not dict or fields.keys() != _FIELDS:
        raise ValueError("Invalid execution observation fields")
    v = fields.copy()
    if (type(v["schema_version"]) is not int or v["schema_version"] != 1
            or type(v["kind"]) is not str or v["kind"] != KIND
            or not all(_hex(v[k], 32) for k in ("campaign_id", "run_id"))
            or not all(_hex(v[k], 64) for k in _DIGEST_FIELDS)
            or not _integer(v["window_index"], 0, 255)
            or not _integer(v["attempt"], 1, 3)
            or not _integer(v["source_size_bytes"], 1, MAX_SOURCE_BYTES)
            or not _integer(v["source_audio_ms"], 1, MAX_AUDIO_MS)
            or type(v["device"]) is not str or v["device"] not in ("cpu", "cuda")
            or not all(_integer(v[k], 0, MAX_AUDIO_MS) for k in
                       ("start_ms", "end_ms", "core_start_ms", "core_end_ms"))):
        raise ValueError("Invalid execution observation identity")
    start, end = v["start_ms"], v["end_ms"]
    if (not 0 <= start <= v["core_start_ms"] < v["core_end_ms"] <= end <= v["source_audio_ms"]
            or not 1 <= end - start <= MAX_WINDOW_MS
            or not _integer(v["pcm_size_bytes"], (end-start)*PCM_BYTES_PER_MS,
                            (end-start)*PCM_BYTES_PER_MS)):
        raise ValueError("Invalid execution observation coordinates")
    return v


def observation_sha256(fields):
    canonical = json.dumps(canonical_identity(fields), sort_keys=True,
                           separators=(",", ":"), ensure_ascii=True, allow_nan=False)
    return hashlib.sha256(canonical.encode("ascii")).hexdigest()


def compare_observation(fields, *, expected_sha256):
    """Compare an externally pinned digest; never certify runtime or admit work."""
    if not _hex(expected_sha256, 64) or observation_sha256(fields) != expected_sha256:
        raise ValueError("Execution observation differs")
    return {"observation_sha256": expected_sha256, "expected_observation_matched": True,
            "trusted_producer_verified": False, "runtime_verified": False,
            "native_seek_verified": False, "admission_allowed": False,
            "cache_authorized": False, "rendering_enabled": False,
            "publishing_enabled": False}
