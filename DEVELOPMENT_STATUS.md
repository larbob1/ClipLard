# Development status

Date: 2026-12-05
Version: 0.1.0-dev
Branch: main
Prior baseline: 0cb66effb9ffcb1b01fc40dc76ed1e597e7bda5c

## Implemented
- Existing discovery, campaigns, local eligibility, durable discovery jobs, media tools, transcript storage and optional Faster-Whisper adapter.
- Deterministic highlight previews; schema v9 persistent clip candidates with transcript/source digests, score and configuration provenance.
- Exact-window deduplication within a transcript/method, explicit local-render review (pending/approved/rejected), campaign-scoped listing and current eligibility checks before approval or approved candidate retrieval.
- Seven new synthetic regression tests; backup validation and migration fixtures updated.

## Validation
- CI run 47544607495 at 0cb66effb9ffcb1b01fc40dc76ed1e597e7bda5c passed all four Linux/Windows Python 3.12/3.13 jobs (105 tests).
- Current 112-test suite awaits CI. No local execution claimed.
- No actual video rendering, automatic approval, publication or real model inference. Deduplication is within transcript/method only; semantic/cross-transcript duplicate handling remains open. Approval is local rendering review, not publication permission. Hashing under writer lock remains a performance limitation.

## Next
1. Verify CI and fix regressions.
2. Implement verified temporary clip rendering and output validation, with no overwrite and no live publishing.
3. Add native synthetic renderer smoke tests and persistent clip output provenance.
4. Continue segmented transcription, semantic local highlight analysis, resource controls, external providers, feature registry and native desktop validation.

No real permissions granted, models downloaded, live accounts connected or publishing enabled.
