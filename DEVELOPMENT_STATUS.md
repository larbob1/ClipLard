# Development status

Date: 2026-12-05
Version: 0.1.0-dev
Branch: main
Prior baseline: bad1b48b91445be76173ff240af1563c9ca221d6

## Implemented
- W031 explicit export QC with verified snapshot, profile metadata, full decode status, sampled black frames, stereo audio coverage and recorded exact-byte duplicate hints. CLI and seven tests; no migration.
- W030 Linux 3.12 CI 47561833819: 492 discovered, 485 passed, seven skipped; final matrix checked separately.

## Validation
- Current CI pending. Synthetic mocks only. D023 tracks native quality accuracy, desktop reporting and publishing integration. No publication permission granted.

## Next
1. Verify CI and correct regressions.
2. W032 resource settings UI.
