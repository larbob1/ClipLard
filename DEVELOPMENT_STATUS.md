# Development status

Date: 2026-12-05
Version: 0.1.0-dev
Branch: main
Prior baseline: 4a4b326ff51cd48c4604e36b631b983f60815c00

## Implemented
- W006 campaign-scoped source quality preview with stable sort/pagination, historical permission fingerprint duplicate grouping, file metadata checks and explicit desktop refresh. Six tests; no migration.
- W004 Windows regression correction and W005 backend verified.

## Validation
- CI 47554094701 passed all four Linux/Windows Python 3.12/3.13 jobs: 304 discovered, 300 passed, four native skips each.
- Current 310-test suite awaits CI. Native Rust/React/IPC unverified.
- Audit checks up to 25 registered paths with cooperative five-second metadata check budget; no new byte fingerprints, no directory discovery, no actual deduplication or writes. Matching size/mtime is not proof of unchanged content. Historical groups may contain changed/missing/revoked files. No live providers or publishing.

## Next
1. Verify CI, correct regressions.
2. W007 permission lifecycle (structured evidence, expiry, impact and attribution manifest).
3. Continue independent backlog.
