# Development status

Date: 2026-12-05
Version: 0.1.0-dev
Branch: main
Prior baseline: 8edd1071e60d38ee472c122241240381cca38df5

## Implemented
- Cycle 205: cycle 203 all four CI jobs passed; cycle 204 both Linux jobs passed, Windows pending at inspection. Added explicit long-transcription-clip-lineage read-only CLI requiring review/proposal digests and optional expected lineage digest. Digest comparison does not change manifest identity; matched flag is outside the hashed manifest. Added regression fixtures for fresh/matching/invalid/stale lineage, changed transcript review, CLI read-only path and byte-preserved database. Source verification only; new CI pending. No production storage or conversion, native validation or publication authorization.
- Prior cycle: internal clip-local projection and lineage manifest.

## Next
1. Verify CI and fix regressions.
2. Add strict desktop lineage response contract and exact scope/timestamp/fingerprint consistency fixtures.
3. Plan separate durable lineage storage and downstream consumers; preserve source-prefix transcript semantics and production gating.

NOT RELEASE READY.
