# Development status

Version: 0.1.0-dev
Branch: main
Prior baseline: c205403addbd720a3ac197243420bcae096f42c6

## Implemented
- Cycle 310: cycle 309 Linux CI 47616434210 passed both jobs (1101 discovered, 1081 passed, 20 skips Linux 3.13). Combined schema 4 requires direct sample timing matched against native audio sample and video frame aggregates, exact media ticks, IDs and final edit identity; sample timing digest bound. Four new tests and updated fixtures. New CI pending. Full native harness not executed; no production worker, database migration or authority change.

## Next
1. Verify CI; correct regressions first.
2. Stage bounded sample-size/chunk-offset and sample-to-chunk mapping review, including data reference constraints; keep native acceptance separate.
3. Native fixture execution, loaded runtime, performance and production admission remain deferred.

NOT RELEASE READY.
