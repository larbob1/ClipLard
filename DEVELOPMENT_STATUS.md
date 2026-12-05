# Development status

Date: 2026-12-05
Version: 0.1.0-dev
Branch: main
Prior baseline: 26526e485be6fa950863403413d24de74a694c82

## Implemented
- W001 campaign-scoped folder pages, explicit registration of existing absolute folders, keyword filter editing and enable/disable controls with revision checks.
- New sources disabled, edits require disabled source without queued/running jobs. No scans, rights grants or file deletion. Seven backend regression tests added, no migration.

## Validation
- CI 47552126091 passed all four Windows/Linux Python 3.12/3.13 jobs: 267 discovered, 263 passed, four native skips each.
- Current 274-test suite awaits CI. Native Rust/React and IPC remain unverified.
- Folder entry uses typed path, no native picker; prior discovered records remain after filter changes. Desktop scans/history still pending. No account activity or publishing.

## Next
1. Verify CI; record W001 evidence and retain native gate.
2. W002 resource-aware bounded manual scans and history.
3. Continue independent backlog, deferring approval/environment blockers.
