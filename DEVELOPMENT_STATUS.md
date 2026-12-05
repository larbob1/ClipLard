# Development status

Date: 2026-12-05
Version: 0.1.0-dev
Branch: main
Prior baseline: 13b7f4d5095fc5cfed6e274e15c52d0275092f7a

## Implemented
- W024 bounded local 320x180 PNG still preview, verified snapshot and approved interval, resource slot, scoped opaque tokens, in-memory TTL/LRU cache with digest and permission checks, eight synthetic tests. No schema change.
- W023 CI 47559823527 passed all four jobs; Linux Python 3.12: 439 discovered, 434 passed, five skipped.

## Validation
- Current CI pending. Synthetic frame fixtures only; native decoder smoke, full-motion preview and desktop IPC remain D018. Cache has lazy expiration and a single-owner contract. No new media access, downloads or publication.

## Next
1. Verify CI and correct regressions.
2. W025 clip library improvements.
