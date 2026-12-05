# Development status

Date: 2026-12-05
Version: 0.1.0-dev
Branch: main
Prior baseline: 2da0aaefacd4b1a904d6e7b69e059966e12762a7

## Implemented
- Fixed desktop library test helper shadowing (three errors in prior CI).
- Desktop source permission detail, explicit record/renew/revoke and current file eligibility check. Campaign-bound opaque source IDs, exact path displayed only on explicit detail, revision guard, bounded stdin evidence, optional expiry. Six new tests. No migration.

## Validation
- CI 47551741831 failed all four environments: 261 discovered, 254 passed, three test errors, four native skips per job. Root cause was test helper name shadowed by string candidate ID; corrected, rerun pending.
- Current 267-test suite awaits CI. Native Rust/React build and IPC runtime remain unverified.
- Source lookup limited to first 100,000 per campaign; 2 GiB record/check limit, 10-second native deadline may be insufficient; CLI fallback. Existing permission assertion is not legal certification. No immediate running-worker termination. No folder management, native playback or publishing.

## Next
1. Verify CI, fix any remaining regression.
2. Add local discovery folder management and safe explicit scans.
3. Continue native build, segmented transcription, feature registry and continuous operation.
