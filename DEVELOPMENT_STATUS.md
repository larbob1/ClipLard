# Development status

Date: 2026-12-05
Version: 0.1.0-dev
Branch: main
Prior baseline: ad28590b61e2f322f3f60b7bed238a34bd6aba08
Milestone: foundation remains open; local eligibility and processing preparation.

## Implemented
- Existing SQLite storage/settings/backup, campaign controls, local discovery, durable queue, offline metadata parsers/import and retention preview, status contract v2, mock publishing and unverified desktop shell.
- Schema v7 local processing permission assertions with fingerprint, expiration and revocation.
- Explicit permission record/check/revoke CLI. Recording requires a human review confirmation flag and non-secret evidence reference.
- Verified input context manager: resumed campaign, permission check, bounded copy, digest verification, second policy/permission check and temporary cleanup. Seven new synthetic tests.

## Validation
- CI run 47543373958 at ad28590b61e2f322f3f60b7bed238a34bd6aba08 passed all four Linux/Windows Python 3.12/3.13 jobs (67 tests).
- Current 74-test suite awaits CI; no local execution claimed.
- Snapshots are not OS sandboxing; abrupt termination may leave temporary files. No decoder or AI worker integrated; permission must be checked again before output commit. Real media rights not granted by development.
- Native desktop, live provider access, retention cleanup, continuous scheduling, and feature registry remain open.

## Next
1. Verify CI and fix failures.
2. Add FFprobe/FFmpeg local media inspection and extraction contracts with mocked subprocess tests and explicit trusted tool paths.
3. Develop local transcription interfaces and synthetic transcript fixtures before real model integration.
4. Continue external source configuration, scheduler coordination and native desktop gates.

No real media permissions recorded, accounts connected or publishing enabled.
