# Development status

Date: 2026-12-05
Version: 0.1.0-dev
Branch: main
Prior baseline: 977c4b7b25572e648baf1fddbfe1b2b19ed637e4
Milestone: foundation open; independent external metadata and local eligibility work.

## Implemented
- Existing local CLI, SQLite storage/settings/backup, campaigns, local discovery, durable queue, diagnostics, status contract v2, mock publishing and unverified desktop shell.
- Offline YouTube/video RSS metadata parsers, filtered persistence, import/list CLI and non-destructive retention preview.
- Schema v7 campaign-scoped local processing permission assertions with evidence, SHA-256, expiration and revocation; fail-closed eligibility checks. No rights inferred from discovery. No publication approval, external eligibility or worker integration.
- Five new tests; migration fixtures and backup validation updated.

## Validation
- Previous CI run 47543127942 at 977c4b7b25572e648baf1fddbfe1b2b19ed637e4 completed successfully (62-test baseline).
- Current 67-test suite awaits CI. No local execution claimed.
- Permission checks are point-in-time; future processing must use the same verified bytes and recheck at consumption. Legacy dashboard rights labels are separate.
- Native desktop, real provider access, actual retention cleanup, external source configuration, scheduler coordination and AI pipeline remain open.

## Next
1. Verify CI and fix failures.
2. Integrate explicit permission review UI/CLI and gated local processing input snapshots.
3. Add persistent external discovery configuration and mock transport; keep live API access gated.
4. Continue scheduler coordination, native build gates and feature registry.

No live accounts accessed, rights granted for real files or publishing enabled.
