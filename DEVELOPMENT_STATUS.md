# Development status

Date: 2026-12-05
Version: 0.1.0-dev
Branch: main
Prior baseline: d641c91f659f3dee9decf63b1ea2bd96b27912e1

## Implemented
- W028 schema 27 campaign-scoped branding template revisions, bounded static PNG references with fingerprint and explicit use confirmation, fixed font and RGB color presets, trusted ASS preview compiler and fixed logo overlay geometry; seven tests and migration fixtures.
- W027 CI 47561080376 passed all four jobs; Linux Python 3.12: 472 discovered, 466 passed, six skips.

## Validation
- Current CI pending. Synthetic preview assets only; actual compositing, render linkage, desktop controls and native fonts remain D020. Existing render profiles unchanged.

## Next
1. Verify schema 27 CI and correct regressions.
2. W029 audio processing.
