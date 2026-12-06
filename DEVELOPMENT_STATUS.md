# Development status

Date: 2026-12-05
Version: 0.1.0-dev
Branch: main
Prior baseline: e7102cb98fa22371d4591ec0a0164eeed18f828e

## Implemented
- Cycle 237: cycle 235 CI 47598604965 all four Python jobs passed (Linux 3.13: 906 tests, 896 passed, ten skipped); cycle 236 run not visible at inspection. Added two fixed read-only native IPC routes for advisory caption pages and transient correction previews. Native identity/page/byte gates, private UTF-8 stdin, unchanged raw JSON, replay and replacement snapshots before invoke, and awaited frontend digest verification. Updated exact IPC inventory and static regression coverage. Source-level validation; new CI and native compilation pending. No UI, persistence, permission or publishing changes.
- Prior cycle: strict caption text page/patch contracts and independent revision/unchanged cue digests.

## Next
1. Verify CI and resolve regressions.
2. Implement transient caption correction UI with explicit load, page/revision pinning, stale response fencing and no persistence.
3. Persistent revisions and timing edits require separate design. Native validation and production conversion remain gated.

NOT RELEASE READY.
