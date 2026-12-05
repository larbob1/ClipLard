# Development status

Date: 2026-12-05
Version: 0.1.0-dev
Branch: main
Prior baseline: df1e906c6541b654d8213693d5003abdafee7aba

## Implemented
- W009 internal segmented audio planner, exact-length bounded window extraction, per-window transcription contract, absolute segment/word timestamps and conservative midpoint/overlap merge with conflict counts. Nine tests, no migration.
- W008 history regressions verified.

## Validation
- CI 47555239240 passed all four Windows/Linux Python 3.12/3.13 jobs: 326 discovered, 322 passed, four skips each.
- Current 335-test suite awaits CI. Native FFmpeg seek/audio timeline and actual local inference remain unverified.
- Default 300s core + 2s context each side; two-hour/256-window limits. Exact PCM coverage required; real media with discontinuous or short audio can fail. Whole segment midpoint and overlap policy can discard conflicting speech; not lossless. Legacy Transcript/store/highlight APIs unchanged. Internal primitives require verified snapshots, resource reservation and permission checks in future orchestration. No durable long-video worker or CLI yet.

## Next
1. Verify CI, correct regressions.
2. W010 persistent segment journal, permission-bound task lifecycle and resumable deterministic merge.
3. Continue independent backlog; retain native validation blockers.
