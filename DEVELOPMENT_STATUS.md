# Development status

Date: 2026-12-05
Version: 0.1.0-dev
Branch: main
Prior baseline: f401132db0ddda0ae24a5164eff088d252115a66

## Implemented
- W021 partial: opt-in dynamic rendering using latest persisted valid crop plan, ID/digest pinning, explicit encoder fallback, dynamic policy fencing and four regression tests. No migration.
- W020 CI 47558401487 passed all four jobs; Linux Python 3.12: 411 discovered, 407 passed, four skips.

## Validation
- Current CI pending. Automatic crop generation, durable generation worker, and recovery remain open (D016); no live detector inference or native renderer testing. Fixed-layout defaults preserved.

## Next
1. Verify CI and correct regressions.
2. Continue W021 persistent generation task design/implementation, or W022 independent layout work if blocked.
