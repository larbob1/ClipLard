# Offline setup and troubleshooting

ClipLard is a development build, not a release-ready installer. Use a trusted checkout and dedicated Python environment. The Python core requires 3.12+ and has no declared mandatory third-party runtime dependencies.

## Start with a no-install inventory

From the repository root:

```sh
python -m cliplard setup-diagnostics
python -m cliplard --help
```

The inventory reports the current Python/SQLite versions, presence of fixed tool names on PATH, optional package metadata and whether CLIPLARD_PYTHON names an absolute existing file. It does not execute tools, verify their identity, open the database, test GPU/model runtime, contact a service or install packages. Paths and environment contents are not included. Detected does not mean trusted, compatible or operational.

## Offline backend

Use a separately chosen, empty fixture directory for status and tests. Status can initialize or migrate a database, so do not point development commands at your only copy of real data.

```sh
python -m cliplard --data-dir ./fixture-data status
python -m unittest discover -s tests -v
```

For an isolated installed backend, use a trusted Python 3.12+ virtual environment and an audited local wheel/source artifact. Build requirements (setuptools >=68 and wheel/build tooling as needed) must already be available. Installing from reviewed local wheels with pip's --no-index option is offline only when all required artifacts are already present. Do not fetch or install dependencies implicitly. The native bridge requires a non-editable installed backend because it launches Python in isolated mode.

## Desktop and optional native processing

Node.js 22 is the documented development baseline, plus npm, Rust stable, a supported native toolchain and Tauri OS prerequisites. Consult the matching Tauri 2 documentation. The setup inventory does not check Node/Rust versions, system WebView libraries, Windows SDK or compiler components. Native dependency lockfiles, reviewed caches, resolved licenses and audits are required before a reproducible offline desktop build can be claimed. No complete offline native bundle exists yet.

FFmpeg/ffprobe support local probe/render paths; faster-whisper, CTranslate2 and PyAV are optional transcription dependencies, and OpenCV is optional for subject detection. Models must be locally supplied and separately validated. An NVIDIA tool on PATH is not evidence of working CUDA or NVENC. No model download or inference is initiated by the inventory.

## Troubleshooting

| Inventory or symptom | Review |
|---|---|
| Python minimum not met | Use a trusted Python 3.12+ interpreter. |
| Tool not detected | Check installation and the launch environment PATH; do not assume the tool is absent everywhere. |
| Desktop interpreter not configured/absolute/file detected | Set CLIPLARD_PYTHON to the trusted installed backend's absolute interpreter path in the launch environment; a file alone proves nothing. |
| Native backend unavailable | Check matching backend version and isolated installation. Browser-only Vite cannot invoke Tauri IPC. |
| Optional packages not detected | Metadata is absent in this interpreter; optional local AI features remain unavailable until separately verified. |
| Database compatibility concern | Use database-health for read-only checks and a trusted new backup destination; do not auto-repair. |

No real account connections, publishing authorization, paid services, downloads or user-data modifications are required for this inventory. See SECURITY_BOUNDARIES.md and the desktop accessibility checklist for remaining native release gates.

## Long transcription preparation

`python -m cliplard --data-dir <existing-data-dir> long-transcription-readiness <campaign-id> <source-id> --total-ms <duration-ms> --ram-bytes <estimate> --vram-bytes <estimate>` reviews a current-schema database and caller duration/memory assumptions. CPU configurations require zero VRAM estimate. Optional `--verify-assets` reads registered local model bytes (up to 16 GiB); use only a trusted local model directory. No model load, media-byte read, resource sampling, subprocess, job creation or permission grant. Unknown CLI resource measurements intentionally block admission. Report exit 0 means a report was produced, not readiness to launch. Actual duration, trusted runtime identity, source permissions and measured resource admission must be rechecked at execution; production integration is still deferred.

## Timeline render review

`python -m cliplard --data-dir <existing-data-dir> timeline-render-preflight <campaign-id> <candidate-id> --revision <revision> --revision-sha256 <digest> --profile <fixed-profile>` checks the latest saved timeline against current local processing permission and reads source bytes for eligibility. No media decoder, encoder, output creation or worker reservation. Review fingerprint is not a launch token. Exit 0 means advisory report produced, not that the edited timeline can be rendered. Native media geometry, edited captions and keyframe application remain unverified.

## Composition review

`composition-preflight` uses the same campaign, candidate, timeline revision/hash and fixed caption-compatible profile as `timeline-render-preflight`, plus `--caption-revision` and `--caption-sha256`. Optional branding requires all of `--template-id`, `--template-revision`, `--template-sha256`. Whole captions within trim are rebased; partial or centisecond-rounded-away cues are rejected. Outside cues are counted, not exported. The report contains timing and hashes, not subtitle text or logo bytes. Reads source and optional bounded logo bytes; no native render, font verification, file creation or launch permission.

## Export quality and lineage review

`python -m cliplard --data-dir <existing-data-dir> export-quality-review <campaign-id> <clip-id>` summarizes recorded export lineage, approval, permission status, metadata and duplicates. Optional `--verify-bytes` hashes only the selected finalized output within the existing 256 MiB limit. Stored crop/caption payload matches do not establish rendered geometry or subtitle correctness. Decoded QC is not stored by the existing inspector, and timeline/branding export links are not supported. No decoder, source-byte check, task, recovery, publication or migration. Exit 0 indicates a report, not approval or quality certification.

## Scheduler readiness review

`python -m cliplard --data-dir <existing-data-dir> scheduler-readiness <campaign-id>` reviews current durable scheduler ownership, the next rotation candidate, configured schedule restrictions and queue records. Optional `--at-utc` applies a supplied epoch to the current database snapshot, not a historical reconstruction. CPU/GPU admission uses unknown measurements by default. Next rotation candidate is not necessarily eligible. Running records are not proof of live processes; unlinked reservations may be active and expired discovery leases are not recovery authorization. No dispatch, service startup, recovery, migration or resource probing.

## Offline metadata draft review

`metadata-draft-review <campaign-id> <draft-id> --draft-sha256 <digest> --metadata-revision <revision> --metadata-sha256 <digest>` compares exact approved title/description with an existing immutable mock draft. Optional subtitle translation requires `--target-language`, `--translation-revision`, and `--translation-sha256`. Reads source and export bytes for local provenance; outputs private proposed metadata and subtitle digest, not subtitle text. Hashtags remain separate, translated titles/descriptions are unsupported. No platform contact, draft modification or permission to publish.

## Offline calendar and attempt review

`python -m cliplard --data-dir <existing-data-dir> mock-calendar-review <campaign-id> [--page <page>] [--at-utc <epoch>]` reviews the current stored mock calendar and attempt histories. It uses 25-row pages, bounded at 1000 reservations, and reports daily counts excluding invalid records. A supplied time is applied to the current snapshot, not a historical reconstruction. Open retry windows are timing observations only; no source-byte verification, dispatch, retry, reconciliation, account connection or publication occurs.

## Desktop dependency inventory

From apps/desktop, `npm run check:dependencies` reads only the fixed declared package metadata and npm/Cargo lockfile presence; it requires Node but not installed frontend dependencies. Missing or unknown metadata is not a runtime verdict. See [NATIVE_BUILD_CHECKLIST.md](NATIVE_BUILD_CHECKLIST.md) for the host-specific prerequisite review and approval boundaries. The separate `npm run check:backend-types` uses a virtual IPC declaration and is not an actual Tauri typecheck.

Desktop development builds additionally require the launch-environment variable `CLIPLARD_DESKTOP_DATA_DIR` to name an existing absolute trusted backend data directory. Use a new empty fixture directory for testing; the native launcher does not fall back to the normal application database. See [desktop README](apps/desktop/README.md). CLI defaults are unchanged; use explicit `--data-dir` for CLI smoke tests. Native runtime, path-race and WebView cache isolation are still unverified.

## Configured long transcription plans

After explicit trusted local model registration and campaign preference selection, use `long-transcription-readiness` to review the recorded config SHA-256. With an eligible source and resumed campaign, `long-transcription-create CAMPAIGN_ID SOURCE_ID --total-ms MS --config-sha256 SHA256 --confirm-plan` creates a durable queued window plan, checking registered model bytes and current source permission; optional `--core-ms` and `--context-ms` use existing bounded planner rules. Duration is caller-supplied, not verified by a decoder. No model is loaded, worker launched, resource reserved, runtime verified or cache reuse authorized. `long-transcription-status CAMPAIGN_ID RUN_ID` shows progress. `long-transcription-retry CAMPAIGN_ID RUN_ID INDEX --expected-attempts N --confirm-retry` explicitly requeues a failed eligible window; `long-transcription-recover-stopped CAMPAIGN_ID RUN_ID INDEX --expected-attempts N --confirm-stopped` releases an interrupted reservation only after the operator confirms the actual worker has stopped. Never recover by age alone. Use explicit `--data-dir` before every subcommand; these commands use ordinary migrating storage. Actual production window execution, duration/runtime identity verification, desktop integration and downstream transcript conversion remain deferred.

## Recorded long-transcription history

`python -m cliplard --data-dir <existing-data-dir> long-transcription-list CAMPAIGN_ID --page 0` reads a current-schema existing database without initializing or migrating it. Returns up to 25 runs in descending creation order (ID tie-break), recorded state totals, core coverage, device and configuration digest, without source paths, transcript payloads or model asset paths. Page clamps to last available page. Recorded completion is not payload integrity, current permission, measured duration, runtime verification or launch authorization.

Before a production worker is exposed, require a fresh scoped source snapshot, audio coverage and duration validation using the trusted installed probe/decoder, exact registered model preference and byte rechecks, actual resource admission, pinned execution identity and pre/post inference fences. Package version metadata alone is not runtime identity; leave reusable cache disabled until runtime provenance is established. Do not treat probe container duration alone as exact decoded audio coverage. Actual native validation remains deferred.

## Explicit configured-run probe preflight

`python -m cliplard --data-dir <fixture-data> long-transcription-preflight CAMPAIGN_ID RUN_ID --ffprobe <absolute-trusted-executable> --confirm-probe` reserves an inspection slot, checks registered model bytes and configuration, copies eligible local source bytes into a temporary verified snapshot, and executes the bounded existing FFprobe metadata probe. Rechecks permission, run and model configuration after the probe. Reports nearest-millisecond container duration agreement, audio presence and optional dependency metadata. It does not measure decoded audio coverage, load an inference engine, claim a transcription window, increment attempts, authorize cache use or grant launch permission. Matching container duration is advisory, not verified audio duration. Uses ordinary migrating storage; review only a trusted fixture or explicitly selected application database. Actual native probe tests for this command remain pending.

Optional `--ffmpeg <absolute-trusted-executable> --window-index N` on the confirmed configured-run preflight checks exactly one planned window after container duration and audio presence agree. It uses the same bounded PCM extraction as the internal transcription worker, verifies 16 kHz mono signed 16-bit PCM sample count, and rechecks permission and model assets after decoding. Both options must be supplied together. No sample count is reported for failed extraction; the report distinguishes exact sample count, failed decode and not attempted. A successful window does not prove seek accuracy or whole-source audio coverage. Native decoder and runtime validation remain outstanding. No inferred launch authorization, worker claim or cache use.

## Transcription runtime byte review

`python -m cliplard long-transcription-runtime-review --ffmpeg <absolute-trusted-executable> --ffprobe <absolute-trusted-executable> --confirm-review` hashes the resolved executable bytes (Python and both media tools, at most 512 MiB each), records installed inference package metadata and returns a deterministic review SHA-256. Does not execute tools, import inference packages, inspect personal media, initialize databases or install dependencies. Supply `--expected-review-sha256` to compare a subsequent review, or add it to the existing single-window preflight to recheck before and after probing/decoding. It is only an advisory byte/metadata comparison, not executable authenticity, installed package code/shared-library provenance, loaded module identity, a hostile-filesystem defense, runtime attestation, or cache/launch authorization. Actual CPU/CUDA inference, decoder seek accuracy and worker integration remain pending.

## Experimental configured window execution

The source-level `long-transcription-work-window CAMPAIGN_ID RUN_ID INDEX` command requires `--expected-attempts`, `--config-sha256`, `--expected-review-sha256`, trusted absolute `--ffmpeg` and `--ffprobe`, positive `--ram-mib` and device-appropriate `--vram-mib` (zero on CPU), and `--confirm-experimental-work`. Optional trusted `--nvidia-smi` provides GPU admission measurements. Use only an explicitly trusted installed environment and disposable eligible media for initial validation; this command actually loads the local inference engine and is not an advisory review. Admission uses caller memory estimates, not measured model peak. It claims one window, probes the same verified source snapshot, requires exact decoded sample count, rechecks model and executable review before and after inference, and checks stored configuration at claim/commit. Detected drift discards the result. Cache disabled, no legacy transcript conversion, no automatic dispatch. Runtime package/library identity, seek accuracy, timeout/isolation of native inference and actual CPU/CUDA acceptance remain unverified. Exit 0 reports journal outcome; inspect window state, not just exit code. No instruction to execute this on the owner's computer now.

## Long transcription highlight preview

`python -m cliplard --data-dir <existing-data-dir> long-transcription-highlights CAMPAIGN_ID RUN_ID` uses the existing deterministic heuristic scorer on a complete permission-checked, digest-validated merged journal, including source-relative timestamps beyond 600 seconds. Optional `--min-ms`, `--target-ms`, `--max-ms`, `--keyword` and `--limit` match the existing highlight scorer. Simulated runs remain labelled and are advisory only. Opens existing current-schema storage read-only, does not initialize or migrate a database, and writes no transcript, candidate or export. No automatic clipping or publication permission. Runtime verification and production lineage integration remain deferred. The executable review now compares common size/mtime across Windows path/descriptor stat APIs and retains full within-API change checks; POSIX retains strict cross-API identity comparison. Not a hostile-filesystem defense.

Long-transcription highlight previews now include a journal SHA-256 (run identity, source/permission binding, model configuration and ordered completed window payload digests/attempts), a review SHA-256 binding scoring settings and exact suggestions, and deterministic proposal digests. Use `--expected-review-sha256` to compare against a prior review. Any changed recorded journal content or scoring setting invalidates the old review. These are advisory provenance identifiers, not persisted candidate IDs, approval, runtime attestation or permission to render. Existing production candidate and transcript contracts are unchanged; per-window runtime evidence must be durably recorded and independently validated before real long-run clip persistence can be enabled.

Schema 40 records experimental configured-window attempt evidence separately from historical window results. Each claim atomically stores attempt number, configuration digest, runtime-review digest and start time. Completion binds the recorded payload digest; failure or confirmed stopped-worker recovery records only the stable outcome/error code. Retry creates a separate row. Older attempts are not backfilled. These records are not full runtime attestation, measured inference duration, cache approval or production eligibility. Backup and health inventories include the new table. Before upgrading any actual user database, retain a verified backup; only disposable CI migration fixtures are being exercised in this development cycle.

`long-transcription-evidence CAMPAIGN_ID RUN_ID` reads existing schema 40 storage without migration, media access or inference. Returns at most 768 recorded attempts, missing-record counts, current completed-window evidence coverage and a deterministic evidence digest. Validates current journal/attempt relationships and recorded digest bindings, but does not verify payload bytes, current permissions or runtime authenticity. Long-highlight previews separately validate payload bytes and source eligibility and now bind the attempt evidence digest into journal version 2; previous review digests intentionally require fresh review. Missing legacy evidence is explicit; no production conversion, cache or render authorization.

The existing `desktop-clip-review` stdin JSON contract also accepts `mode: references`, exact `campaign_id` and candidate `target_id`, and empty `options: {}`. Returns only the recorded latest timeline and caption references (revision, SHA-256, creation time and caption approval time), with explicit unverified payload and eligibility flags. It never selects an older approved caption when a newer draft exists. Existing current-schema database only, no initialization/migration, no media or payload read. Final timeline/composition preflight independently validates all references and current eligibility. Native desktop routing and branding selection remain future work.

The recorded clip reference response is now schema version 2 (database schema unchanged). It additionally returns `branding` (up to 25 ordered current template ID/revision/SHA-256/creation references) and `branding_truncated`. No template payload or logo bytes are accessed; composition preflight still validates the exact current template and style.

The `desktop-draft-inventory` CLI accepts bounded stdin JSON with exact `campaign_id` and `page` (0–39). It opens only an existing compatible database read-only and returns 25 recorded mock draft identities per page (draft, clip, fixture account, platform, creation time), total count, and explicit unchecked integrity/eligibility/readiness flags. It does not inspect metadata payloads, verify media or grant publication permission. Use the separate existing mock preview for checks. Desktop routing is not yet exposed.

The desktop Publishing panel now routes recorded draft inventory through a fixed bounded IPC command; the separate mock draft preview remains unchanged. No real account or platform connection is enabled.

The new `desktop-draft-review` bounded stdin JSON command accepts exact fields `mode`, `campaign_id`, `draft_id`, `options`. In `references` mode options must be empty; response contains recorded draft identity/hash, latest platform-specific metadata head and up to 25 ordered latest translation language heads, with recorded approval timestamps and truncation indicator. No payload/media or account readiness checks. In `review` mode options must contain `draft_sha256`, `metadata_revision`, `metadata_sha256`, `target_language`, `translation_revision`, `translation_sha256` (the last three all null for metadata-only review). This delegates to the existing exact read-only draft compatibility report. No live posting or draft writes; native desktop routing not yet exposed.

The legacy `mock-drafts`, `mock-draft-preview`, `mock-calendar` and `mock-attempt-status` commands now require an existing current-schema database and use SQLite read-only/query-only access. They do not initialize or migrate databases or persist diagnostic events. Existing stderr diagnostic codes, result contracts and provenance checks remain. SQLite WAL bookkeeping may still occur; these are not immutable filesystem snapshots. Initialize or upgrade using the appropriate separate setup command before inspecting.

`mock-accounts` and `mock-export-compatibility` now also require an existing current-schema database and do not write persistent diagnostics; explicit setup remains necessary for first use. Static `mock-export-presets` and `mock-adapter-capabilities` require no database and do not initialize one. Existing fixture limits, cover confirmation and response shapes are unchanged.

`desktop-export-compatibility` accepts bounded stdin JSON (2048 bytes), exactly `campaign_id`, `draft_id`, `draft_sha256`, `preset` (full fixture preset object). It verifies the expected draft digest within the existing compatibility transaction and uses existing-current-schema read-only database access. No arbitrary cover path is accepted; a required cover remains a reported blocker. The separate explicit local CLI cover inspection is unchanged. Results use fixture limits, not live platform requirements; no native probe or publication. Desktop routing is not yet exposed.

`desktop-draft-create` accepts bounded stdin JSON (16384 bytes). Prepare fields: `mode` (`prepare`), `campaign_id`, `clip_id`, `account_id`, `metadata` (exact title/description). Preparation requires an existing current-schema database, verifies current local source/export provenance and simulated account readiness, and returns an advisory plan digest bound to selection, account revision, metadata and provenance. Create mode uses the same fields plus `confirmed: true` and exact `plan_sha256`; checks are repeated inside the write transaction before one immutable simulated draft is inserted. No database initialization/migration, scheduling, live publication or new rights. The digest is a stale-selection check, not a secret authorization token. Existing legacy CLI remains supported. Native desktop routing and selection controls are not yet exposed.

`desktop-export-inventory` accepts bounded stdin JSON (512 bytes), exactly `campaign_id` and `page` (0–399). It lists 25 recorded exported clip identities per page in newest-first timestamp/ID order, caps browsing at 10000 with explicit `truncated` and capped `total`, and returns recorded output digest, size, geometry, duration, profile and creation time. No paths, media bytes or account data are returned or inspected. Missing/incompatible databases fail without initialization. The inventory does not verify local eligibility, integrity or publication permission; the separate draft preparation must perform fresh checks. Desktop bridge/UI remain outstanding.

Cycle 347: the desktop draft creation request now additionally requires the selected `output_sha256`, `account_revision` and `platform` for both prepare and create. These are compared inside the same database transaction, before insertion; a changed recorded selection requires refresh. Plan responses include the output digest. Legacy `mock-draft-create` remains unchanged. The fixed desktop bridge and frontend digest/receipt contracts are staged; UI and native acceptance remain outstanding.

`desktop-draft-recovery` accepts bounded stdin JSON (1024 bytes), exactly campaign_id, clip_id, account_id, platform, metadata_sha256 and export_provenance_sha256. Existing current-schema read-only connection checks the exact pair scope and, if present, validates the bounded canonical stored payload before comparing expected platform and hashes. Matching means a corresponding recorded row exists, not proof of a specific creation attempt. Conflicting means a different valid record exists; absent means no pair was observed in the read snapshot, not proof a write failed. Missing, corrupt, incompatible or invalid scope fails closed as unavailable. No metadata text or paths returned, no live eligibility/media/account checks, no writes or automatic retry. Desktop bridge and recovery UI pending.

`desktop-slot-reservation` accepts bounded stdin JSON (2048 bytes). Prepare: exact mode=prepare, campaign_id, draft_id, draft_sha256, scheduled_at (UTC epoch seconds), timezone (validated IANA name or UTC), spacing_seconds. Existing local eligibility/provenance, fixture readiness, campaign pause, 30-day horizon, calendar policy, daily cap, spacing and account conflicts are checked in a read-only existing-schema transaction. The plan digest binds exact draft and account revision, provenance, calendar snapshot and pacing limits; observation time is separate. Reserve mode adds confirmed=true and plan_sha256 and repeats checks inside BEGIN IMMEDIATE before inserting one simulated reservation. No migration, dispatch, attempt, retry or platform operation. Legacy mock-slot-reserve remains supported. Desktop bridge/UI pending.

`desktop-slot-recovery` accepts bounded stdin JSON (2048 bytes): exact campaign_id, draft_id, account_id, platform, draft_sha256, export_provenance_sha256, scheduled_at, timezone and spacing_seconds. It validates recorded scope and bounded canonical stored draft metadata, then compares an existing historical slot with the reference; no media, readiness or attempt-history checks. Matching identifies a corresponding recorded reservation, not a particular reservation attempt. Conflicting means a different valid record; absent means no slot observed in the snapshot, not proof of failure. Invalid/corrupt or changed missing scope fails closed. No metadata text or file paths returned, no writes or retry. Desktop bridge/UI pending.
