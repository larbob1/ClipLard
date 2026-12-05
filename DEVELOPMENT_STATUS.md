# Development status

Date: 2026-12-05
Version: 0.1.0-dev
Branch: main
Prior baseline: 9f1e235402390e0cf6f0edea2dee7213a776d423

## Implemented
- W034 schema 28 explicit queue-only supervisor, durable state and revision-controlled transitions, keyset campaign rotation, exclusive ownership, boundary stop and interrupted recovery, CLI and eight tests; migration and backup fixtures updated.
- W033 Linux 3.12 CI 47562632852: 512 discovered, 505 passed, seven skipped; final matrix checked separately.

## Validation
- Current CI pending. Background loop, worker dispatch and native lifecycle remain D025. Supervisor stop is a dispatch boundary, not a process kill. Recovery requires confirmed stopped supervisor and does not clear downstream reservations.

## Next
1. Verify schema 28 CI and correct regressions.
2. W035 scheduler configuration.
