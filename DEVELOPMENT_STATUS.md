# Development status

Date: 2026-12-05
Version: 0.1.0-dev
Branch: main
Prior baseline: 181150964f7e898fb16bdcf63caad58d1a7fbd91

## Implemented
- Existing local discovery, eligibility, transcription, highlights, review, H.264/AAC render and durable clip library foundations.
- Fixed versioned source/vertical crop/vertical pad profiles; CLI selection, exact 1080x1920 square-pixel output validation and render journal provenance. No schema change.
- Five additional tests including conditional native vertical integration.

## Validation
- CI 47545439053 passed all four Linux/Windows Python 3.12/3.13 jobs; individual logs show 126 discovered, 125 passed and one native test skipped per job.
- New 131-test suite awaits CI (two conditional native tests).
- Linux FFmpeg 7.1.5 command-level smoke on a generated 320x180/25 FPS two-second video: one-second crop and pad outputs were both 1080x1920, SAR 1:1, H.264/yuv420p + AAC, duration 1.000 s and decoded without error. Crop 137924 bytes; pad 163355 bytes. Not a full Python integration test.
- Crop is fixed center, not subject tracking; layouts assume square coded input pixels. Tiny or extreme dimensions may fail. No captions, NVENC, full-duration inference, native desktop or publishing. Export reconciliation remains outstanding.

## Next
1. Verify CI and native skip status.
2. Add timestamped clip-relative SRT captions and safe export with provenance.
3. Add explicit prepared-export reconciliation, subject tracking contracts and GPU profile research.
4. Continue segmented transcription, semantic highlights, scheduler/resource control, external providers, feature registry and desktop validation.

No real rights grants, downloads, model inference or publishing.
