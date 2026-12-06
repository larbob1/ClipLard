# Development status

Version: 0.1.0-dev
Branch: main
Prior baseline: e040a0cc13ae75c533cca3a46197987497be3b84

## Implemented
- Cycle 321: cycle 320 desktop CI 47619303600 succeeded; no Python workflow for its frontend/docs-only diff. Cycle 319 Python CI 47619014380 passed all four jobs (Linux 3.13: 1140 discovered, 1118 passed, 22 skipped). Added advisory Dashboard onboarding using global counts, shared navigation, all-page stored-status refresh, visible campaign IDs, and connected Schedule to existing read-only scheduler/calendar panels. Seven isolated navigation assertions wired into both runners; new CI pending. No new commands, permissions, schema, worker execution or live publishing.

## Next
1. Review cycle 321 CI, correct regressions first.
2. Improve campaign selection in existing read-only review panels and avoid manual identifier transcription where practical.
3. Native desktop/media acceptance, inference, hardware performance and production admission remain deferred.

NOT RELEASE READY.
