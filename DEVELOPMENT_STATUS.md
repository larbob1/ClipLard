# Development status

Date: 2026-12-05
Version: 0.1.0-dev
Branch: main
Prior baseline: 6f9f548362f48b636244fd49545dac0ea4871006

## Implemented
- Existing local media processing, resource reservations and crop planner.
- Optional lazy OpenCV cascade detector with explicit local model, anonymous box output and model digest; verified candidate grayscale sampling and clip-relative crop preview with provenance. Shared resource admission. Seven new tests; no schema change.

## Validation
- CI 47547478190 passed four Linux/Windows Python 3.12/3.13 jobs: 180 discovered, 177 passed, three native skips per job.
- Current 187-test suite awaits CI. No native frame sampling or real detector execution claimed.
- D011 tracks actual detector validation. Binary acceptance is not calibrated confidence, sparse samples are not identity/speaker tracking, coded orientation may differ from displayed orientation, requested seeks are not verified PTS. Sampling deadline does not interrupt native inference. Preview only, no persisted crop plan or dynamic renderer.

## Next
1. Verify CI and fix regressions.
2. Validate native synthetic frame sampling where available.
3. Persist validated crop plans and connect dynamic crop rendering with provenance, orientation and timing checks.
4. Continue durable media jobs, segmented transcription, resource monitoring, feature registry and desktop.

No actual media rights granted, package/model downloads or publishing.
