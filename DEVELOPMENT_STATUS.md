# Development status

Date: 2026-12-06
Version: 0.1.0-dev
Branch: main
Prior baseline: 931882a581677616842c5dcf0588062cb60adfb8

## Implemented
- Cycle 291: cycle 290 Linux CI 47611607172 passed both jobs (996 tests, 984 passed, 12 skips Linux 3.13 including native fixtures). Direct isolated FFmpeg 7.1.5 timing experiments exposed sample-count and sequential-slice discrepancies after resampled seeks. Added independent analytic marker timeline and fixed four-profile bounded timing diagnostic with actual stream origin validation and six regression cases including optional native. Production extraction unchanged. New CI pending; direct experiment is not full harness/owner acceptance. Schema 45 unchanged; no production authority.

## Next
1. Verify Python CI and optional native outcomes.
2. Investigate bounded sequential resampling reference strategy, exact sample alignment and resource cost; do not relax production extraction constraints or imply general seek verification.
3. Loaded-runtime capture, strict compiler/React/Tauri checks, native inference and media acceptance, production admission and rendering remain deferred.

NOT RELEASE READY.
