# Development status

Date: 2026-12-05
Version: 0.1.0-dev
Branch: main
Prior baseline: ddf070a85e736a839495ac828572a8c6574961a1

## Implemented
- Existing local discovery, permission, transcription, highlights, clip review, rendering, library and SRT export foundations.
- Two fixed vertical caption render profiles (crop/outline and pad/box), bounded ASS formatting with neutralized markup, clip-relative word-group cues, controlled wrapping, private two-pass FFmpeg/libass burn-in and output QC. Profile persisted; ASS digest returned, not separately journaled. Seven new tests; no migration.
- Previous CI 47546005322 passed all four jobs: 140 discovered, 138 passed and two native tests skipped per job.

## Validation
- New 147-test suite awaits CI; three conditional native tests. Linux sandbox native command smoke: generated two-second blue source, trimmed one-second 1080x1920 crop intermediate, then separately burned both fixed ASS styles. Both output files H.264/AAC, SAR 1:1, 1.000 s and full decode passed. Outline 28361 bytes, 9404 bright-white pixels in midpoint frame; box 25552 bytes, 7790 bright-white pixels. This confirms rendered text on the synthetic background, not exact typography or full Python/native pad pipeline integration.
- Two-pass encoding incurs extra compute/quality cost; fonts vary by system, visual caption layout not exhaustively verified; overlong captions fail closed. No animation, free-form style editor, subtitle sidecar journal, inference or publishing.
- Explicit prepared-export reconciliation remains open: must distinguish active exports from interrupted exports before releasing or adopting reserved paths.

## Next
1. Verify CI and run native synthetic renderer tests where available.
2. Implement concurrency-safe explicit export reconciliation and caption provenance persistence.
3. Add subject tracking contracts and NVENC capability detection; improve caption styles and word highlighting.
4. Continue segmented transcription, semantic scoring, resource controls, external providers, feature registry and desktop validation.

No actual media permissions granted, downloads, model inference or publishing.
