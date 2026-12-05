# Development status

Date: 2026-12-05
Version: 0.1.0-dev
Branch: main
Prior baseline: 0e6ea1ea7f4d7c9ce6a14e59ce0b14daa5f9f4ae

## Implemented
- W027 fixed word-highlight and word-pop styles, actual transcript word cues, bounded trusted animation and lower safe-zone margins, CPU/NVENC profiles, six regression tests including conditional native libass fixture. No migration.
- W026 schema 26 CI 47560872618 Linux Python 3.12: 466 discovered, 461 passed, five skips; final matrix checked separately.

## Validation
- Current CI pending. Native libass fixture is conditional on installed tools; no native success claimed. Font metrics, platform overlay clearance, desktop and GPU validation remain outstanding (D019). Existing styles unchanged.

## Next
1. Verify CI and correct regressions.
2. W028 branding and templates.
