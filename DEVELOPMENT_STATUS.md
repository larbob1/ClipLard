# Development status

Version: 0.1.0-dev
Branch: main
Prior baseline: a4d5d571195db376874fe0fac84a7fbbb9a157c8

## Implemented
- Cycle 314: cycle 313 Linux CI 47617496914 passed both jobs (1124 discovered, 1102 passed, 22 skips Linux 3.13). Combined schema 5 requires direct local-reference and paired chunk-layout evidence, reconciles exact IDs/counts and bounded bytes, binds layout digest. Three new tests and updated synthetic fixtures. New CI pending. No native tool run, production worker, database migration or authority change.

## Next
1. Verify CI; correct regressions first.
2. Stage independent early container reference/layout preflight before native frame probes, retaining final reconciliation.
3. Run full native fixture harness when available; codec payload semantics, loaded runtime, performance and production admission remain deferred.

NOT RELEASE READY.
