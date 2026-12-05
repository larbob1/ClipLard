# Development status

Date: 2026-12-05
Version: 0.1.0-dev
Branch: main
Prior baseline: 43004f8f3ac39bac5c9e9c9faaa9aac05a5d5ab3

## Implemented
- W040 schema 33 offline publication slots, IANA calendar display, local-day caps, UTC spacing and duplicate reservations, explicit CLI and eight tests.
- W039 Linux 3.12 CI 47565034142: 558 discovered, 551 passed, seven skipped; final matrix checked separately.

## Validation
- Current CI pending. Desktop calendar, revisioned scheduling policy, cancellation/reschedule and actual mock outcome execution remain outstanding. No live upload or background publication.

## Next
1. Verify schema 33 CI and correct regressions.
2. W041 mock publication reconciliation.
