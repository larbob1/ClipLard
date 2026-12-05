# Development status

Date: 2026-12-05
Version: 0.1.0-dev
Branch: main
Prior baseline: 14e5d677f437b414efa5e45e31b10c8fe8cb4d41

## Implemented
- W033 configurable VRAM floor, explicit model configuration-bound memory estimate preview, optional internal memory and thermal admission checks, safer telemetry, desktop preference source and seven tests. No migration.
- W032 Linux 3.12 CI 47562335880: 505 discovered, 498 passed, seven skipped; final matrix checked separately.

## Validation
- Current CI pending. No measured model runtime memory, automatic estimate selection, real thermal/activity telemetry or desktop native validation. D024 tracks remaining hardware integration.

## Next
1. Verify CI and correct regressions.
2. W034 continuous scheduler foundation.
