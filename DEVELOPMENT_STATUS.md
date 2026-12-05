# Development status

Date: 2026-12-05
Version: 0.1.0-dev
Branch: main
Prior baseline: 53f0448b895d9c617bccecc5edefd4755530ec70

## Implemented
- W025 scoped export detail and candidate lineage, bounded integrity summary, confirmed revision-pinned repeat-render queue, CLI commands and seven tests. No migration.
- W024 CI 47560051239 passed all four jobs; Linux Python 3.12: 447 discovered, 442 passed, five skips.

## Validation
- Current CI pending. Repeat rendering uses existing approved source/candidate and requires a new destination; no rendering executed. Candidate lineage is historical, not a persisted parent-export link. Desktop UI and edited-revision render integration remain outstanding (D017/D018).

## Next
1. Verify CI and correct regressions.
2. W026 caption editor.
