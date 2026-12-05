# Development status

Date: 2026-12-05
Version: 0.1.0-dev
Branch: main
Prior baseline: 36fbf2f8eaba377dcf7872569f7340025f0e3313

## Implemented
- Schema v15 per-campaign opt-in highlight workflow policy, duration/count configuration, shared resource admission and one-shot stage dispatch.
- Completed queued transcription provenance checks, atomic candidate and stage journal commit, duplicate prevention including empty results, pending manual review preserved.
- Seven new tests; migration and backup validation updated.

## Validation
- CI 47548931892 passed four Linux/Windows Python 3.12/3.13 jobs: 210 discovered, 206 passed, four native skips per job.
- Current 217-test suite awaits CI. No local execution claimed.
- Workflow requires enabled resumed nonmanual campaign; processes one eligible completed task per tick. Blocked items remain pending; 20-item scan window can starve later items. No continuous worker, automatic approval/render enqueue, semantic model or publishing.

## Next
1. Verify CI and resolve regressions.
2. Add approved-candidate-to-render scheduling with explicit output directory and deduplication; improve blocked-stage handling.
3. Continue segmented transcription, animated captions, feature registry, desktop and official providers.

No real inference, downloads or posting.
