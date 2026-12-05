# Development status

Date: 2026-12-05
Version: 0.1.0-dev
Branch: main
Prior baseline: b5555e1b3b5e983d68f3073330d7db68da3a20d7

## Implemented
- W022 fixed vertical split-screen (single-source left/right halves) and blurred-background profiles, equivalent NVENC options, source alignment and orientation guards, output timing checks and four tests. No schema change.
- W021 CI 47559320534: Linux Python 3.12 verified 427 discovered, 423 passed, four skips; final matrix check pending at time of implementation.

## Validation
- Isolated FFmpeg 7.1.5 synthetic one-frame filtergraph smoke passed for both proposed graphs; not a native end-to-end export or GPU test.
- Current CI pending. No real podcast footage, speaker recognition, multi-source layout or owner hardware testing.

## Next
1. Verify CI and correct regressions.
2. W023 timeline editor foundation.
