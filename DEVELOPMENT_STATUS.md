# Development status

Date: 2026-12-05
Version: 0.1.0-dev
Branch: main
Prior baseline: fbb65810cceddd33d3c20164b7d2c3450d05bea5

## Implemented
- W032 desktop resource settings panel, typed fixed Tauri commands, atomic revision-checked backend persistence, point-in-time CPU/GPU admission reasons, six backend tests. No migration.
- W031 Linux 3.12 CI 47562069186: 499 discovered, 492 passed, seven skipped; final matrix checked separately.

## Validation
- Current backend CI pending. Native desktop build and interactive smoke not performed. GPU telemetry wiring and configurable VRAM remain outstanding; existing floor unchanged. Settings affect future admission only.

## Next
1. Verify CI and correct regressions.
2. W033 hardware scheduling.
