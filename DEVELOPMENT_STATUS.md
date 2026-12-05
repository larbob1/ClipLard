# Development status

Date: 2026-12-05
Version: 0.1.0-dev
Branch: main
Prior baseline: 3d860b6a4c1bf13dfc0dab866730378c00e10738

## Implemented
- Cycle 136 (F013): desktop Analytics campaign cost panel, one-time or saved or no electricity assumptions, UTC window validation, distinct inspection estimates and journaled worker time, strict response checks, one new fixed read-only IPC handler and bounded stdin bridge to current-schema SQLite. No plugin permissions, persisted assumptions, resource sampling, native processing or schema changes. Two Python regression methods plus updated exact IPC inventory; frontend/Rust compilation and native UI unverified. F011 CI 4/4; F012 status below.
- F012 CI 47576133675: tests (ubuntu-latest, 3.13): success; tests (ubuntu-latest, 3.12): success; tests (windows-latest, 3.12): success; tests (windows-latest, 3.13): success.

## Validation
- Two Python tests and updated static IPC guard pending CI. No native build or typecheck.

## Next
1. Verify F012/F013 CI; resolve regressions.
2. F014 database maintenance interface.
3. F015 evidence and tracking consistency.
