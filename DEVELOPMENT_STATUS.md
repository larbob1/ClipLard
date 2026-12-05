# Development status

Date: 2026-12-05
Version: 0.1.0-dev
Branch: main
Prior baseline: cef7befba208545e51847a579647bdbb385f37c2

## Implemented
- W019 simulated shot-aware tracking preview, validated policy, anonymous label continuity, bounded hold/recenter, scene reset and shot IDs. Eight regression tests; no schema or production changes.
- W018 CI 47557969401 passed all four jobs; Linux Python 3.12: 399 discovered, 395 passed, four skips.

## Validation
- W019 CI pending. Actual association/detection quality remains D011/D015. No actual media or native models used.
- Scene reset is sampled, not frame-exact. Future rendering must avoid interpolation across shot IDs. No changes to existing dynamic renderer.

## Next
1. Verify CI and correct regressions.
2. W020 dynamic crop safety.
3. Continue independent backlog.
