# Development status

Version: 0.1.0-dev
Branch: main
Prior baseline: 13da03a9ca06271eca43fbac70027383cbd1db58

## Implemented
- Cycle 308: recovery Linux CI 47615913098 failed a drift-fixture regression (1091 discovered, one failure, 19 skips Linux 3.13); reset the changed video header before independent audio scenario. Windows recovery pending. Added explicit native track ID comparison against direct MOV tkhd IDs and pure bounded stts payload review. Five tests added. Isolated native command/box dump verified sample timing example, not full harness. New CI pending.

## Next
1. Verify recovery CI; fix regressions first.
2. Locate stts within bounded source sample-table traversal, reject unsupported composition offsets and reconcile exact native counts; keep production disabled.
3. Full native fixture execution, loaded runtime, performance and production admission remain deferred.

NOT RELEASE READY.
