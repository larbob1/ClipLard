# Development status

Date: 2026-12-05
Version: 0.1.0-dev
Branch: main
Prior baseline: 82ad546c7ea8c4c18b097415ead98d0843c9c0d6

## Implemented
- Cycle 172: cycle 171 Linux 3.13 CI job 145873800859 ran 830 tests, 821 passed, nine skipped; progress 19->11 and desktop 14->13 SELECT regressions passed. Linux 3.12 passed, Windows pending; cycle 170 all four passed. Local synthetic SQLite 3.46.1 in-memory benchmark (100k sources, 100k jobs, simplified representative tables, source primary-key index and jobs_ready index, seven timed iterations after two warmups): existing scalar counts median 13.473 ms, source conditional aggregate only 14.545 ms, both conditional aggregates 22.842 ms; equal results and EXPLAIN QUERY PLAN showed existing jobs_ready covering index searches. Retained existing dashboard query rather than introduce measured synthetic slowdown; these are not production measurements. Extracted common next_campaign lookup using lazy COALESCE keyset/wraparound scalar subqueries, one SQL statement instead of up to two; dispatch and readiness share identical ordering, existing transaction and eligibility checks unchanged. Added wraparound/readiness/dispatch/no-campaign regression. New CI pending; no schema, index, dependency, permission or live worker changes.

## Next
1. Verify cycle 172 CI and correct regressions.
2. Review remaining repeated readiness reservation counts and schedule evaluation queries; use measured evidence rather than wider scans.
3. N001/native validation and existing approval gates remain outstanding.

NOT RELEASE READY.
