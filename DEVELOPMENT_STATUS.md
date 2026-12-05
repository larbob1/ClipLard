# Development status

Date: 2026-12-05
Version: 0.1.0-dev
Branch: main
Prior baseline: 04d06ed0dc1308986bc00cfdb59bd1d821d51e59

## Implemented
- Schema v16 opt-in approved-candidate render scheduling, explicit existing output folder, fixed profile, optional NVENC fallback, rotating bounded scan, stable output name, atomic task and workflow record, progress listing.
- Disabled policy blocks queued automatic task claims; manual approval preserved. Six tests and backup/migration updates.

## Validation
- CI 47549234598 passed four Windows/Linux Python 3.12/3.13 jobs: 217 discovered, 213 passed, four native skips each.
- Current 223-test suite awaits CI. No local execution claimed.
- Fixed profiles only; dynamic needs explicit plan. One automatic run per candidate, no automatic requeue after cancellation. Already running work is not cancelled by policy change. Existing direct manual commands may still race but exclusive journal/export guards remain. No continuous service, discovery-to-transcribe automation, actual inference or publishing. Highlight-stage blocked scan fairness remains open.

## Next
1. Verify CI, fix regressions.
2. Add permission-bound automatic discovery-to-transcription scheduling and improve highlight-stage fairness.
3. Continue segmented transcription, feature registry, desktop integration and native validation.
