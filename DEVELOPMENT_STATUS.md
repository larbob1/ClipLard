# Development status

Date: 2026-12-05
Version: 0.1.0-dev
Branch: main
Prior baseline: 730b543d193a6d5ca63bd289c5f9815c800f01b6

## Implemented
- Bounded desktop local source/permission records, candidate and export listings; search, filtering and pagination. Typed native commands and React library views.
- Candidate excerpt with current eligibility, review revision guard and explicit source-segment review assertion; existing approval checks retained. Export integrity verification.
- Six Python tests; no migration.

## Validation
- CI 47551366795 passed all four Windows/Linux Python 3.12/3.13 jobs: 255 discovered, 251 passed, four native skips per job.
- Current 261-test suite awaits CI. Native Rust/React build and IPC unverified.
- Source permission labels are historical; excerpts not video playback. Review requires separate source review; no proof of user playback. Large-file hashing may exceed native 10-second bridge deadline. Verification is point-in-time; dynamic crop provenance verification gaps remain. No permission editing, export reconciliation, playback, publishing or continuous workers.

## Next
1. Verify CI and address regressions.
2. Add source permission management with explicit evidence and safe file selection; improve native validation.
3. Continue segmented transcription, feature registry and continuous scheduling.
