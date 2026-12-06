# Development status

Date: 2026-12-05
Version: 0.1.0-dev
Branch: main
Prior baseline: b332e13efc051985434d058a50f59d365476b797

## Implemented
- Cycle 187: cycle 185 both Windows jobs failed with executable stat cross-API mismatch (Python executable; 851 tests, one failure, one error, 12 skips on 3.13), cycle 186 Linux Python 3.13 CI job 145886979439 ran 852 tests, 842 passed, ten skipped; experimental worker mocked regression passed, both Linux jobs passed, Windows pending at inspection. Prioritized Windows fingerprint compatibility: compare size/mtime across Windows path/descriptor APIs, preserve full within-API stability checks, strict POSIX cross-API identity, bounded byte digest and path resolution recheck. Root cause hypothesis based on traceback, actual Windows correction pending CI; not hostile-filesystem proof. Added regression for cross-API representations. D013 adds long-transcription-highlights advisory read-only CLI sharing deterministic existing scorer with validated complete merged journals, absolute timestamps beyond 600 seconds, explicit simulation label, no legacy conversion/candidate persistence or authorization. Added synthetic long-journal CLI regression for >600s offsets, incomplete/scoped/revoked runs and no writes. New CI pending. Actual native inference, persistent downstream lineage, GUI and full runtime provenance remain deferred. No Codex session or installation.

## Next
1. Verify cycle 187 CI, especially Windows fingerprint compatibility; correct remaining failures first.
2. Improve experimental worker lifecycle/status reporting and plan durable long-transcript candidate provenance without weakening legacy validation.
3. Batch local dependency provisioning/native validation only with explicit approval; no live publishing.

NOT RELEASE READY.
