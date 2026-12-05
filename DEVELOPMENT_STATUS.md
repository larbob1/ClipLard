# Development status

Date: 2026-12-05
Version: 0.1.0-dev
Branch: main
Prior baseline: 42f734aa2066c353f89c08156428c6109994eef2
Milestone: foundation remains open; independent 0.2.0 and 0.3.0 backend work.

## Implemented
- Python CLI, local candidate discovery, SQLite storage and rights invalidation.
- Versioned dashboard, Tauri/React shell, fixed status bridge (native runtime unverified).
- Structured diagnostics, local/mock discovery adapters, preview-only mock publisher.
- Resource preferences, transactional schema migration, non-overwriting backup and restore.
- Schema v3 and persistent campaign create/list/edit/duplicate/pause/resume; campaigns default to manual and paused, mode changes pause, copies reset to manual/paused.
- Campaign configuration only; no scheduler, worker, account authorization or publishing side effects.

## Validation
- CI run 47541650986, baseline 42f734aa2066c353f89c08156428c6109994eef2: four successful Linux/Windows Python 3.12/3.13 jobs, covering the previous 22-test suite.
- Seven new campaign regression tests added; execution pending.
- Native desktop, resource enforcement, automatic backups, old-schema backup restore and campaign UI remain unverified or unimplemented.

## Next
1. Verify new CI and fix failures.
2. Add independent campaign source configuration and discovery schedules.
3. Add durable discovery jobs and local discovery history.
4. Complete feature registry and native desktop validation when available.

No accounts connected or live publishing enabled.
