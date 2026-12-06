# Changelog

## Unreleased (0.1.0-dev)
- Stage exact read-only simulated publication-attempt detail with single-snapshot reservation and history validation, bounded projection and no retry authority.
- Expose explicit exact reservation recovery with bounded native route, strict historical slot projection and app-session manual acknowledgement; no creation attribution or retry.
- Stage exact read-only historical reservation recovery with matching/conflicting/absent states and unavailable error handling; no retry or attempt attribution.
- Expose explicit offline reservation preparation and confirmation in Publishing, with UTC input, local timezone preview and app-session pending/uncertain receipt protection.
- Add fixed bounded desktop reservation bridge, strict plan/receipt projection, canonical plan digest verification and independent UTC/timezone consistency checks.
- Stage explicit offline slot preparation and confirmed reservation with exact draft, account revision, calendar and campaign pacing fences; no execution or retry.
- Expose explicit exact draft recovery in Publishing with strict response projection, app-session ownership, recorded draft inspection and manual acknowledgement; never infer creation success from a matching row.
- Stage exact read-only draft pair recovery with bounded canonical payload verification, matching/conflicting/absent states and unavailable error handling; no retry or creation-attempt attribution.
- Preserve pending, unverified and saved mock draft creation state across workspace navigation and status refresh, with exact session references and explicit manual recovery.
- Expose explicit two-step offline mock draft creation in Publishing, with scoped inventory selection, metadata review, exact confirmation and uncertain-result recovery guidance.
- Add fixed desktop draft creation and export inventory bridges; bind preparation to recorded export digest and fixture account revision/platform and validate exact frontend plans and receipts.
- Add bounded campaign-scoped recorded export selection inventory for offline draft creation, without reading media or exposing file paths.
- Stage explicit hash-bound mock draft preparation and confirmed local creation with existing-schema database access; correct duplicate traceability checkpoint row labels.
- Expose configurable offline export fixture compatibility within draft previews, with strict numeric input and selection-bound comparison results.
- Add bounded native export compatibility bridge and strict desktop fixture response validation with independently recomputed blockers.
- Stage bounded hash-bound desktop export compatibility CLI without arbitrary cover selection; allow a bounded 60-second dependency inventory test subprocess timeout for slower runners.
- Strictly project mock account inventory and change responses, validate deterministic ordering and simulated transitions, and improve unavailable-inventory and stale-state guidance.
- Fix mock draft preview named-type export compatibility with static import inventory; move mock account and export compatibility inspections to read-only access and static fixture capability commands to database-free paths.
- Route legacy mock draft list/preview, calendar list and attempt status through existing-current-schema read-only database connections without persistent inspection diagnostics.
- Align mock draft preview validation with compatibility metadata bounds and project exact offline response fields; suppress review results outside their current selection.
- Expose explicit offline metadata/subtitle compatibility review in draft previews, with immutable draft comparisons and refresh/reset safeguards.
- Add fixed bounded desktop draft compatibility bridge and strict identity-bound reference/result validation ahead of UI integration.
- Stage bounded recorded metadata and translation revision lookup and exact read-only draft compatibility CLI contract.
- Inspect valid calendar reservation drafts directly in an explicitly scoped offline preview, with identity matching and selection reset.
- Connect paginated recorded mock draft selection to desktop Publishing workspace; explicitly validate inventory and preview identity.
- Add bounded read-only mock draft identity inventory for upcoming desktop selection, separate from draft preview or readiness checks.
- Block known stale clip revision references against a loaded snapshot; clear revision fields after failed refresh and explain bounded branding omissions.
- Filter composition review profiles to caption-enabled layouts, require explicit compatible selection and display recorded geometry/encoder requirements without claiming capability.
- Add bounded current branding reference lookup and explicit composition selection without reading template payloads or logo assets.
- Connect recorded timeline and caption reference lookup to desktop clip review, with explicit use actions and strict response projection.
- Stage read-only candidate timeline/caption head reference lookup, with explicit recorded-only semantics and strict scope validation.
- Open scoped clip revision and export lineage reviews directly from selected library records without manual campaign/target ID entry.
- Add independent paginated analytics campaign browsing with explicit cross-page comparison selection and backend-aligned UTC date validation.
- Extend explicit paginated campaign selection to draft and clip reviews; invalidate dependent identifiers and revision references on scope changes.
- Use explicit paginated campaign selection in scheduler, simulated calendar and cost reviews; reset selections on shared page changes or status refresh.
- Add Dashboard onboarding suggestions, all-page status refresh, visible campaign IDs and read-only Schedule navigation to existing review panels.
- Explain fixed desktop launch configuration reasons in setup diagnostics, reconcile reason codes with grouped status and clarify the CLI fallback when the native bridge is unavailable.
- Add read-only Settings setup/prerequisite panel with a fixed argument-free diagnostic route and projected response contract.
- Group offline setup prerequisites by workflow, distinguish unknown from missing and provide fixed redacted troubleshooting guidance.
- Report redacted desktop data-directory launch configuration in offline setup diagnostics without creating or opening app data.
- Require container preflight before unified native probes and pin final independent timing/reference/layout reconciliation (combined schema 6).
- Stage standalone MOV container preflight deriving bounded candidate sample timing before native review, with mandatory local-reference and paired chunk checks.
- Require direct local-reference and paired chunk-layout evidence in combined source timeline schema 5, including exact track/count/byte coverage reconciliation.
- Stage opt-in direct MOV chunk-layout inspection with bounded table capture, actual mdat intervals, local-reference prerequisite and paired layout digest.
- Stage optional direct local MOV reference inspection and bounded two-track chunk overlap review.
- Stage bounded supplied MOV sample/chunk byte-layout validation with strict table extents, single-description mapping and media-data range containment.
- Require MOV sample timing/count reconciliation in combined source-bound timeline schema 4; bind sample timing digest and reject incomplete table evidence.
- Stage optional bounded MOV sample-table timing traversal with exact expected stts runs, stsz sample count reconciliation and composition-offset rejection.
- Reconcile native MOV track IDs against direct track headers; stage bounded constant-duration stts payload review and reset drift fixture between cases.
- Correct MOV inspector Windows path/descriptor stat compatibility while retaining full within-API stability checks.
- Bind direct MOV edit-list review and media grids to unified source/header/audio/video metadata review (combined schema 3); reject unsupported edits before native scans.
- Stage bounded direct MOV edit-list inspection for absent/identity edits, exact movie/track/media durations and unsupported edit/fragmented structures.
- Compose audio and video frame metadata with source/header identities (combined schema 2); handle omitted MPEG-4 field_order only with explicit progressive per-frame flags.
- Stage bounded native video-frame metadata streaming with strict declared cadence and presentation validation, fixed stream selection and stable header checks.
- Stage bounded exact constant-cadence video-frame metadata review with gap, overlap, duplicate, ordering, duration and complete-coverage checks.
- Stage source-bound composed A/V header and streamed audio-frame metadata review with source/executable boundary checks and digest fencing.
- Stage independent bounded A/V declared stream-origin and endpoint review using exact rational comparisons and unambiguous track selection.
- Stage bounded incremental FFprobe frame metadata streaming, shared JSON/compact validation and stable header checks; accept only empty auxiliary FFprobe sections.
- Stage fixed bounded FFprobe audio frame metadata adapter with strict stream/codec/origin/side-data selection and optional native lossless fixtures.
- Canonicalize newly created private source snapshot directories for Windows temporary-path compatibility without weakening fingerprint checks.
- Stage bounded exact-sample-grid audio frame metadata continuity review, including gaps, overlaps, origin, coverage, unsupported timing and fingerprint checks.
- Stage an isolated owned-window sequential decoder context with verified source snapshot and permission/ownership fences; add cancellation and cleanup fixtures.
- Stage read-only sequential PCM attempt ownership, permission and resource policy fence; no decoder or worker activation.
- Compare streamed PCM reference fingerprints and exact synthetic timing windows with sequential decode; test real child failure cleanup and successful retry.
- Stage bounded lazy decoder stdout streaming into private sequential PCM storage, with backpressure, timeout, cancellation, overflow and child cleanup tests.
- Stage private disk-backed sequential PCM reference with explicit byte budget, bounded chunks and window reads, exact EOF coverage and context cleanup.
- Stage bounded sequential PCM decoding and absolute slicing; compare a repeat strict decode in synthetic timing diagnostics without changing production extraction.
- Add independent marker timing diagnostics for offset and resampled lossless fixtures; report exact sample-count and sequential-slice discrepancies without changing extraction safeguards.
- Expand deterministic lossless seek diagnostics to Matroska/FLAC, MOV/PCM and AVI/PCM; reject unsupported profile selections and detect executable drift on sequential mismatch.
- Add deterministic disposable lossless Matroska PCM seek fixture and optional native regression test with independent sequential and absolute window comparisons.
- Add bounded offline absolute PCM reference comparisons and update reviewed read-only desktop IPC test inventories.
- Add read-only desktop execution observation coverage and exact inventory recheck with strict aggregate response validation.
- Add read-only execution observation inventory CLI and version-2 receipt-bound provenance/prerequisite identities; no production authorization.
- Integrate bounded historical execution observation audit into backup/restore, preflight and health; display incomplete audit coverage without blocking recovery copies.
- Correct misplaced configured-worker receipt assertion; stage bounded historical database-only receipt audit without relaxing live eligibility.
- Persist configured experimental window observations atomically with completion and resource release; preserve stopped-worker recovery on database failure.
- Correct receipt-reader fixture helper name collision so all six new tests reach the actual reader.
- Add bounded read-only execution observation reconciliation with exact final attempt and canonical payload checks, and digest-fenced missing-receipt inventory.
- Correct 28 historical migration fixtures to remove the schema-45 observation table before replaying earlier prefixes; keep production migration strict.
- Install schema 45 observation table without backfill; update snapshot and health structural checks and desktop schema contracts.
- Stage a bounded durable execution observation schema and atomic completion helper with isolated rollback fixtures; no migration or worker activation.
- Reconcile ephemeral configured-window execution observations against active attempt ownership, permission and canonical payload before completion.
- Capture exact copied source and extracted PCM byte identities through private shared processing primitives without changing legacy API or enabling receipt persistence.
- Define bounded canonical long-window observation identity and exact PCM hash helper without granting runtime trust or admission.
- Bind exact conversion review and recorded provenance inventory in a separate same-snapshot prerequisite report.
- Inventory exact recorded long-run provenance without claiming native execution attestation or production admission.
- Add a fail-closed proposed local captioned render intent contract with exact review binding and explicit admission prerequisites.
- Bind exact coordinate preparation into advisory conversion review v2 and independently verify its manifest digest in the desktop.
- Add pure advisory coordinate preparation with distinct absolute seek and trim-relative caption clocks, exact caption selection and immutable in-memory projection.
- Add explicit desktop conversion prerequisite review for original or saved corrected captions with exact prior comparison.
- Connect fixed read-only native conversion review transport and validated frontend wrapper.
- Verify exact advisory conversion review fingerprints and disabled production flags in TypeScript.
- Expose a fixed read-only advisory conversion review CLI with mandatory exact caption selection and fingerprint checks.
- Add internal generation-bound advisory conversion review for exact original or saved corrected captions, with explicit production blockers.
- Correct duplicate lineage and draft receipt fixture declarations that prevented long-highlight contract execution.
- Fix offline CI permission assertion and run isolated contracts through Node 24 when the compiler is unavailable, explicitly reporting blocked compiler checks.
- Add an offline desktop source/contract suite runner and separate preinstalled-compiler CI workflow.
- Add explicit desktop caption revision removal review, confirmation, receipt reconciliation and history refresh.
- Connect three fixed native caption removal routes and validated frontend wrappers with exact selection and confirmation checks.
- Add strict desktop caption removal preview, result and historical receipt response contracts.
- Expose exact caption removal preview, confirmed removal and historical receipt CLI operations with existing-database-only wrapper.
- Implement internal confirmed single-row caption removal with atomic generation rotation and disposable concurrency/rollback coverage.
- Bind exact caption removal previews to database generation and add latest-only read-only receipt reconciliation.
- Bind all confirmed caption revision saves to the database generation captured during exact preparation.
- Install schema 44 caption generation state and validate/rotate it in supported snapshot operations; removal remains disabled.
- Stage a bounded caption revision generation fence and retirement receipt design with disposable transaction tests.
- Add read-only exact caption revision removal selection and document safe retention design; no deletion operation.
- Preserve the last verified transient correction request for explicit fresh recovery after a failed preview.
- Add explicit desktop caption revision preparation, plaintext storage confirmation and uncertain-save reconciliation.
- Add desktop historical caption revision browsing and explicit read-only recovery with stale-response guards.
- Connect five fixed native bridge routes and validated frontend wrappers for persistent advisory caption revisions.
- Add strict desktop persistent caption revision response contracts and record fingerprint verification.
- Expose bounded CLI preparation, confirmed saving, historical metadata and recovery for persistent advisory caption revisions.
- Exercise actual caption revision storage quotas, concurrent saves and multi-page recovery with synthetic fixtures.
- Add exact stored advisory caption revision recovery with fresh eligibility and bounded text pages.
- Add bounded text-free advisory caption revision history and exact record lookup with stored integrity checks.
- Add internal confirmed advisory caption revision preparation/save with text-free receipts, exact writer-locked replay and quota enforcement.
- Install advisory caption revision schema 43 transactionally; update snapshot and health inventory and historical migration fixtures.
- Stage isolated advisory caption revision DDL and populated schema-42 structural/rollback fixtures without enabling persistence.
- Define a bounded canonical private advisory caption revision record with exact replay validation and persistence/privacy boundaries.
- Add explicit transient desktop caption text editing with per-cue reset, revision-pinned pagination, bounded patch construction and stale-response fencing.
- Connect fixed read-only native advisory caption page and correction preview routes; preserve private text in bounded UTF-8 stdin and await frontend digest verification.
- Add strict desktop advisory caption page and correction contracts with independent revision and unchanged cue digest verification.
- Expose read-only advisory caption text pages and correction previews through bounded UTF-8 stdin CLI input.
- Reconstruct original advisory caption cues from saved drafts and expose bounded eligibility-checked internal text pages.
- Define bounded in-memory advisory caption text corrections with exact original cue identity and immutable source timing.
- Add lineage-scoped desktop saved draft browsing, exact fingerprint recovery and explicitly requested compatibility replay.
- Add explicit desktop draft preparation, confirmed saving, receipts and uncertain-save reconciliation scoped to a current caption compatibility preview.
- Add actual 100-draft quota, four-page history and concurrent duplicate/last-slot save regression coverage, including native stdout envelope bounds.
- Wire five fixed advisory draft desktop IPC operations, validated save reconciliation and exact historical replay.
- Add strict desktop advisory edit recipe, preparation, receipt, history, lookup and replay validation contracts.
- Expose exact advisory draft preparation, confirmed canonical recipe save, history, lookup and replay through bounded CLI commands.
- Add bounded historical advisory draft list and exact lookup, plus read-only writer-independent replay of saved caption compatibility.
- Add confirmed writer-locked advisory edit draft persistence with exact recipe and parent replay, idempotency and per-lineage quota.
- Install schema 42 advisory edit drafts transactionally; update health and snapshot validation and historical migration fixtures.
- Stage isolated advisory edit draft DDL and disposable integrity/rollback fixtures without advancing installed schema 41.
- Define bounded canonical advisory edit recipes with exact replay settings, strict metadata validation and a separate persistence/retention design.
- Add exact read-only advisory caption/trim desktop IPC and explicit interactive trim/mode compatibility controls.
- Expose read-only advisory caption compatibility CLI and exact desktop response/trim validation with empty-output and digest fences.
- Add read-only advisory caption/trim compatibility preview with exact lineage reconstruction, source interval fingerprints and bounded in-memory SRT validation.
- Add strict advisory source/clip/trim timestamp mapping, preserve projection digests, and document downstream caption/timeline/render coordinate boundaries.
- Add exact read-only desktop save reconciliation, full stored manifest comparison, and explicit found/missing/unavailable status handling.
- Add exact campaign-scoped saved advisory lineage lookup CLI and strict desktop found/missing response contract.
- Add explicit desktop advisory lineage save with fixed confirmed IPC, exact projection validation, idempotent receipts and uncertain-outcome guidance.
- Add fixed read-only advisory lineage history desktop IPC and campaign-scoped historical browser with paging and stored metadata inspection.
- Add strict desktop advisory save/history response contracts and real two-connection duplicate save and multi-page history regression fixtures.
- Add explicitly confirmed advisory lineage save CLI and bounded read-only historical manifest inspection without migration side effects.
- Add internal explicitly confirmed advisory lineage save with writer-locked reconstruction, exact digest checks and idempotent conflict-safe insertion.
- Correct schema-2/3 downgrade fixtures to remove advisory lineage before parent tables; add populated schema-40 journal preservation and schema-41 idempotency regression.
- Install isolated advisory lineage schema 41 with strict digest storage, updated backup/health inventory and migration rollback fixtures.
- Stage isolated advisory clip lineage storage DDL and disposable constraint fixtures; live schema remains unchanged.
- Expose exact advisory clip lineage through bounded desktop IPC and explicit metadata-only inspector/recheck.
- Add strict desktop advisory clip lineage response validation bound to the exact review, proposal, and recorded run configuration.
- Expose read-only advisory clip lineage CLI with optional exact lineage fingerprint recheck and database-preservation regression cases.
- Add internal read-only advisory clip-local lineage projection with source origin, exact review binding and bounded transcript digest; no legacy insertion.
- Expose exact read-only proposal preflight through fixed desktop IPC and explicit per-proposal blocker inspection.
- Correct proposal preflight regression fixture name shadowing; add complete non-simulated long-journal fixture and exact desktop preflight response validator.
- Add read-only exact long-highlight proposal preflight reporting production lineage, runtime, duration and evidence blockers without conversion.
- Add proportional advisory highlight overview with exact timeline geometry, ranked table details and independently tested timestamp formatting.
- Add explicit desktop long-highlight review panel with adjustable duration and proposal settings, ranked timestamped results and exact fingerprint recheck.
- Connect bounded keyword-free long-highlight review to a fixed typed desktop IPC route with exact review recheck; no production candidate creation.
- Prepare strict bounded desktop long-highlight review contract and synthetic regression cases; no IPC or execution controls yet.
- Fence desktop evidence pagination against attempt and window metadata changes with separate schema-2 snapshot digest; preserve full evidence and legacy attempt digest.
- Add scoped read-only desktop attempt evidence inspector with digest-fenced pages and explicit refresh.
- Add strict attempt evidence page validation and fixed read-only desktop bridge route.
- Add bounded read-only attempt evidence pages with whole-journal digest fencing for desktop review.
- Expose bounded read-only long transcription history in the Processing workspace through a fixed campaign/page IPC route.
- Prepare strict read-only desktop long-transcription history response contract and regression fixtures; no IPC or launch controls yet.
- Add read-only experimental attempt evidence review, bind long-highlight journal v2, and correct historical rollback fixture.
- Add schema 40 experimental long transcription attempt evidence, with atomic claim/outcome and recovery tracking.
- Bind long highlight proposals to exact journal and scoring review digests.
- Correct Windows executable stat comparison and add read-only long-transcription highlight previews.
- Add explicitly confirmed experimental configured single-window transcription worker with runtime/model checks and no cache.
- Add bounded transcription executable-byte and package-metadata review with optional preflight comparison.
- Add opt-in single-window decoded PCM sample-count checks to configured long-transcription preflight.
- Add confirmed long-transcription configured-run probe preflight with current model and source checks.
- Add bounded read-only long-transcription run history with recorded window coverage.
- Add explicit configured long-transcription plan creation, retry and confirmed stopped-worker recovery CLI.
- Require an explicit trusted backend data directory for desktop development launches, with no default-data fallback.
- Add read-only desktop dependency metadata inventory and document local native build prerequisites.
- Add an explicitly source-only strict backend TypeScript diagnostic with a virtual IPC declaration.
- Fix reported resource response type narrowing and duplicate declaration; add compiler declaration-conflict checks and record local validation evidence.
- Consolidate transcription-window claim checks and require current crop candidate approval at selection.
- Reuse validated task rows and harden bounded automatic crop selection.
- Remove duplicate stage policy scope reads while retaining independent active checks.
- Consolidate schedule activity counts and read-only reservation diagnostics.
- Share the bounded next-campaign rotation lookup between scheduler dispatch and readiness diagnostics.
- Consolidate campaign progress policy flags and media task count queries.
- Combine dynamic render policy reads and avoid duplicate task fetch during atomic claims.
- Allow one additional bounded candidate window for explicitly requested automatic rendering.
- Centralize guarded selection predicates and support explicit finite ordered candidate continuation.
- Prefilter known stale crop model and sampling-interval hints while retaining full plan validation.
- Prefilter provably mismatched crop-plan reference hints for automatic dynamic rendering.
- Preserve ambiguous device hints for validation and reject unknown devices before worker reservation.
- Exclude recognized outdated automatic dynamic render profiles from the bounded selection window.
- Isolate and harden the queue inspection response validator with compiler-backed behavioral fixtures.
- Expose read-only queue inspection through the bounded desktop bridge and task-history panel.
- Add read-only paginated media queue inspection and make malformed JSON regression deterministic across runtimes.
- Distinguish bounded media selection limit from empty queue and sanitize automatic worker selection failures.
- Route known opposite-device tasks before bounded candidate validation to reduce device-specific starvation.
- Remove per-candidate request lookups during bounded media task selection while retaining request integrity checks.
- Batch discovery enqueue selection while preserving retry cooldowns and active-job deduplication.
- Use consistent single-statement global reservation and discovery lease counts.
- Consolidate scheduler queue queries and reduce synthetic analytics aggregation allocations.
- Batch page-scoped campaign dashboard counts and policy lookups without changing report format.
- Reduce clip history queries and skip unnecessary source verification for ineligible historical export details.
- Bound source fingerprint and snapshot reads against observed size; reject oversized processing inputs before hashing.
- Bound historical export verification by canonical digest and renderer size limits; retain invalid prepared reservations.
- Expand offline frontend source validation to nested modules, missing stylesheets and symbolic links.
- Run offline desktop source and contract checks during regression discovery when an installed TypeScript compiler is available.
- Enforce fixed clip profile and read-only integrity report consistency in the desktop frontend.
- Validate scheduler ownership/admission and mock calendar retry and aggregate consistency in desktop reports.
- Reject non-string IPC enum values without coercion; extend bounded desktop review regression coverage.
- Expanded disposable offline workflow regression coverage for stale media, ambiguous attempts, and interrupted ownership across read-only reports.
- Added desktop read-only clip revision, composition and export review.
- Added desktop read-only scheduler and offline calendar review panels.
- Guarded fixed desktop IPC routing and bounded read-only diagnostic request handling.
- Added permission and maintenance response consistency checks and offline contract tests.
- Added exact cost-report consistency checks and offline TypeScript contract tests.
- Corrected release gate inventory test to recognize titled gate rows.
- Added traceability drift guards and follow-up evidence checkpoint.
- Added read-only database maintenance diagnostics to desktop Settings.
- Added desktop campaign cost and runtime review with read-only IPC.
- Added read-only mock calendar and attempt state review.
- Added revision-bound offline metadata draft compatibility review.
- Added read-only scheduler readiness and durable ownership diagnostics.
- Added read-only export quality and lineage review with optional bounded output hash.
- Added revision-bound caption and branding composition preflight.
- Added read-only exact timeline revision render preflight and regression coverage.
- Corrected long-transcription readiness test fixture transaction boundaries.
- Added read-only advisory long transcription readiness and explicit model asset verification.
- Added read-only permission review summaries and inspection history state totals to existing desktop views.
- Improved folder and library review focus and fenced delayed editor responses by view scope.
- Added offline desktop syntax/import checker and static local-module regression guards.
- Fixed literal SQLite internal-name filtering in read-only schema diagnostics.
- Isolated optional worker timing failures from task outcome and durable export recovery.
- Consolidated acceptance dependencies and prepared a separate independent follow-up backlog.
- Reconciled work-package evidence against observed regression test modules while preserving outstanding gates.
- Mapped the independent work packages to roadmap scopes and updated completed fixture CI evidence.
- Consolidated commit-scoped release evidence and outstanding acceptance gates.
- Added disposable offline end-to-end workflow, simulated-input and revocation regression tests.
- Added static desktop build configuration guards and native release evidence checklist.
- Added offline prerequisite inventory and setup troubleshooting with five regression tests.
- Added shared inline confirmation focus handling and remaining discovery table/status improvements.
- Improved desktop table captions, keyboard scrolling, form validation explanations and status feedback.
- Added desktop keyboard navigation, visible focus, queue table semantics and responsive layout foundations.
- Added bounded aggregate-only retention and unlinked-record review without deletion or recovery.
- Added fixed-query read-only database planner diagnostics and five regression tests.
- Added disposable historical-prefix migration and rollback fault-injection matrix without production migration hooks.
- Added bounded read-only database health diagnostics and corrected a disposable corruption test fixture.
- Hardened CLI diagnostic redaction and non-migrating activity logging; documented native trust and dependency boundaries.
- Hardened desktop request JSON and lexical local path validation, moved native campaign payloads to stdin, and added malformed-input regression tests.
- Added read-only desktop backup/recovery preflight panel and typed IPC with four Python regression tests.
- Added confirmed snapshot creation and restore with advisory preview binding, copied-manifest check and stopped-worker/paused-campaign safeguards.
- Added read-only database backup/restore preflight, non-overwriting destination checks, database-only manifest and eight regression tests.
- Added single-snapshot combined campaign cost/runtime report with explicit non-additive coverage and five regression tests.
- Removed circular runtime/publishing import dependency and added fresh-process import-order regression tests.
- Added schema 39 queued media attempt runtime journal, monotonic timing, interruption-aware reports and migration/backup regression coverage.
- Added revision-checked local electricity scenario preferences and explicit saved cost report selection; six regression tests.
- Added bounded informational inspection runtime and electricity cost preview with caller-supplied assumptions and seven regression tests.
- Use the current schema constant in historical upgrade assertions to avoid stale version expectations.
- Fixed historical migration test setup for schema 38 without relaxing production migration validation.
- Added schema 38 isolated synthetic learning revision history, explicit preview/apply/reset/status CLI and eight regression tests; no production consumer.
- Added offline bounded synthetic learning proposals, independent source-group holdout checks, fixed five-point adjustment, transparent integer loss evidence and eight regression tests; no application of weights.
- Initialized repository, Python CLI, local discovery and SQLite metadata storage.
- Added initial regression tests and roadmap.
- Added unvalidated Tauri/React desktop shell with fourteen navigation views and explicit disconnected state.
- Added persistent deferred-work and development-status documents.
- Added versioned source-count dashboard contract, two unit tests and a fixed native status bridge; desktop integration unverified.
- Added allowlisted JSON diagnostics on stderr, local and mock discovery adapters, preview-only mock publishing contract, and six regression tests.
- Added transactional database schema version 2, legacy record preservation, typed resource preferences and five regression tests.
- Added SQLite snapshot backup, trusted-backup restoration to a new directory, CLI commands, and six regression tests.
- Added schema v3, persistent campaign preferences, create/list/edit/duplicate/pause/resume commands, safe manual and paused defaults, and seven regression tests.
- Added schema v4, campaign-specific local discovery sources, filename filters, explicit discovery scheduling ticks, persistent history and six new regression tests.
- Added schema v5, persistent local discovery jobs, priority claims, lease recovery, retry limits, queued cancellation, worker command and nine regression tests.
- Added worker lease renewal, bounded metadata batches outside traversal, policy checks between batches, direct/queued scan exclusion and five regression tests.
- Added dashboard status contract v2 with real local discovery job state counts, desktop source integration, metadata-only provider/filter contracts, and six additional regression tests.
- Added bounded offline YouTube video-resource and video RSS parsers, schema v6 external metadata storage, campaign associations and seven regression tests.
- Added offline metadata import/list CLI, non-destructive retention preview, schema v7 local processing permissions with fingerprint, expiry and revocation, and five regression tests.
- Added explicit reviewed-permission CLI, bounded verified media snapshots and seven synthetic regression tests.
- Added local FFprobe inspection, bounded temporary FFmpeg PCM extraction interface, permission recheck, media inspection CLI and eight regression tests.
- Added schema v8, timestamped transcript contracts, labelled fixture transcriber, verified local transcription orchestration and eight regression tests.
- Added optional local Faster-Whisper adapter, explicit inference CLI, CPU/CUDA configuration, local asset validation and six mocked regression tests.
- Added validated transcript retrieval, production provenance and current permission checks, deterministic highlight preview CLI, and nine regression tests.
- Added schema v9, persistent fingerprint-bound clip candidates, explicit review commands, exact-window deduplication and seven regression tests.
- Added approved-candidate H.264/AAC MP4 rendering, codec/duration/decoding validation, exclusive output export, and eight renderer tests including conditional native synthetic smoke.
- Added schema v10 persistent rendered clip library, prepared/exported/failed journal, output integrity and eligibility checks, listing and verification CLI, and six regression tests.
- Added fixed 1080x1920 center-crop and letterbox render profiles, vertical QC, profile provenance and five regression tests including conditional native integration.
- Added clip-relative segment/word-group SRT captions, safe no-overwrite sidecar export, final eligibility checks and nine regression tests.
- Added fixed outline/box vertical burned-in caption profiles, bounded ASS encoding, private two-pass rendering and seven regression tests.
- Added schema v11, persisted ASS caption digest, fenced export ownership leases and explicit prepared-export reconciliation, plus six regression tests.
- Added encoder inventory, explicit NVENC synthetic preflight, five fixed GPU profiles, opt-in preflight CPU fallback and eight regression tests.
- Added Linux/Windows resource telemetry, optional NVIDIA telemetry, deterministic admission checks and discovery queue concurrency enforcement; nine regression tests.
- Added schema v12 shared media admission slots, volume-aware CLI checks and offline subject crop planning; ten new tests.
- Added optional local cascade detector, verified grayscale frame sampling, crop preview CLI and seven regression tests.
- Added schema v13 persistent crop plans, numeric dynamic crop filter, experimental subject render profile, output provenance and five regression tests.
- Added dynamic caption/GPU profiles, source orientation and timeline guards, and five regression tests including conditional native synthetic motion/sampling.
- Added schema v14 durable explicit transcription/render tasks, shared resource admission, provenance checks and conservative interruption handling, with nine regression tests.
- Added priority-based one-shot dispatch, atomic task-to-export journal linkage and explicit task reconciliation; four regression tests.
- Added schema v15 per-campaign opt-in highlight policy, resource-aware one-shot transcription-to-highlight workflow, atomic completion records and seven regression tests.
- Added schema v16 approved-candidate rendering workflow, fixed layout/output policy, rotating candidate scan and atomic task linkage; six regression tests.
- Added schema v17 permission-bound automatic transcription scheduling, persistent run linkage and highlight scan fairness; seven regression tests.
- Added unified bounded local automation tick, optional automatic-only worker dispatch, aggregate campaign progress and five regression tests.
- Added read-only desktop status snapshot, bounded campaign summaries, dashboard/campaign/processing UI integration, concurrent bridge stdout drain and four backend tests.
- Added bounded campaign pagination, explicit desktop pause/resume controls, stale-mode protection and four Python tests.
- Added desktop campaign creation/edit/duplication, optimistic revision checks, bounded typed requests and six Python tests.
- Added desktop media task history, pagination/filtering, confirmed queued cancellation and transcription retry, stale-attempt/duplicate guards and six Python tests.
- Added desktop source/permission/clip library views, paginated search, checked transcript preview, stale-review protection and export verification with six Python tests.
- Fixed three desktop library test errors caused by shadowed helper name. Added registered-source permission management, stdin evidence, stale revision checks and six new tests.
- W001: added desktop campaign-scoped discovery folders, disabled-by-default registration, filter editing and state controls; seven Python regression tests.
- W002: added resource-aware bounded desktop metadata scan, atomic failure history, explicit confirmation and seven backend tests.
- W003: discovery queue UI, bounded filtering, stale-revision queued cancellation and read-only lease/recovery indicators; seven backend tests.
- W004: bounded offline metadata import previews and revision-checked apply, scoped metadata pages and shared-record retention previews; eight Python tests.
- W005: offline provider capability matrix, Twitch fixture parser, RSS coverage and normalized parser errors; corrected Windows metadata stat comparison and added eight tests.
- W006: scoped source audit, stable sorting, historical duplicate grouping, missing/modified indicators and read-only refresh preview; six tests.
- W007: versioned structured permission assertions, expiration warnings, revocation impact and local export manifest CLI reports; six tests.
- W008: schema 18 inspection history, explicit resource-gated synchronous probe jobs and sanitized failure results; seven tests, migration/backup fixture updates and W007 test transaction fix.
- W008 follow-up: desktop read-only inspection history, typed IPC and three history regression tests; documented long-running probe/recovery blocker.
- W009: bounded segmented audio plans/extraction, source-relative timestamps and conservative overlap handling; nine synthetic tests. Legacy prefix transcript unchanged.
- W010: schema 19 permission-bound long transcription journal, owned window reservations, explicit retry/recovery and deterministic merge/status; seven tests and migration/backup updates.
- W011: schema 20 local model fingerprints, validated campaign preferences, package metadata diagnostics and desktop inventory; eight tests and migration/backup updates.
- W012: schema 21 opt-in permission-bound long-window cache, integrity validation, hit/miss counts and retention preview; five tests. Correct Windows directory-entry identity comparison.
- W013: optional measured language confidence with backward-compatible payloads, read-only timing/coverage diagnostics and normalization review; eight tests.
- W014: typed local scoring interface, fixture parser and fixed literal-loopback Ollama adapter with bounded structured results and sanitized errors; nine mocked tests.

- Added fixture-only semantic ranking comparison with transcript segment evidence, normalized integer weights, stable ordering and deterministic heuristic fallback; six regression tests.

- Added permission-gated internal highlight context review with sentence-boundary signals, opening hook cues, evidence and seven regression tests.

- Fixed W016 test import; added deterministic duplicate-aware highlight selection, configurable thresholds, synthetic pair fixtures and seven regression tests.

- Added simulated anonymous speaker/scene timeline, turn coverage diagnostics, speaker-associated crop preview and seven regression tests.

- Added simulated shot-aware crop tracking with label continuity, bounded missing-observation hold, recentering, shot reset and eight regression tests.

- Fixed crop-plan list dispatch; added opt-in invalid-plan reporting, linked crop provenance rechecks for export/library/recovery, orientation guards and four regression tests.

- Added opt-in dynamic automatic rendering from existing verified crop plans, pinned provenance, policy fencing and four tests. Automatic plan-generation jobs remain pending.

- Added schema 22 persistent explicit crop-generation tasks, pinned cascade asset digest, resource ownership, atomic plan/task completion, stopped-worker recovery and seven tests.

- Added schema 23 opt-in crop-generation campaign policy, bounded automatic scheduling and worker, crop policy-aware render linkage, CLI task controls and five regression tests.

- Added fixed vertical interview split-screen and blurred-background render profiles, matching NVENC fallback, strict composite source/output checks and four regression tests.

- Added schema 24 non-destructive timeline edit revisions, bounded trim and crop keyframe validation, stale-save and provenance checks, and eight regression tests.

- Added bounded local PNG thumbnail generation, scoped opaque handles, integrity and provenance checks, expiring in-memory cache and eight regression tests.

- Added scoped export detail, candidate lineage, bounded integrity summaries, explicitly confirmed repeat-render queue requests, CLI controls and seven regression tests.

- Added schema 25 caption editing, validated timing/text, immutable revisions, explicit approval, trusted ASS compilation and eight tests.

- Added schema 26 approved caption revision-to-render linkage, export provenance, historical verification and sidecar handling, explicit CLI controls and four regression tests.

- Added fixed word-highlight and word-pop caption styles, actual word timing selection, bounded animation and safe-zone presets, CPU/NVENC profiles and six regression tests.

- Added schema 27 versioned campaign branding templates, validated static PNG references, fixed font/color presets, trusted ASS preview compilation, logo geometry and seven tests.

- Added optional fixed loudness-normalized vertical render profile and stereo audio diagnostics with review-only silence trim suggestions.
 Seven regression tests include a conditional native synthetic A/V timing check.

- Added bounded incremental media stdout capture, child cleanup and cancellation predicate, disk-space preflight and six lifecycle/space tests.

- Added explicit export quality inspection with verified snapshots, decoder status, sampled black-frame and audio diagnostics, duplicate hints, CLI and seven tests.

- Added desktop resource preferences page, atomic stale-save protection, admission explanations, fixed IPC commands and six backend tests.

- Added configurable VRAM admission floor, explicit configuration-bound memory estimate previews, optional thermal admission checks, safer telemetry handling and seven regression tests.

- Added schema 28 durable queue-only scheduler, fair campaign rotation, explicit stop/recovery controls and eight regression tests.

- Added schema 29 opt-in campaign processing schedules, timezone-aware overnight windows, durable UTC pacing, observed concurrency gate and eight tests.

- Added desktop workflow policy editors, writer-locked revision checks, unified read-only progress preview and seven backend tests.

- Added schema 30 bounded allowlisted activity diagnostics, severity/category filters, desktop Logs view, non-overwriting JSON report and seven tests.

- Added schema 31 credential-free mock account capability and lifecycle records, Accounts panel, CLI and eight regression tests.

- Added schema 32 offline publication drafts, provenance and duplicate checks, fixture metadata validation, CLI and desktop preview, eight tests.

- Added schema 33 offline publication reservations, timezone-aware local-day caps, UTC spacing, duplicate checks and eight tests.

- Added schema 34 durable mock attempt ledger, stable logical idempotency, explicit reconciliation, bounded cooldown and eight tests.

- Added five offline fixture adapter contracts, strict outcome normalization, ledger integration and a non-overwriting local review manifest.

- Added versioned offline export compatibility presets, bounded configurable limits, caption and cover checks, deterministic reports and seven tests.

- Added schema 35 local metadata authoring, exact-cue fixture suggestions, hashtag validation, immutable revisions and explicit review.

- Added schema 36 reviewed translation revisions, exact offline fixtures, preserved timings and non-overwriting SRT/VTT export.

- Added schema 37 synthetic daily metric imports and campaign/clip summaries, explicit missing values, replay safety and eight tests.

- Added bounded synthetic analytics dashboard, campaign comparisons, paired watch/completion metrics, safe CSV and desktop viewer source; seven tests.
