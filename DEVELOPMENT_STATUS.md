# Development status

Date: 2026-12-05
Version: 0.1.0-dev
Branch: main
Prior baseline: c0c24434f3e0274e88de80155df6bb29e4e6cba4

## Implemented
- Existing local media pipeline, resource reservation, verified frame sampling and detector adapter.
- Schema v13 immutable fingerprinted crop plans with review/source/transcript provenance; explicit persistence and listing; experimental CPU dynamic vertical render profile with bounded numeric interpolation and journal digest.
- Five new synthetic regression tests, migration and backup updates.

## Validation
- CI 47547747675 passed four Linux/Windows Python 3.12/3.13 jobs: 187 discovered, 184 passed, three native skips per job.
- Current 192-test suite awaits CI. No full native dynamic render or real detector execution claimed.
- Sparse requested seek timestamps, coded orientation and clip-relative first-frame PTS are limitations; native sync, rotation, dynamic crop tracking quality and inference remain unverified. CPU only; no dynamic caption profile. No arbitrary filters.

## Next
1. Verify CI and fix regressions.
2. Native synthetic frame sampling and dynamic crop validation, including timing and orientation.
3. Improve caption and tracking integration, durable processing jobs, segmented transcription, feature registry and desktop.

No actual rights grants, downloads or publishing.
