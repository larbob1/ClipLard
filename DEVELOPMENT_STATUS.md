# Development status

Date: 2026-12-05
Version: 0.1.0-dev
Branch: main
Prior baseline: 4e93c361aa5be7bdd2e1c0127bb3fb0c82d9d8bf

## Implemented
- Cycle 168: cycle 167 Linux Python 3.13 CI job 145871724939 ran 824 tests, 815 passed, nine skipped; expanded stale-crop and ambiguous payload regressions passed. Linux 3.12 passed, Windows pending; cycle 166 three jobs passed, fourth pending at inspection. Extracted internal SQL routing builder and shared guarded negative predicate wrapper, preserving bound parameters and full Python/atomic claim validation. Added opt-in select_task scan_windows (1..4, 200..800 candidates) with one ordered cursor and no persisted cursor or queue mutation; default next_task/automation remain 200. Added synthetic 405-record regression for ordered continuation, early stop, cap, invalid budgets and read-only behavior. New CI pending; explicit option not wired into normal dispatch, so default same-device folder/damaged-payload starvation still possible. SQL may scan more rows; no wall-time claim, schema/dependency/permission/native changes.

## Next
1. Verify cycle 168 CI and correct regressions.
2. Review bounded continuation integration and synthetic workload costs; retain explicit worker policy and resource limits.
3. N001/native validation and existing approval gates remain outstanding.

NOT RELEASE READY.
