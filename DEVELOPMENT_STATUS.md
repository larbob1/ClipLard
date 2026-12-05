# Development status

Date: 2026-12-05
Version: 0.1.0-dev
Branch: main
Prior baseline: 529c5b994454454b1c0b11726d95879d1e853a09

## Implemented
- Existing local discovery, permissions, transcription, highlights, review, rendering, library, captioning and export recovery foundations.
- FFmpeg encoder inventory and explicit two-frame synthetic NVENC runtime preflight; five versioned GPU profiles preserving CPU layouts/caption styles, opt-in CPU fallback on preflight failure only, persisted actual profile. Eight new tests, no migration.

## Validation
- CI 47546634479 passed all four Linux/Windows Python 3.12/3.13 jobs: 153 discovered, 150 passed, three native skips per job.
- Current 161-test suite awaits CI. No native NVENC run or local benchmark claimed. D010 tracks actual hardware validation.
- CPU default retained. No hardware decode/filter acceleration, runtime retry, GPU monitoring or speedup claims. GPU preflight does not guarantee actual source encoding; runtime/QC failures remain explicit. Native Python FFmpeg, real local inference and desktop validation outstanding.

## Next
1. Verify CI and fix failures.
2. Implement resource monitoring and enforce local worker limits; GPU capability telemetry with mock tests.
3. Add subject tracking data contracts and offline crop planning.
4. Continue segmented transcription, semantic highlights, scheduler, feature registry, external providers and native desktop validation.

No model downloads, actual rights grants, live accounts or publishing.
