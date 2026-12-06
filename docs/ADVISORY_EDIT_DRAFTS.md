# Advisory edit drafts: storage and retention plan

Status: canonical recipe contract, schema 42, internal confirmed save, historical list/lookup and exact replay implemented; CLI and desktop source routes, save panel and historical browser implemented; native validation pending.

## Scope and reopening

Use an immutable, content-addressed recipe, separate from production caption/timeline revisions. Store a canonical recipe and SHA-256 fingerprint, with campaign/run/lineage identity and recorded time. Recipe v1 records review length settings and limit, exact review/proposal/lineage/compatibility hashes, original recorded source coverage, proposal source interval, local trim bounds and caption mode. No transcript/caption text, source paths, media, user-supplied keywords or arbitrary filters. Keyword-free reviews only; existing CLI keyword support remains unchanged. A historical schema-41 lineage record without settings cannot by itself reconstruct a review; require the original settings or a fresh review rather than guessing.

## Proposed storage boundary

- Introduce an isolated table with draft digest primary key, campaign ID, lineage digest, bounded canonical recipe payload and timestamp. Add a composite parent key on advisory lineage for campaign isolation. No production IDs or promotion flag. Keep the existing schema-41 records intact; do not rewrite older digests.
- Require an existing exact saved parent lineage, matching campaign/run and proposal. Parent is metadata only and is not eligibility evidence.
- Validate recipe shape, canonical bytes, digest, and coordinate bounds on every read. Compare parent identity and all relevant origin fields. Bound payload to 4 KiB and paginate reads (25 per page). Suggested initial per-lineage cap: 100 distinct recipes; reject beyond cap, never automatically evict.
- Explicit save under BEGIN IMMEDIATE: reconstruct current journal and exact caption compatibility with supplied settings in the same transaction; require exact expected fingerprints; compare saved parent and generated recipe; recheck current eligibility immediately before inserting. Idempotent identical save preserves first recorded time. Reject conflicts; no overwrite or auto-save. Do not trust client-provided compatibility metadata as evidence.
- Reopen historical metadata read-only even if source permission was revoked; label it historical. Reconstruct active preview only with fresh eligibility checks and exact digest matches. Stale or incompatible recipes remain historical, never silently change origin or review settings.

## Retention and recovery

No automatic deletion or cascading loss of drafts. Future explicit scoped removal must show exact affected draft/parent identities, require confirmation and transactionally check dependencies; parent deletion fails while drafts reference it. A separate confirmed dependent-removal workflow may be designed later. Revocation blocks active reconstruction but does not silently delete metadata. Backups retain historical metadata until separately removed; clarify that database deletion cannot erase prior backups. Include migration rollback, populated upgrade, health inventory, backup validation, and downgrade fixture tests before enabling persistence. No deletion API or production writes are introduced.

## Next implementation

Stage the isolated schema and integrity tests, then install transactionally and implement writer-locked compatibility reconstruction. Follow with exact read/save APIs and desktop confirmation. Native media/inference validation and production conversion remain gated.

## Installed SQL constraints

`cliplard/advisory_edit_schema.py` defines the composite parent key, content-addressed draft table and campaign/lineage/time/digest history index. The foreign key explicitly restricts parent removal or key changes while a draft exists. SQL checks bound text bytes, reject embedded NULs and constrain digests and timestamps. SQL does not verify canonical JSON, parent payload agreement, current eligibility or the proposed 100-recipe quota; those remain mandatory application-level checks. Disposable tests stage the DDL over populated schema 41 and exercise rollback, scope, duplicate rejection, retention and indexed order. Migration 42 installs this DDL transactionally. Backup validation checks the new table columns and foreign keys; database health checks the new table and indexes. Older backups require separate compatible-version handling under the existing exact-schema restore policy.

## Confirmed internal save

`advisory_edit_drafts.save` accepts a canonical recipe and its expected draft digest with explicit confirmation. It requires an existing exact saved parent, reconstructs the full projection and caption compatibility from a single writer-locked journal snapshot, checks every parent manifest field and the reconstructed recipe, and revalidates eligibility before storing. Identical saves retain their original timestamp, including when the 100-record cap is reached. A new record at the cap fails without eviction. The existing-database wrapper uses read/write mode without implicit migration. The CLI and desktop now expose explicit confirmed saves. SQLite does not lock external source bytes; native runtime and media validation remain separate.

## Historical reads and exact replay

History and exact lookup validate the saved parent manifest and recipe digest within one database read transaction. History is scoped to a single lineage, with 25 items per page and a four-page maximum, sorted by recorded time then digest descending. The final page is clamped and each page is an independent snapshot. A missing parent is an error, while a missing draft under a valid parent is represented explicitly. Historical reads do not recheck source permission. Exact replay reconstructs the saved compatibility from a single current journal snapshot, compares the complete parent and recipe, and rechecks local eligibility before and after releasing the read transaction. Read-only wrappers open an existing exact-schema database, never migrating or creating it. Replayed results still authorize no editing, export, render or publishing. CLI and desktop now expose these read-only operations.

## CLI entrypoints

The `long-transcription-draft-prepare` route requires the exact review, proposal, lineage and compatibility digests, the original keyword-free review settings and trim/mode. It returns a canonical recipe object and digest without writing. `long-transcription-draft-save` requires the canonical recipe JSON (sorted keys, compact separators), exact draft digest and explicit confirmation flag. It independently reconstructs current evidence; preparation is not authorization. `long-transcription-draft-history`, `long-transcription-draft-lookup` and `long-transcription-draft-replay` scope requests to an existing campaign and saved lineage. All five skip implicit migration and diagnostic activity persistence. No arbitrary paths, custom keywords or production commands are accepted by these routes.

Desktop contracts validate exact recipe keys, selected parent and review settings, canonical sorted compact recipe serialization, preparation and save receipts, bounded historical pages, exact lookup, and replay against the selected stored recipe. Backend digest checks remain authoritative; synchronous desktop parsers do not independently recompute hashes. IPC routes are implemented.

Five fixed desktop IPC commands now bind the validated draft preparation, save, history, lookup and replay contracts. Save requires explicit confirmation and bounded ASCII canonical recipe JSON; the Python backend independently validates canonical bytes and hashes. Save-status reconciliation compares the complete selected parent and recipe, never automatically retries a write. Native compilation and interactive validation remain pending. The existing ten-second subprocess deadline and 64 KiB stdout cap are unchanged.

## Full-capacity concurrency regression

A synthetic integration fixture constructs 101 exact trim recipes under one saved parent. Independent SQLite connections race to save the same recipe and later two distinct recipes for the last available slot. Assertions require one new record for duplicate saves, one winner at the last slot, exactly 100 retained drafts, four ordered 25-item pages, original timestamps and no production rows. Each populated page is serialized using the CLI's default JSON formatting and checked against the existing 65,536-byte desktop stdout cap. This fixture does not exercise the native subprocess or real media.

## Desktop save interface

The current caption compatibility preview mounts a draft save panel keyed to its compatibility fingerprint. Preparation, confirmation, saving and uncertain-save lookup are separate explicit actions. The panel displays the exact trim, review settings, mode and fingerprints. In-flight requests are guarded by a synchronous lock. A missing lookup is a point-in-time observation, not proof of failure. Closing or changing a preview does not cancel an already submitted save; the historical draft browser supports finding that saved record later. Native compilation and interactive validation remain pending.

## Desktop historical draft browser

Select a saved lineage in campaign history, then explicitly open its draft browser. It displays four bounded pages at most, exact recipe details and an exact draft fingerprint lookup for save recovery. Responses must match the full selected historical parent. Explicit replay reconstructs compatibility under current local eligibility checks, without changing the saved recipe. Navigation invalidates visible stale results; reads may complete in the background but cannot write. Replay is an advisory metadata view, not a restored production editing session. No automatic replay, deletion, export or publishing. Native and interactive validation remain pending.

Caption text editing is a separate workstream; see [advisory caption text design](ADVISORY_CAPTION_TEXT.md). The original recipe remains text-free.
