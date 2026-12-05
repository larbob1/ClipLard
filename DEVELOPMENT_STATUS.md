# Development status

Date: 2026-12-05
Version: 0.1.0-dev
Branch: main
Prior baseline: fc8c0281c28e8036fb43a2f8bbc629c7192f3056

## Implemented
- Existing local campaign/discovery/queue, metadata, permissions, verified snapshots, FFprobe inspection, PCM extraction and unverified desktop foundation.
- Schema v8 transcript storage; validated millisecond segments and optional words, explicit provider/model and simulated provenance, bounded audio coverage, fixture provider.
- One-shot backend orchestration from verified input to audio to injected provider; permission recheck before transcript storage. Eight synthetic tests; updated backup and migration fixtures.

## Validation
- CI run 47543859779 at 3fcc2de84228fa719e699b13de611711a27a3cd7 passed all four Linux/Windows Python 3.12/3.13 jobs (82 tests).
- Current 90-test suite awaits CI. No local execution claimed this cycle.
- Prior native Linux command smoke evidence: FFmpeg 7.1.5, synthetic 2-second MP4 160x90/25 FPS, 32000 bytes one-second PCM. Native Python and Windows decoder integration unverified.
- No real speech inference, model installation, full-duration audio segmentation, durable transcription worker or output retrieval UI. Transcript prefix only; final hash holds writer lock. Private transcript retention and revocation handling outstanding.

## Next
1. Verify CI and resolve failures.
2. Add optional local-only Faster-Whisper adapter using an explicitly installed model directory and mock inference tests.
3. Add native synthetic pipeline smoke tests, chunked extraction and transcript retrieval/eligibility gates.
4. Continue scheduler coordination, external providers, feature registry and native desktop gates.

No real media permissions granted, external accounts connected or publishing enabled.
