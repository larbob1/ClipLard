# Development status

Date: 2026-12-05
Version: 0.1.0-dev
Branch: main
Prior baseline: 5f8f389fb2e4b65e8a944ce3ad1d8d2046ed2be7

## Implemented
- Schema v17 opt-in local discovery-to-transcription scheduling, rotating permission scan, current permission/content/size checks, duplicate prevention and atomic task/run linkage.
- Automatic transcription claims gated by policy/mode; highlight scan prioritizes fewer unsuccessful visits to rotate past blocked windows.
- Seven tests and migration/backup updates.

## Validation
- CI 47549534691 passed all four Windows/Linux Python 3.12/3.13 jobs: 223 discovered, 219 passed, four native skips each.
- Current 230-test suite awaits CI; no actual local inference or media execution claimed.
- One automatic run per permission fingerprint, no automatic requeue after cancellation. Direct transcript check conservatively suppresses repeat work, including short-prefix transcripts. Prefix up to 600 seconds. Scheduling is one-shot, not a continuous service; model settings supplied at worker execution. No remote acquisition, approval bypass or publishing.

## Next
1. Verify CI and fix regressions.
2. Build bounded unified local workflow tick and durable progress dashboard; keep manual approval.
3. Continue segmented transcription, feature registry, desktop integration and actual native validation.
