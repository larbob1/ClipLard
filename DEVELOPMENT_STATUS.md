# Development status

Date: 2026-12-05
Version: 0.1.0-dev
Branch: main
Prior baseline: 8a0cc2ae7679b98f84e5ec0c36126ee4aac2b637

## Implemented
- Cycle 127 (F005): reused permission lifecycle aggregates inside existing read snapshot for desktop permission detail, 30-day campaign warnings and source-scoped related record counts, fixed-state inspection totals across pages, strict frontend response validation and read-only UI explanations. Two regression methods cover scope, no file fingerprint/probe or mutation, and history pagination. Existing IPC names/permissions and schema unchanged. Counts omit other worker types/downstream records and do not authorize processing or publication. CI pending; frontend/native validation outstanding.

## Validation
- Two new Python regression methods pending CI; F003 static guards 4/4. No native build or runtime test.

## Next
1. Verify CI; correct regressions.
2. F006 long transcription launch readiness.
3. F007 timeline revision render preflight.
