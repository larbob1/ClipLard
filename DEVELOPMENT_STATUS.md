# Development status

Date: 2026-12-05
Version: 0.1.0-dev
Branch: main
Prior baseline: d6b0b546197b8d6675fc17847b0d22bc91bec050
Milestone: foundation open; independent backend work through local discovery queue.

## Implemented
- Existing CLI, SQLite storage/settings/backup, campaigns, local source discovery, diagnostics, mock providers, unverified desktop shell and status bridge.
- Schema v5 durable local discovery jobs, active-job deduplication, priority ordering, expiring lease tokens, bounded retries, expired lease recovery and queued cancellation.
- Explicit enqueue, list, recover, cancel and one-shot worker commands. Worker claims persist before execution; scan and completion are transactional. Recheck campaign policy at execution.
- Nine new regression tests; updated schema migration fixtures and backup validation.

## Validation
- Prior CI run 47542156149 at d6b0b546197b8d6675fc17847b0d22bc91bec050 passed all four Linux/Windows Python 3.12/3.13 jobs (35-test suite).
- Current 44-test suite awaits CI; no local execution claimed.
- Queue supports only local metadata discovery. No background daemon, lease renewal, bounded scan batches, dashboard queue counts, remote publication retries or processing workers. Direct scan commands remain separate; do not mix with queued work concurrently. Native desktop and other deferred gates remain open.

## Next
1. Verify CI and fix regressions.
2. Separate bounded discovery scanning from writer transactions, add worker heartbeat and scheduler coordination.
3. Implement metadata-only official discovery adapters and creator filters; mock external access.
4. Complete feature registry, native testing and remaining storage work.

No live accounts accessed or publishing enabled.
