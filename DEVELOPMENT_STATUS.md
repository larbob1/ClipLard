# Development status

Date: 2026-12-05
Version: 0.1.0-dev
Branch: main
Prior baseline: 75b5726f2f107e52ad06fa7a091c0a4b3cf3cec2

## Implemented
- W004 bounded offline file/request validation, duplicate/filter/new-record and campaign-link dry-run counts, revision-checked apply, campaign metadata pages/provider/creator/title filters and shared-record retention preview. Eight regression tests; no migration.
- W003 backend verified; native desktop gate remains pending.

## Validation
- CI 47553497116 passed four Windows/Linux Python 3.12/3.13 jobs: 288 discovered, 284 passed, four native skips each.
- Current 296-test suite awaits CI. No native build, network provider call or external account activity.
- W004 CLI/backend only, desktop import UI pending. Legacy import path remains compatible. File checks detect observable changes, not hostile same-user filesystem manipulation. Retention uses global last_seen and never deletes. No rights grants or publishing.

## Next
1. Verify CI, correct regressions.
2. W005 metadata-only provider contracts, offline Twitch/podcast fixtures, normalized error categories.
3. Continue independent backlog and defer live provider access.
