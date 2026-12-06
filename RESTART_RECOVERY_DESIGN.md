# R016 — Restart-durable local write recovery protocol

Status: design and isolated startup guard contract only (cycle 454). No persistent journal or production startup integration exists yet. Current ten controllers remain app-lifetime guards.

## Objective and boundaries

Retain the smallest validated recovery reference before a confirmed local mutation is admitted, across process crashes and UI restarts. Never store submitted metadata, subtitle text, captions, source or export paths, credentials, tokens, media bytes, arbitrary IPC input or an executable action. Journal entries are evidence of unresolved local intent, not verified write receipts, permissions, retries, approval, rendering or publishing authority. No replay mechanism. No real account or platform operations.

## Operation inventory

Use exactly these ten kinds and existing recovery validators, with versioned per-kind reference schemas. Reference projections must preserve the exact current recovery identity, not the original mutation payload.

| Kind | Existing validated recovery reference |
|---|---|
| draft | DraftRecoveryReference |
| reservation | SlotRecoveryReference |
| metadata | MetadataWriteReference |
| subtitle | SubtitleWriteReference |
| subtitleExport | SubtitleExportRecoveryReference (derive managed destination, no absolute path) |
| timeline | TimelineWriteReference |
| caption | CaptionWriteReference |
| branding | BrandingWriteReference |
| learning | LearningWriteReference |
| metadataImport | ImportWriteReference (bounded ordered item identities and digests only) |

Metadata import source identifiers and all digests/IDs remain private local records; never print them in logs or expose them to unrelated campaigns. Do not substitute a lossy digest for a reference required by recovery. Reconstruct only validated read-only inspection requests.

## Backend lifecycle and crash windows

1. Journal creation and mutation admission must be enforced in the trusted backend, not solely by React, localStorage, a separate preflight IPC call or a frontend-generated receipt. Preserve all existing explicit confirmation and stale-reference checks. First audit direct CLI and worker mutation paths; define which are journal-covered and never claim protection for uncovered paths.
2. Persist an admitted intent in a committed transaction before starting a covered mutation. Serialize admission for the same operation scope against other processes; use an exact operation identity and compare-and-set transitions. Do not hold a database transaction across native subprocesses or user interaction.
3. A crash before admission cannot authorize a mutation. A crash after committed admission but before mutation, during mutation, or after mutation but before response is **unresolved**, even if no corresponding row exists. Inspect exact historical state without current media access or eligibility checks where supported. Do not infer failure from absence or success from a matching record.
4. Durable state must remain conservative until the UI has received and validated a result or the user has reviewed an exact successful recovery observation. A backend commit alone does not prove the client saw the response. A separate acknowledgement must compare the exact journal generation/reference and the evidence; stale UI acknowledgements cannot clear a newer intent.
5. Journal/storage unavailable, incompatible schema, malformed records, uncertain admission or unreadable inventory must block covered mutations rather than fall back to an empty list. Initialization/migration must be explicit, never implicit in read-only recovery. No automatic expiry or deletion of unresolved intents.
6. Native managed subtitle file export requires a separately audited filesystem/DB crash boundary. Metadata import requires full ordered batch coverage. Cross-process writers and restart ownership need dedicated tests, not assumed from SQLite alone.

## Startup contract (first isolated implementation)

The frontend startup gate accepts a versioned summary only after the future backend can prove that the supported journal is initialized and readable and its complete bounded inventory was checked. Each fixed operation kind appears exactly once with an integer unresolved count of 0 or 1 (initial design serializes covered admissions by kind; different kinds may remain unresolved). Unknown kinds, duplicates, omissions, excess counts and false authority flags are rejected. A valid empty summary removes **only the startup journal barrier**, not permission/confirmation/eligibility checks. Active entries block their own operation kinds. Unavailable, loading or malformed summaries block all ten. A successful inventory read never clears an intent. The isolated TypeScript guard is not wired to production yet.

## Implementation order and acceptance

- A: protocol and isolated startup guard; fixture assertions for unavailable, malformed and complete inventories.
- B: design migration and journal storage/API with exact per-kind validation, atomic admission, compare-and-set acknowledgement and no migration on inspection. Start metadata and translation; audit all direct writer paths. No unsupported kind is reported clear.
- C: integrate actual mutation admission and exact receipt/recovery acknowledgement for supported kinds. Add crash injection at every commit/response boundary; test multi-process collisions, missing/incompatible storage, stale acknowledgement and immutable references.
- D: extend all ten kinds, add bounded native IPC and app startup/recovery controls. Prevent all covered writes while startup is unverified; preserve existing session and eligibility gates. Audit all entrypoints.
- E: run native Linux/Windows build and actual interruption/restart tests, permission revocation, missing files, malformed replies, filesystem races and accessibility. Keep D031/D032 open until evidence exists.

No rollout or release claim from a pure contract, migration, or synthetic fixtures alone.

## Cycle 455 mutation inventory and storage staging

Audited `desktop_metadata_editor.report` and `desktop_subtitle_editor.report`: each has explicit save/approve branches, an existing-schema writable connection, an immediate transaction, snapshot and private `_save`/`_approve` SQL. The translation report bounds the receipt before transaction exit. Legacy `metadata-save`, `metadata-approve`, `translation-save`, `translation-approve` in `__main__.py` instead call `metadata_editor.save/approve` and `translation.save/approve`, with their own immediate transactions and direct revision SQL. None is journal-covered yet. Production wiring must account for both paths, including standalone domain calls; legacy CLI migration behavior differs from desktop existing-schema writes. Translation sidecar export is a separate kind and remains uncovered.

Staged `cliplard/local_write_recovery.py`: two fixed slots, explicit transaction-only initialization, complete bounded inventory validation, canonical exact references and digest verification, generation compare-and-set admission under BEGIN IMMEDIATE. Admission commits unresolved intent but cannot execute a mutation. No clear API, production migration, IPC or startup wiring. Existing migration fixtures deliberately downgrade schema and need coordinated updates before adding a version. A future journal must also fence acknowledgement against a still-running mutation; generation alone is not liveness proof. Two-kind inventory must never be emitted as the complete ten-kind startup summary.

## Cycle 456 schema installation and restore fence

Migration 46 installs the two validated journal slots. Health/backup validation checks exact table definition and complete bounded contents; backups preserve unresolved records, and restore into a new directory rotates both generation fences without clearing intent. A restored older snapshot cannot establish the original database's later mutation history; it is not a way to clear unresolved intent in the original. Five deliberate historical downgrade fixtures and current frontend schema checks updated. No ten-kind startup summary or writer integration yet.

For short database-only writes, proposed worker fencing: admission commits the unresolved record; the subsequent writer must acquire BEGIN IMMEDIATE and revalidate its exact generation and reference inside that same transaction before revision SQL. Acknowledgement must acquire BEGIN IMMEDIATE too and revalidate generation and a freshly reviewed observation. If acknowledgement wins the race before a delayed writer begins, rotating the generation fences the delayed writer. If the writer wins, the acknowledgement cannot acquire the write lock until the mutation transaction ends. This does not fence external processes/filesystem work or prove a response was received. Implement and test this separately before production wiring; no clearing API yet.

## Cycle 458 database-only transaction fence

Staged `fenced_database_write`: owns BEGIN IMMEDIATE, validates the complete journal and exact kind/generation/reference/digest/admission time before entering a trusted database-only body, rechecks unchanged journal contents before committing, and rolls back body failures while leaving the previously committed intent unresolved. Synthetic tests exercise two-connection lock contention, delayed writer after generation rotation, wrong reference/time, rollback, unexpected journal modification and existing caller transaction. No production call sites yet. This primitive is not an authorization or one-use token: the same unresolved generation could enter again, so production integration must explicitly prevent repeat execution and fence acknowledgement against the exact reviewed evidence. Trusted body must not manage transactions or invoke external work. No clearing API, filesystem worker fence, or native restart evidence.

## Cycle 459 single-execution lifecycle

Schema 47 adds an explicit idle/ready/spent phase. Admission commits a ready intent. The fenced writer commits a ready-to-spent CAS before entering its separate immediate mutation transaction, then rechecks the exact spent identity before body execution. A crash between transactions, lock failure, rollback or completed write leaves spent unresolved and cannot be replayed by this primitive. The phase is not a receipt, proof the body started, or permission to write. Legacy schema-46 active records and all restored active records are conservatively spent; empty records remain idle. Migration validates the old inventory before rebuilding the table transactionally. Trusted bodies must not manage transactions. Acknowledgement must still fence the claim/body gap by exact generation and fresh reviewed evidence; no acknowledgement API or production write wiring yet. A ready intent observed after restart is unresolved, never an instruction to execute; future startup integration must not expose a replay path.

## Cycle 460 reviewed acknowledgement primitive

Extracted existing metadata/translation historical readers into transaction-bound recorded-only helpers without changing public recovery envelopes. Internal journal review binds kind, generation, phase, admission time, reference digest and complete observation into a canonical review digest. Acknowledgement requires explicit boolean confirmation, exact generation, bounded 300-second review age and a fresh observation under BEGIN IMMEDIATE. Only the observation clock is normalized for comparison; all other evidence must match. CAS clears the selected journal slot and rotates generation without touching revision data. Ready or spent acknowledgement can fence a delayed body, while a phase transition invalidates earlier review. Matching, conflicting or absent evidence is never write attribution or retry permission. No CLI, IPC, production write or startup wiring. Three integration fixture methods cover changed approval, phase drift, malformed stored translation and missing media; new CI pending.

## Cycle 461 race fixtures and integration boundary

Added disposable WAL database tests using a SQLite connection subclass to interleave a real acknowledgement exactly between the committed claim and second BEGIN IMMEDIATE, and separate zero-timeout connections to test acknowledgement contention while the writer holds the lock. Duplicate acknowledgements and stale generations after new admission are rejected. Admission explicitly refuses a non-advancing generation. New tests await CI. For production integration, derive reference from validated preparation/current state and preserve all existing stale checks within the fenced transaction. Obtain acknowledgement clock from the trusted backend, recheck after lock acquisition, and never accept a caller-supplied current time from IPC. Do not enable journal-required writes without a usable review/acknowledgement route; audit direct legacy writers before claiming complete coverage. No actual production write paths changed.

## Cycle 462 local recovery access

Fixed local CLI `desktop-journal-recovery` accepts bounded 1024-byte JSON stdin with exact inventory, review or confirmed acknowledgement mode. Inventory reports only two supported kind counts and explicitly false complete ten-kind inventory; review provides journal-bound recorded-only evidence; acknowledgement changes only journal state. Existing-schema-only connection, no migration, no persisted activity diagnostics, no current time supplied by IPC. Backend acknowledgement samples its clock after BEGIN IMMEDIATE. The internal deterministic now parameter is for synthetic tests only. Native bridge, frontend recovery and production mutation admission remain absent; CLI access is the first usable recovery boundary. Tests pending.

## Cycle 463 typed native recovery bridge

Fixed native handler validates exact inventory/review/acknowledgement fields, kinds, digest/epoch and true confirmation before fixed 1024-byte JSON stdin delivery. Frontend response contracts reject unexpected authority flags and full-coverage claims; reuse historical metadata/translation observation parsers and verify canonical reference/review SHA-256 digests using Web Crypto. Receipt must match requested kind and rotate generation. Isolated and static tests staged, actual native IPC and Web Crypto integration unverified. No production writes or UI integration yet.

## Cycle 465 app-owned recovery UI

Persistent JournalRecoveryPanel is mounted outside workspace selection. Manual inventory displays two supported kinds only, review shows recorded scope/target/head and limitations, confirmation is tied to the exact reviewed object. A single in-flight operation plus identity-checked settlement invalidates previous review; acknowledgement never infers current inventory and unknown outcome requires refresh rather than retry. No localStorage, write permission or startup gate integration. Source and isolated/static tests staged; actual WebView keyboard/focus, restart and IPC interaction remain unverified.

## Cycle 466 complete recorded evidence presentation

Cycle 466: cycle 465 desktop offline CI 47669922530 and both Linux Python jobs in 47669922540 passed; Windows pending at inspection. Cycle 464 full Python matrix passed (47669671944). Journal review now presents expected/recorded base and payload digests, journal generation and digest identities, recorded candidate/export state, target/head creation and approval times including epoch zero, and explicit absence. Added isolated projection and static wiring regressions. Unexpected non-success acknowledgement settlement explicitly requires refresh. New CI pending; no production admission, schema, native validation or authority changes.
The presentation is a projection of the already validated review object, not a fresh observation or permission check. Null approval timestamps are displayed separately from epoch zero; conflicting target evidence remains visible. No original submitted content, source/export bytes or credentials are displayed. Next derive exact references from trusted preparations and audit all legacy writer coverage before enabling admission.

## Cycle 467 trusted write preparation

Cycle 467: cycle 466 desktop CI 47670195878 and both Linux Python jobs 47670195863 passed; Windows pending; cycle 465 three Python jobs passed at inspection. Extracted shared confirmed-plan and approval validation from metadata/translation writers, added isolated read-only two-kind preparation deriving canonical minimal reference and idle journal generation from a single checked database snapshot, and added two synthetic parity tests (actual existing save, stale request, confirmation, digest, approval and occupied slot). Production write paths still do not admit intents; legacy coverage, fenced revalidation and startup/receipt integration remain outstanding. New CI pending; no schema or permission change.
The read snapshot is advisory and cannot itself authorize a later mutation. Existing editor request parsers enforce explicit confirmation, and the same confirmed-plan and approval validation helpers are used by the current mutation bodies. The journal reference contains no submitted text. Admission must CAS the observed generation and the fenced body must derive and compare the exact reference again, recheck policy/eligibility, preserve bounded receipt rollback and reject bypassing writers. No automatic acknowledgement or retry; no native or multi-process production acceptance.

## Cycle 468 ordinary writer exclusion

Cycle 468: cycle 467 both Linux jobs in Python CI 47670515895 passed; Windows pending; cycle 466 three Python jobs passed at inspection. Ordinary desktop and legacy domain metadata/translation save/approve now validate the complete two-slot journal and require their kind idle under the same BEGIN IMMEDIATE transaction as mutation. Read-only editor routes and other valid idle kind remain available. Two synthetic regression methods cover ready/spent exclusion, both writer routes, recovery acknowledgement, independent idle kind and malformed unrelated slot; prior approval-drift fixture uses deliberate SQL to isolate evidence checks. New CI pending. Production admission remains disabled; this is ordinary writer exclusion, not all-writer durability or raw SQL protection.
Current application domain entrypoints and desktop report writes acquire the existing write lock before journal validation. No separate unlocked preflight is trusted. Existing read paths and sidecar export are not changed. External SQL, older application builds and a future fenced body must be considered separately; the guard does not make ordinary idle writes restart-durable. The next step is a shared transaction-bound reference derivation that can compare exact admitted identity within the fenced body before revision SQL, and preserve existing receipt and eligibility checks.

## Cycle 469 staged fenced writer

Cycle 469: cycle 468 both Linux jobs in Python CI 47670745488 passed; Windows pending, cycle 467 three jobs passed at inspection. Extracted shared transaction-owned editor bodies and exact reference projections, staged internal fenced execution using a fresh lock-bound clock, same-snapshot reference comparison, receipt scope and size validation and recorded target/head/approval verification before commit. Two synthetic tests cover changed valid plans, replay rejection, save/approval receipt rollback and successful writes with explicit journal acknowledgement. Production routes do not invoke admission/execution yet; no startup/receipt integration, schema or authority change. New CI pending.
The editor reference projection is shared with preparation and is compared within the same snapshot used for the mutation. The fenced body reuses existing checks and rolls back on mismatched or oversized receipts or inconsistent historical evidence. The trusted internal caller must own a newly created admission; never expose a replay command for stored ready records. A failure retains spent intent and does not auto-acknowledge. Ordinary idle writers still use existing guarded paths. No native or production acceptance.

## Cycle 470 scoped startup inventory barrier

Cycle 470: cycle 469 both Linux jobs in Python CI 47670994291 passed; Windows pending; cycle 468 three jobs passed at inspection. App-owned two-kind journal inventory now automatically loads without stealing focus; metadata/translation submit requires checked idle count and synchronous single-writer claim, invalidates inventory before submission and after settlement, and prevents refresh/review/acknowledgement during local write. Read-only preparation and unrelated operation kinds remain available. Added isolated barrier and static app ownership tests. Production journal admission remains unwired; no auto-acknowledgement, full ten-kind startup clearance or native acceptance. New CI pending.
The initial inventory is advisory, not an authority grant. Only a checked idle snapshot of the two supported kinds can allow a local revision submit; a claim serializes those two UI writers and invalidates the snapshot before submission. While the local write is pending, recovery operations are blocked in this app. Settlement requires a new manual inventory read regardless of result. Existing session and backend guards remain independent. Other eight kinds and subtitle sidecar export remain outside this barrier. No automatic clearing, retries, production admission or native startup test.

## Cycle 471 fixed desktop route activation

Cycle 471: cycle 470 desktop CI 47671262705 and both Linux Python jobs 47671262709 passed; Windows pending. Fixed existing desktop metadata/translation CLI routes now use fresh confirmed preparation, durable admission and fenced execution, retain intent after success/failure and require separate explicit historical acknowledgement. Existing read response contracts and native command inventory unchanged. Added metadata CLI interrupted-ready/save/approval roundtrip regression, extended subtitle CLI lifecycle test and added static route guard. UI explains separate persistent acknowledgement. Direct ordinary legacy/domain writers remain idle-guarded but not durably admitted; other eight kinds, actual native interaction/restart acceptance remain open. New CI pending; no schema or external authority change.
The fixed desktop commands retain their existing exact requests and response shapes. A fresh confirmed write derives its reference, commits admission, consumes it and revalidates under the fenced write transaction. There is no command to execute an existing journal record. Success retains spent intent; failures after admission retain ready/spent intent. The app requires a refresh, explicit review/acknowledgement and another refresh. Dismissing a session alone cannot clear the durable journal. The legacy domain/CLI save and approve routes still check idle slots but do not create their own durable intent; external SQL/old builds are not fenced by this feature. Actual native restart testing and eight further kinds remain open.

## Cycle 472 atomic fresh admission

Cycle 472: cycle 471 desktop CI 47671529781 and both Linux Python jobs 47671529794 passed; Windows pending. Cycle 470 full Python matrix passed (47671262709). Fresh fixed-route admission now derives confirmed reference and records the intent within one immediate transaction; production clock sampled under lock before validation and after preparation, regression rolls back without admitting. Existing separate advisory preparation and explicit generation CAS primitive retained. Two synthetic multi-connection tests cover competing write locks, duplicate admission, eligibility revocation between admission and execution, spent retention and explicit acknowledgement without renewed authority. New CI pending; no native acceptance or expanded journal kinds.
The confirmed snapshot and new durable intent share the immediate lock, removing the legacy-writer gap between the original advisory snapshot and admission. Preparation and admission times are sampled under that lock; the executor still revalidates under its own later fenced transaction, including permission/provenance. A concurrent acknowledgement can invalidate the generation before body entry; it is not retry permission. The tests use independent SQLite connections and synthetic fixtures, not real desktop process-kill or native restart testing.
