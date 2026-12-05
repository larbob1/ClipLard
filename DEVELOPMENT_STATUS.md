# Development status

Date: 2026-12-05
Version: 0.1.0-dev
Branch: main
Prior baseline: 4b8a333f4ee202b02d0d0c1c40bd0bb5f17d3e20

## Implemented
- Existing local campaign/discovery/queue, metadata, eligibility, verified input, transcript, highlight, candidate review and CPU MP4 renderer foundations.
- Schema v10 rendered clip records, provenance, media metadata, file fingerprint and durable export journal. Prepared records precede exclusive link; successful exports are finalized, known collisions or pre-link failures marked failed. Ambiguous interruptions remain prepared.
- Campaign-scoped clip listing and file integrity verification separate from current local processing eligibility. Six additional tests; updated backup/migration validation.

## Validation
- CI 47545139517 at 4b8a333f4ee202b02d0d0c1c40bd0bb5f17d3e20 passed all four Linux/Windows Python 3.12/3.13 jobs. Individual job logs show 120 tests discovered, 119 passed, one native renderer test skipped on every job (tools unavailable).
- Current suite 126 tests awaits CI; conditional native test may skip. No local execution claimed this cycle.
- Prepared exports need explicit reconciliation; reserved paths are not automatically released. Prior untracked exports are not imported. Backups do not include video bytes. Filesystem/database commit cannot be made a single atomic transaction; journal exposes ambiguity rather than guessing.
- Vertical profiles, captions, NVENC, actual inference, desktop validation and external live integrations remain open.

## Next
1. Verify CI including native skip status and resolve regressions.
2. Add fixed vertical center-crop and letterbox profiles (1080x1920) with profile-specific QC and provenance.
3. Add caption generation and explicit export reconciliation controls.
4. Continue segmented transcription, semantic highlights, resource monitoring, external providers, feature registry and native desktop gates.

No real permissions granted, media downloaded, accounts connected or publishing enabled.
