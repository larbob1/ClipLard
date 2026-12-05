# Development status

Date: 2026-12-05
Version: 0.1.0-dev
Branch: main
Prior baseline: 055975671be9b19e08a6c473138c3a291ab05d95

## Implemented
- W021: schema 23 opt-in crop generation policies, bounded automatic scheduling and CPU worker integration, CLI task controls, matching-model/interval render linkage and queued dynamic policy fencing. Five regression tests and migration fixtures updated.
- W021 schema 22 CI 47558946845 passed all four jobs; Linux Python 3.12: 422 discovered, 418 passed, four skips.

## Validation
- Current CI pending. Synthetic/mock only; no native detector, actual media or hardware validation.
- D016 remains open for desktop controls and native end-to-end validation. No background daemon added. Obsolete queued tasks require explicit cancellation, and failed automatic tasks are not recreated.

## Next
1. Verify schema 23 CI; fix regressions.
2. W022 split-screen and blurred-background layout options.
