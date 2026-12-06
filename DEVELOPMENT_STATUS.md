# Development status

Date: 2026-12-05
Version: 0.1.0-dev
Branch: main
Prior baseline: 46109b6e039d69d10b93d9a7f1ab98274720d32e

## Implemented
- Cycle 191: cycle 190 Linux Python 3.12/3.13 jobs succeeded (run 47589031462); Windows still running at inspection. Added strict TypeScript read-only history contract aligned with long_run_history.py, including request scope, page bounds, exact fields, ordering, duplicate IDs, window counts, coverage and fixed false authorization flags. Standalone strict TypeScript compilation and 45 synthetic assertions passed in isolated Linux sandbox (installed compiler, no downloads); fixture runner wired into optional compiler regression discovery. No IPC handler or UI yet. Corrected stale README schema header to 40. New CI pending; native desktop and inference validation remain deferred under D002/D007/D009/D013.
- Previous cycle: schema 40 experimental attempt evidence and merged journal v2; see prior baseline and changelog.

## Next
1. Verify current and previous CI; fix regressions first.
2. Add fixed read-only IPC history route and campaign-scoped desktop view; then prepare bounded attempt-evidence summary contract.
3. Keep experimental execution and production conversion gated. Batch local dependency provisioning/native validation only with explicit approval; no live publishing.

NOT RELEASE READY.
