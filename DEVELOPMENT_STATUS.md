# Development status

Date: 2026-12-05
Version: 0.1.0-dev
Branch: main
Prior baseline: ce2f057af7c0dc7f1bea01cf467acd44761d6278

## Implemented
- Cycle 170: cycle 169 Linux Python 3.13 CI job 145872765017 ran 826 tests, 817 passed, nine skipped; 205-folder-blocker automatic continuation regression passed. Linux 3.12 passed, Windows pending at inspection; cycle 168 three jobs passed, fourth pending. Consolidated automatic rendering and enabled crop-generation policy into one joined snapshot; matching dynamic policy path drops from four explicit SELECTs to three with generation enabled, from two to one with generation disabled. Atomic claim decodes already loaded row instead of reselecting it; existing BEGIN IMMEDIATE, ownership, admission, plan checks unchanged. Added two query-count regressions including EXPLAIN QUERY PLAN on joined policy SQL (no fixed plan text or latency threshold). New CI pending; query counts derived from code, not measured latency or full workload benchmark. No schema/index, scan limit, dependency, permission or worker execution changes.

## Next
1. Verify cycle 170 CI and correct regressions.
2. Review scheduler query-plan evidence and remaining repeated campaign progress aggregation; avoid schema/index changes without measured evidence.
3. N001/native validation and existing approval gates remain outstanding.

NOT RELEASE READY.
