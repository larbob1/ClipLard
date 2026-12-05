# Development status

Date: 2026-12-05
Version: 0.1.0-dev
Branch: main
Prior baseline: 35f231095a30e24a9d02055a8fae8f46b12fd9b3
Milestone: foundation remains open; independent 0.2–0.4 backend work.

## Implemented
- Existing local CLI, SQLite migrations, settings, backup/restore, campaign preferences, diagnostic events, mock providers and unverified desktop shell/bridge.
- Schema v4: campaign-specific local source configuration, disabled defaults, filename keyword include/exclude, source enable/disable, campaign candidate deduplication and run history.
- Explicit one-shot discovery tick; due checks respect enabled sources, pause state, automation mode and configured intervals. No daemon, network acquisition or publication.
- Six new regression tests; updated migration fixture and backup validation.

## Validation
- Previous CI run 47541876272 at 35f231095a30e24a9d02055a8fae8f46b12fd9b3 passed all four Linux/Windows Python 3.12/3.13 jobs (29 tests).
- Current suite of 35 tests awaits CI. No local execution claimed.
- Native desktop, automatic backups, older-schema restore, resource enforcement, creator metadata filters and continuous scheduler remain outstanding.

## Next
1. Verify latest CI and fix regressions.
2. Implement persistent job/lease infrastructure and bounded scans; separate scheduling and execution.
3. Add metadata-only official discovery adapters with mock tests, and creator filters.
4. Complete feature registry and native validation when available.

No live accounts accessed or publishing enabled.
