# Development status

Date: 2026-12-05
Version: 0.1.0-dev
Branch: main
Prior baseline: 95679af508466cf0737ae85c8b476ac44b7761b1

## Implemented
- Existing database, campaigns, discovery, queue, metadata, local eligibility, verified inputs, decoder and transcript foundations.
- Optional local Faster-Whisper adapter with complete local assets, lazy import/loading, local_files_only, CPU/CUDA settings, language detection or override, word timestamps, strict timestamp validation and explicit transcribe-local CLI.
- Six mocked adapter tests; no package or model installation. No schema change.

## Validation
- CI run 47544142236 passed all four Linux/Windows Python 3.12/3.13 jobs (90 tests).
- Current 96-test suite awaits CI; no real inference performed.
- D009 tracks actual inference/dependency/runtime validation. User-supplied model label is not a verified revision. No OS network isolation, inference timeout/cancellation, complete duration segmentation or automatic transcription worker.
- Native desktop and full native decoder integration remain unverified.

## Next
1. Verify CI and fix regressions.
2. Implement transcript retrieval with permission checks and simulated-output exclusion from production processing.
3. Add bounded segmented audio coverage and local highlight selection foundation.
4. Continue scheduler, external metadata providers, feature registry and native testing.

No actual rights grants, live accounts, publishing or model downloads.
