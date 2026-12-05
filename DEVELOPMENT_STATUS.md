# Development status

Date: 2026-12-05
Version: 0.1.0-dev
Branch: main
Prior baseline: 391b1907414ed824ad316ba63e44b94414b106a6

## Implemented
- W036 campaign desktop workflow panel, revision-checked existing policy setters, explicit confirmation, fixed bridge, aggregate read-only progress and readiness preview; seven backend tests. No migration.
- W035 CI 47563239239 passed all four jobs; Linux Python 3.12: 528 discovered, 521 passed, seven skipped.

## Validation
- Current backend CI pending. Native desktop build and interactive smoke not performed. Crop policy remains CLI-only; no actual tick execution via desktop. D007 updated.

## Next
1. Verify CI and correct regressions.
2. W037 persistent activity diagnostics.
