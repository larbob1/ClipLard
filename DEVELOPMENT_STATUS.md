# Development status

Date: 2026-12-05
Version: 0.1.0-dev
Branch: main
Prior baseline: 4dcd1abd2d71667aaf285c49adb7a5433d8d64fe

## Implemented
- Cycle 132 (F009): existing-schema read-only export-quality-review CLI with campaign-scoped candidate/review and recorded permission/source digest comparisons, profile/metadata checks, stored crop/caption payload fingerprint and approval metadata status, candidate lineage counts and capped duplicate record counts. Optional explicit output-only hash for finalized bounded exports, no decoder, source hash, caption recompile, recovery, publication or task creation. Decoded QC not recorded persistently; timeline/branding export links unavailable. Four new regression methods pending CI. F007 CI 4/4; F008 CI status below.
- F008 CI 47575151778: tests (windows-latest, 3.13): success; tests (ubuntu-latest, 3.12): success; tests (windows-latest, 3.12): success; tests (ubuntu-latest, 3.13): success.

## Validation
- Four new Python regression methods pending CI. No native decoding, user database access or schema changes.

## Next
1. Verify F008/F009 CI and correct regressions.
2. F010 scheduler readiness diagnostics.
3. F011 metadata revision draft preview.
