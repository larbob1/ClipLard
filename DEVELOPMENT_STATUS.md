# Development status

Date: 2026-12-05
Version: 0.1.0-dev
Branch: main
Prior baseline: e6a81bcadda6280de8e047b5d0454cc0ae0a8498

## Implemented
- Cycle 157: cycle 156 Linux Python 3.13 job 145865374727 ran 805 tests, 796 passed, nine skipped; mixed-state scheduler regression explicitly passed. Both Linux jobs passed; Windows pending at inspection. Cycle 155 all four matrix jobs passed. Consolidated discovery enqueue eligibility into a single SQL selection under existing caller-owned transaction, sharing the due-source predicate while keeping standalone due-source behavior intact. Active queued/running jobs (including expired leases) and recent terminal failures remain excluded; exact cooldown equality remains eligible, ordered by source ID. Eliminates up to two Python SQL lookups per due source; no measured latency claim. Added mixed fixture tracing one SELECT and checking scope, disabled sources, history, cooldown equality, deduplication and unchanged existing job policy. New CI pending. No schema, permission, worker execution or dependency changes.

## Next
1. Verify cycle 156/157 CI and correct regressions.
2. Audit task selection and read-only query limits; review queue scaling with synthetic fixtures without changing claim/recovery policy.
3. N001/native validation remain outstanding; preserve existing release and approval gates.

NOT RELEASE READY.
