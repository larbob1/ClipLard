# Development status

Date: 2026-12-05
Version: 0.1.0-dev
Branch: main
Prior baseline: 91ca224753316a1747b6159bfa3a374333532891

## Implemented
- Cycle 143 (N004): source implementation of read-only Scheduler readiness panel on Campaigns and offline mock calendar on Publishing. One fixed bounded 512-byte stdin IPC route reuses existing-schema scheduler/calendar reports, caps page 0–39, projects daily counts to dates on visible page and retains global day/over-limit totals. Strict response/scope checks, disabled busy controls, accessible status/table. Two Python fixture tests and updated exact IPC/cap inventory. No dispatch, retry, reconciliation, account changes, source/media reads for calendar, plugin permissions or schema changes. CI pending; full TSX/Rust compile and native UI not run.
- N003 CI 47578031619: tests (windows-latest, 3.12): success; tests (ubuntu-latest, 3.12): success; tests (ubuntu-latest, 3.13): success; tests (windows-latest, 3.13): success.

## Next
1. Verify N003/N004 CI and fix regressions.
2. N005 desktop timeline/composition/export previews.
3. N006 expanded integration testing. N001 remains blocked.

NOT RELEASE READY.
