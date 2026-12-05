# Development status

Date: 2026-12-05
Version: 0.1.0-dev
Branch: main
Prior baseline: 9e7feff06719a13e85bf91216df5823eba409659

## Implemented
- W008 desktop inspection history: scoped read-only native command, validated frontend contract, 25-item pages, duration/resolution/FPS/audio and sanitized errors. Three additional backend history tests. No migration.
- W007 correction and schema 18 inspection backend verified.

## Validation
- CI 47554981138 passed all four Windows/Linux Python 3.12/3.13 jobs: 323 discovered, 319 passed, four skips each.
- Current 326-test suite awaits CI. Native frontend/Rust/FFprobe execution remains unverified.
- W008 inspection execution remains synchronous CLI-only; desktop long-running execution and interrupted run reconciliation deferred as D012. History may be stale and running records do not establish liveness. No automatic recovery, publication or media access from desktop history.

## Next
1. Verify CI, correct regressions.
2. W009 segmented audio extraction, absolute timestamps and overlap boundary tests.
3. Continue independent backlog; retain D012 until safe lifecycle work.
