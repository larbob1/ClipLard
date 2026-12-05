# Development status

Date: 2026-12-05
Version: 0.1.0-dev
Branch: main
Prior baseline: f8b25d5f4827f287e0ffc3a71216158898996de4

## Implemented
- W043 versioned offline configurable per-report presets, recorded aspect/duration, metadata and cue length checks, optional bounded cover PNG inspection, deterministic digest and seven tests. No migration.
- W042 Linux 3.12 CI 47565909042: 581 discovered, 574 passed, seven skipped; final matrix checked separately.

## Validation
- Current CI pending. Presets not persisted; no native media probe, actual burned caption measurement or real platform requirements validated. Desktop editor remains outstanding.

## Next
1. Verify CI and correct regressions.
2. W044 metadata authoring.
