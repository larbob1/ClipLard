# Development status

Date: 2026-12-05
Version: 0.1.0-dev
Branch: main
Prior baseline: 55088ce2c449f58c4a95b55de00c85fddc42ce02
Milestone: foundation open; external metadata discovery preparation.

## Implemented
- Existing CLI, SQLite settings/backup, campaigns, local discovery, durable jobs, diagnostics, mock publishing and unverified desktop shell/bridge.
- Aggregate dashboard contract v2 and metadata filtering protocol.
- Offline bounded UTF-8 YouTube video-resource JSON parser and video-only RSS XML parser. No fetching; reject RSS entity declarations; no enclosure URLs persisted.
- Schema v6 external metadata, campaign associations, deduplication, observation timestamps, stale update protection and filtered import API. All external metadata remains unverified.
- Seven new regression tests, updated migration fixtures and backup validation.

## Validation
- CI run 47542883108 at 55088ce2c449f58c4a95b55de00c85fddc42ce02 passed all four Linux/Windows Python 3.12/3.13 jobs (55 tests).
- Current 62-test suite awaits CI; no local execution claimed.
- No live API adapters, CLI importer, persistent external source configurations, scheduling, content acquisition or rights approval. Native desktop and scheduler coordination remain outstanding.

## Next
1. Verify CI and resolve failures.
2. Add explicit offline import CLI and metadata retention controls; prepare configured external discovery.
3. Add documented permission records and eligibility gates before media processing.
4. Complete bounded scheduler coordination, feature registry and native testing.

No accounts connected or live publishing enabled.
