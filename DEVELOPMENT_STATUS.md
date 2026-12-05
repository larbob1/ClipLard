# Development status

Date: 2026-12-05
Version: 0.1.0-dev
Branch: main
Prior baseline: bcab66666223988e2e50eba8744989b2c5507e63

## Implemented
- W020 fixed crop-plans-list dispatch, added opt-in invalid/stale listing, exact stored-plan provenance checks at journal creation, verification and adoption, malformed orientation guards and four regression tests. No schema changes.
- W019 CI 47558164686 passed all four jobs; Linux Python 3.12: 407 discovered, 403 passed, four skips.

## Validation
- W020 CI pending. Native FFmpeg interpolation and hardware validation remain outstanding. Existing dynamic rendering filter unchanged. Strict candidate eligibility still required to list plans; invalid rows never become usable.

## Next
1. Verify CI and correct regressions.
2. W021 automatic crop planning.
3. Continue independent backlog.
