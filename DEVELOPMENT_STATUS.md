# Development status

Date: 2026-12-06
Version: 0.1.0-dev
Branch: main
Prior baseline: 1d6eab60137d2387e7b6cd4c10bad5765fd2faed

## Implemented
- Cycle 298: cycle 297 Linux CI 47613263366 passed both jobs (1032 discovered, 1019 passed, 13 skips Linux 3.13); all five owned-window tests passed. Added bounded pure exact-grid supplied-frame timeline review, explicit unsupported outcomes, exact origin/coverage, gap/overlap, missing timestamp and format checks, incremental fingerprint and seven synthetic tests. New CI pending. No native adapter, source continuity attestation, A/V sync proof, worker activation, schema or authority change.

## Cross-platform correction

- Cycle 297 Windows 3.12 and 3.13 failed with the private snapshot canonical-path check (Windows 3.13: 1032 tests, 3 failures, 1 error, 15 skips). Canonicalize the newly created private temporary directory before constructing the exclusive source snapshot, retaining strict original source and copied-byte fingerprint checks. Strengthened two existing snapshot tests. Recovery CI pending; do not claim Windows acceptance.

## Next
1. Verify Python CI; resolve regressions first.
2. Stage bounded native frame-metadata adapter and synthetic exact-grid positive/negative fixtures; validate stream selection and complete enumeration without accepting coarse grids or unreviewed side data.
3. Live resources, boundary performance, long-duration native acceptance, loaded runtime, strict compiler/React/Tauri checks, native inference and production admission remain deferred.

NOT RELEASE READY.
