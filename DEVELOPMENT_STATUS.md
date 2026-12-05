# Development status

Date: 2026-12-05
Version: 0.1.0-dev
Branch: main
Prior baseline: bbd8de0d67fb0f5471493ba5a7ee4341d3b43807

## Implemented
- W012 schema 21 internal opt-in long-window cache with scoped identity and current permission checks, validated payload reference, hit/miss accounting, non-destructive retention CLI. Five tests, migration/backup updates.
- W011 Windows correction: direct path lstat instead of DirEntry.stat for descriptor identity comparison. Preserve regular-file, size, mtime and content checks.

## Validation
- CI 47556180755: Linux 346 passed/four skips each; Windows 342 passed/four errors/four skips each. Latest correction awaits CI.
- Current 355-test suite awaits CI. Native inference and desktop pending.
- Cache requires trusted caller runtime fingerprint, not verified production runtime. Defaults off, long-window only, no cross-campaign reuse or deletion. Cache report counts stale references, not reclaimable disk bytes.

## Next
1. Verify Windows correction and W012 tests.
2. W013 transcript quality diagnostics, normalization and timing anomaly review.
3. Continue D013 production integration after runtime verification.
