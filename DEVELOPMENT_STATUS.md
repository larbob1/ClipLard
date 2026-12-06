# Development status

Version: 0.1.0-dev
Branch: main
Prior baseline: 9d6606f1839d48d5417b0dc34d9edbbb3f772614

## Implemented
- Cycle 309: cycle 308 Linux CI 47616163202 passed both jobs (1096 discovered, 1077 passed, 19 skips Linux 3.13); Windows pending at inspection. Older recovery CI failed all four jobs. Staged optional bounded direct sample-table timing review with expected sample/tick/delta, stsz extent/count, ctts rejection and separate digest; five tests. Actual isolated generated MOV box dump checked hierarchy/runs, not full native harness. New CI pending.

## Next
1. Verify CI and Windows recovery, correct regressions first.
2. Compose optional sample timing expectations derived from native audio sample and video frame aggregates into source-bound final review, version digest and test rejection paths.
3. Native fixture execution, sample byte/chunk coverage, loaded runtime, performance and production admission remain deferred.

NOT RELEASE READY.
