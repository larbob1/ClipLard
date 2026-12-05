# Development status

Date: 2026-12-05
Version: 0.1.0-dev
Branch: main
Prior baseline: c6e665102cadabaf357327d5ca74e9ff1d67a236

## Implemented
- Schema v14 persistent explicit transcription and render tasks with fingerprinted requests, priority listing, atomic shared slot claim, permission/review provenance, bounded manual transcription retry, cancellation and explicit stopped-worker recovery. Nine tests; migration and backup validation.
- Render exceptions/interruption require review; never automatically re-export. Transcript completion commits with task state.

## Validation
- CI 47548311926 passed four Windows/Linux Python 3.12/3.13 jobs: 197 discovered, 193 passed, four native skips per job.
- Current 206-test suite awaits CI. No local task execution or native model inference claimed.
- Task work is explicit by ID; no continuous worker, automated stage chaining, retry backoff or review-required release/adoption workflow. Model config chosen at execution. Recovery requires stopped process/children confirmation. Existing standalone direct commands not fully deduplicated with tasks.
- Actual Whisper, NVENC, OpenCV, native desktop and full native media integration remain open.

## Next
1. Verify CI and fix regressions.
2. Add safe review-required task reconciliation against render journal and transcript records; scheduler dispatch and automatic highlight generation.
3. Continue segmented transcription, animated captions, feature registry, desktop and official providers.

No actual rights grants, downloads or publishing.
