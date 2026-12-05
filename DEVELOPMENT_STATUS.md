# Development status

Date: 2026-12-05
Version: 0.1.0-dev
Branch: main
Prior baseline: 76222b668fd1ab265debef1e7090bca6f9b4ae0c

## Implemented
- Existing campaign/discovery/queue, metadata, local eligibility, verified inputs, decoder, optional local transcription and reviewed clip candidate foundations.
- First explicit approved-candidate renderer with fixed H.264/AAC MP4 profile, bounds, duration/codec validation and full selected-stream decode check; permission recheck before exclusive hard-link export. No overwrite or publishing.
- Eight renderer tests including conditional native synthetic test; no schema change.

## Validation
- CI 47544880146 passed all four Linux/Windows Python 3.12/3.13 jobs (112 tests).
- New 120-test suite awaits CI; native synthetic test can skip if tools absent.
- Native command-level smoke in Linux container FFmpeg 7.1.5: synthetic 4-second 320x180/25 FPS video, start 1 s, duration 2 s; output H.264/yuv420p and AAC, 2.000 s, 36,923 bytes. Not a full Python integration test.
- No persistent rendered output records, vertical reframing, subtitles, NVENC or actual model inference. Exported files cannot be revoked automatically. Hard-link-capable destination required; no decoder sandbox. Output duration tolerance 250 ms, not frame-accuracy guarantee.

## Next
1. Verify CI, including whether native synthetic test ran, and resolve regressions.
2. Persist rendered clip provenance and QC status; add library listing and output integrity checks.
3. Implement vertical framing profiles and caption generation.
4. Continue segmented transcription, semantic highlights, resource control, external providers, feature registry and native desktop validation.

No real media rights granted, model downloads, live accounts or publishing.
