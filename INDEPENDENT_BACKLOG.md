# Independent development backlog

Created 2026-12-05 against b3cf9029c185b6a0d16536ad20ba4e0af20a3d37.

55 work packages, 220 planned checklist items. This is a forward work queue, not an audited reconstruction of the original 379-feature list or a count of unique unfinished product features. Some items improve existing partial implementations; inspect live code and merge overlaps before implementing. D006 remains open until the original inventory is reconciled.

## Execution rules

- Start at W001 (discovery folder management was not committed when this queue was prepared). Inspect current main, AGENTS.md, DEVELOPMENT_STATUS.md, DEFERRED.md, open issues and latest CI before choosing work. Correct regressions first.
- Select the next dependency-ready package; group compatible small changes, but keep commits reviewable. If one item is blocked, record why and move to the next independent item. Do not wait for the owner when other work exists.
- Use local synthetic media, offline fixtures, mocked providers and existing tools. No actual external account connections, uploads, downloads of models/dependencies/media, purchases, permission grants, destructive operations, secret handling on behalf of the owner, or access to the owner's computer without separate authorization. No bypass of platform or age eligibility requirements.
- Live posting remains disabled. Mock platform contracts and local draft/schedule/reconciliation infrastructure may be developed without live credentials or accounts. Avoid making current platform capability claims without verifying official documentation.
- Preserve current data, APIs and approval gates; no force pushes or deletion. Use isolated topic branches for broad/high-risk changes. Update tests, docs, status and issue #1. CI pass counts must be observed, not inferred.
- A checklist item is complete only with appropriate evidence. If native/hardware/third-party verification is unavailable, keep it pending or mark implementation separately; advance independent work instead. Keep the deferred register current.
- This file is not a background execution mechanism: each development invocation must perform actual work and report a checkpoint. No promise of unattended execution.

## Packages

### W001 — Discovery folder management

Implementation at 73d8cbd; backend validation passed CI 47552881607 (270 passed, four native skips in each of four jobs). Native desktop validation remains pending (D002/D007); advance independent packages.

- [ ] W001.1 — Scoped paginated source list
- [ ] W001.2 — Explicit disabled-by-default folder registration
- [ ] W001.3 — Edit include/exclude keyword rules with revision checks
- [ ] W001.4 — Enable/disable source controls with validation

Acceptance: commit reviewable changes and focused regression evidence; record unavailable validation separately. Do not mark complete on source changes alone.

### W002 — Bounded discovery scans

Implementation at eaaebae; backend validation passed CI 47553184069 (277 passed, four native skips each). Native validation pending. Budget limits are cooperative, not hard OS I/O timeouts.

- [ ] W002.1 — Resource-aware explicit scan admission
- [ ] W002.2 — Bounded entry and time budgets
- [ ] W002.3 — Atomic scan result and failure history
- [ ] W002.4 — Desktop scan confirmation and history display

Acceptance: commit reviewable changes and focused regression evidence; record unavailable validation separately. Do not mark complete on source changes alone.

### W003 — Discovery queue UI

Implementation at 75b5726; backend validation passed CI 47553497116 (284 passed, four native skips each). Native desktop remains pending. No automatic recovery or worker termination from the UI.

- [ ] W003.1 — Paginated discovery job history
- [ ] W003.2 — Campaign and state filters
- [ ] W003.3 — Queued cancellation with stale-state guards
- [ ] W003.4 — Show lease/recovery status without tokens

Acceptance: commit reviewable changes and focused regression evidence; record unavailable validation separately. Do not mark complete on source changes alone.

### W004 — Discovery metadata imports

Cycle 47 implements CLI preview/apply, bounded validation, scoped pages and retention. CI 47553814075 passed Linux (292 passed, four skips) but Windows had three file-stat comparison errors per job. Cycle 48 corrects the overly strict comparison; CI 47554094701 passed all four jobs (300 passed, four skips each). Desktop import/list UI remains future work.

- [ ] W004.1 — Bounded import request validation
- [ ] W004.2 — Offline import dry-run and duplicate summary
- [ ] W004.3 — Campaign metadata listing and source filters
- [ ] W004.4 — Stale metadata retention preview

Acceptance: commit reviewable changes and focused regression evidence; record unavailable validation separately. Do not mark complete on source changes alone.

### W005 — Discovery provider contract

Cycle 48: local-only capability matrix, Twitch video fixture parser, expanded RSS fixtures and sanitized provider document errors. Eight tests added; CI 47554094701 passed all four jobs (300 passed, four skips each). No live API validation.

- [ ] W005.1 — Define metadata-only capability matrix
- [ ] W005.2 — Add offline Twitch fixtures and parser
- [ ] W005.3 — Add offline podcast video fixture coverage
- [ ] W005.4 — Add normalized provider error categories

Acceptance: commit reviewable changes and focused regression evidence; record unavailable validation separately. Do not mark complete on source changes alone.

### W006 — Source library quality

Cycle 49: campaign-scoped read-only audit with stable ordering, recorded fingerprint groups, missing/changed metadata indicators and explicit page refresh. Six tests passed CI 47554409122 (306 passed, four skips each across four jobs); native desktop pending. Actual byte deduplication and full-directory rescan remain distinct from this preview.

- [ ] W006.1 — Scoped source pagination and stable sorting
- [ ] W006.2 — Duplicate content candidate grouping
- [ ] W006.3 — Missing/changed-file indicators
- [ ] W006.4 — Non-destructive rescan and refresh preview

Acceptance: commit reviewable changes and focused regression evidence; record unavailable validation separately. Do not mark complete on source changes alone.

### W007 — Permission lifecycle

Cycle 50: structured evidence accepted through existing confirmed stdin contract; scoped warning/impact and local export manifest CLI reports. CI 47554695443 showed two fixture transaction errors on Linux; corrected candidate creation commit before review in cycle 51. CI 47554981138 passed all four jobs (319 passed, four skips each). Desktop structured editor and report views pending. No migration, file changes or authorization grants.

- [ ] W007.1 — Structured local evidence reference options
- [ ] W007.2 — Expiration warning counts
- [ ] W007.3 — Revocation impact summary
- [ ] W007.4 — Attribution metadata and local export manifest

Acceptance: commit reviewable changes and focused regression evidence; record unavailable validation separately. Do not mark complete on source changes alone.

### W008 — Media inspection UI

Cycle 51 adds persistent inspection runs (schema 18), explicit synchronous authorized CLI probe jobs with resource reservation, paginated historical metadata and sanitized failure codes. Seven backend tests passed CI 47554981138 (319 passed, four skips each). Cycle 52 adds read-only desktop history with typed IPC, duration/resolution/FPS/audio and sanitized diagnostic display, plus three history regressions. CI 47555239240 passed all four jobs (322 passed, four skips each); native validation pending. Interrupted-job recovery and desktop probe execution remain deferred; no background worker added.

- [ ] W008.1 — Stored probe metadata model
- [ ] W008.2 — Explicit authorized probe job
- [ ] W008.3 — Display duration dimensions and audio availability
- [ ] W008.4 — Probe failure diagnostics without paths in logs

Acceptance: commit reviewable changes and focused regression evidence; record unavailable validation separately. Do not mark complete on source changes alone.

### W009 — Long transcription design

Cycle 53 adds internal bounded window planning/extraction, source-relative timestamp conversion, deterministic midpoint ownership and overlap conflict accounting; nine synthetic regression tests passed CI 47555524830 (331 passed, four skips each). Default 300-second cores and 2-second context, maximum two hours. Existing single-window transcript and persistence unchanged. Actual long-video CLI/queue/persistence and native audio alignment remain pending W010/D009.

- [ ] W009.1 — Segmented audio extraction with bounded windows
- [ ] W009.2 — Absolute timestamp conversion
- [ ] W009.3 — Overlap de-duplication rules
- [ ] W009.4 — Synthetic boundary regression tests

Acceptance: commit reviewable changes and focused regression evidence; record unavailable validation separately. Do not mark complete on source changes alone.

### W010 — Durable transcription segments

Cycle 54 adds schema 19 durable run/window journals, resource-slot-owned one-window worker API, explicit retry and stopped-worker recovery, partial coverage/status CLI and deterministic reconstruction. Seven tests passed CI 47555847467 (338 passed, four skips each). Production create/work CLI, verified model asset identity and desktop progress integration pending. Long merged representation is not yet consumed by legacy highlights/render pipeline.

- [ ] W010.1 — Segment journal and migration
- [ ] W010.2 — Per-segment retry and recovery
- [ ] W010.3 — Deterministic merged transcript construction
- [ ] W010.4 — Partial coverage and failure display

Acceptance: commit reviewable changes and focused regression evidence; record unavailable validation separately. Do not mark complete on source changes alone.

### W011 — Local model configuration

Cycle 55 adds schema 20 explicit local model inventory, bounded flat-directory content fingerprints, campaign preference validation with fresh byte recheck, optional package metadata detection and read-only desktop Local AI inventory. CI 47556180755 passed Linux but reported four Windows fingerprint errors per job; cycle 56 uses direct path lstat rather than DirEntry.stat to retain file identity checks. CI 47556505235 passed all four jobs (351 passed, four skips each); model registration/preferences remain CLI-only. Actual runtime identity and production long-transcription integration pending D009/D013.

- [ ] W011.1 — Typed local model inventory
- [ ] W011.2 — Model file validation and fingerprinting
- [ ] W011.3 — Campaign model preference validation
- [ ] W011.4 — Offline model status and missing dependency UI

Acceptance: commit reviewable changes and focused regression evidence; record unavailable validation separately. Do not mark complete on source changes alone.

### W012 — Transcription caching

Cycle 56 adds schema 21 opt-in long-window cache references with permission/config/runtime/window identity, integrity checks, transactional hit/miss counts and read-only retention report. Five regression tests passed CI 47556505235 (351 passed, four skips each). Trusted caller runtime digest required; no automatic production reuse, cache deletion or cross-campaign sharing.

- [ ] W012.1 — Content/model/settings cache identity
- [ ] W012.2 — Recheck permission before reuse
- [ ] W012.3 — Cache hit and miss accounting
- [ ] W012.4 — Retention preview without deleting media

Acceptance: commit reviewable changes and focused regression evidence; record unavailable validation separately. Do not mark complete on source changes alone.

### W013 — Transcription quality

Cycle 57: read-only coverage/timing diagnostics, optional measured language confidence preserving legacy hashes, NFC/whitespace normalization fixtures, bounded review indicators and permission-gated prefix/long quality CLI. Eight regression tests passed CI 47556763666 (359 passed, four skips each). No automatic text rewrite or accuracy claims; desktop report view pending.

- [ ] W013.1 — Timestamp and coverage diagnostics
- [ ] W013.2 — Language confidence metadata contract
- [ ] W013.3 — Text normalization fixtures
- [ ] W013.4 — Word timing anomaly review indicators

Acceptance: commit reviewable changes and focused regression evidence; record unavailable validation separately. Do not mark complete on source changes alone.

### W014 — Local LLM adapter

Cycle 58 adds internal typed scoring interface, fixture scorer, explicit trusted literal-loopback Ollama configuration, fixed nonstreaming HTTP request with bounded JSON schema and strict result validation, sanitized transport errors and nine mocked tests. CI 47557101219 passed all four jobs; Linux 3.12 log confirms 372 discovered, four native skips. No live daemon call or model download; semantic ranking integration pending W015. Daemon offline behavior and native inference require verification.

- [ ] W014.1 — Define local-only inference interface
- [ ] W014.2 — Ollama loopback configuration validation
- [ ] W014.3 — Mock bounded structured response parser
- [ ] W014.4 — Timeout and malformed-output regression tests

Acceptance: commit reviewable changes and focused regression evidence; record unavailable validation separately. Do not mark complete on source changes alone.

### W015 — Semantic highlight scoring

Cycle 59: internal fixture-only ranking comparison of existing nonoverlapping suggestions, segment-index/time evidence, validated integer weights, stable ties, and whole-batch heuristic fallback. Six new tests; CI 47557350670 passed all four jobs. No production inference or persistence; D014 remains open.

- [ ] W015.1 — Grounded evidence schema
- [ ] W015.2 — Score normalization and transparent weights
- [ ] W015.3 — Compare semantic and heuristic rankings
- [ ] W015.4 — Local fixture evaluation with deterministic fallback

Acceptance: commit reviewable changes and focused regression evidence; record unavailable validation separately. Do not mark complete on source changes alone.

### W016 — Highlight context quality

Cycle 60 adds deterministic context diagnostics, possible sentence-boundary and missing-context signals, opening hook cues and exact transcript segment evidence; internal permission-gated preview, seven regression tests. Existing selection unchanged; CI 47557544413 failed on a test-module import error. Cycle 61 corrects the import; CI 47557670556 passed all four jobs. Linguistic accuracy and engagement prediction are not verified.

- [ ] W016.1 — Incomplete sentence detector
- [ ] W016.2 — Standalone context boundary rules
- [ ] W016.3 — Hook candidate scorer
- [ ] W016.4 — Explanations with transcript evidence references

Acceptance: commit reviewable changes and focused regression evidence; record unavailable validation separately. Do not mark complete on source changes alone.

### W017 — Highlight diversity

Cycle 61 adds deterministic bounded window selection, validated minimum score/overlap/duplicate thresholds, lexical Jaccard similarity, synthetic pair fixtures and permission-gated preview. Seven regression tests; CI 47557765513 passed all four jobs. Existing selection unchanged; no production semantic inference or UI policy editor.

- [ ] W017.1 — Semantic duplicate adapter fixtures
- [ ] W017.2 — Overlap and topic diversity rules
- [ ] W017.3 — Deterministic candidate ranking
- [ ] W017.4 — User-adjustable scoring policy validation

Acceptance: commit reviewable changes and focused regression evidence; record unavailable validation separately. Do not mark complete on source changes alone.

### W018 — Speaker and scene analysis

Cycle 62: simulated anonymous diarization timeline, validated scene boundaries, union/overlap speech quality metrics, speaker-associated crop fixtures using existing bounded smoothing and conservative hold on missing/ambiguous speaker. Seven tests; CI 47557969401 passed all four jobs. Actual diarization, audio-to-box association and scene detection deferred D015; scene reset W019.

- [ ] W018.1 — Local diarization interface with mock fixtures
- [ ] W018.2 — Scene boundary representation
- [ ] W018.3 — Speaker turn quality checks
- [ ] W018.4 — Multi-speaker crop planning fixtures

Acceptance: commit reviewable changes and focused regression evidence; record unavailable validation separately. Do not mark complete on source changes alone.

### W019 — Advanced crop tracking

Cycle 63: internal simulated shot-aware tracking with caller-supplied anonymous labels, validated confidence/speed/hold policy, deterministic acquisition, missing observation hold and gradual recenter, scene reset and shot IDs. Eight tests; CI 47558164686 passed all four jobs. No actual association or render integration; shot IDs must prevent cross-cut interpolation in any future consumer.

- [ ] W019.1 — Identity continuity abstraction
- [ ] W019.2 — Missing-observation smoothing
- [ ] W019.3 — Shot-change reset rules
- [ ] W019.4 — Synthetic moving-subject regression tests

Acceptance: commit reviewable changes and focused regression evidence; record unavailable validation separately. Do not mark complete on source changes alone.

### W020 — Dynamic crop safety

Cycle 64: fixed unreachable crop-plan list CLI, opt-in invalid/stale row reporting, revalidated exact crop digest at export journal creation, library verification and adoption, hardened orientation metadata checks and timeline regressions. Four new tests; CI 47558401487 passed all four jobs. Native interpolation validation remains conditional on installed media tools.

- [ ] W020.1 — Verify stored crop-plan provenance in exports
- [ ] W020.2 — Handle stale crop-plan listing safely
- [ ] W020.3 — Add orientation/SAR rejection fixtures
- [ ] W020.4 — Timeline boundary and interpolation tests

Acceptance: commit reviewable changes and focused regression evidence; record unavailable validation separately. Do not mark complete on source changes alone.

### W021 — Automatic crop planning

Cycle 65 (partial): opt-in existing-plan dynamic render policy, strict latest-plan validation, pinned plan ID/digest, explicit compatible CPU fallback and queued dynamic policy fencing. Four tests; CI 47558622969 passed all four jobs. Cycle 66 adds schema 22 durable explicit crop tasks, pinned cascade digest, resource-owned execution, atomic plan completion, cancellation/retry and confirmed stopped-worker recovery; seven tests; CI 47558946845 passed all four jobs. Cycle 67 adds schema 23 opt-in campaign crop generation, bounded scheduling, automatic crop worker integration, matching-model/interval render linkage and CLI controls; five new regression tests, CI pending. Desktop/native validation remains D016.

- [ ] W021.1 — Opt-in campaign crop policy
- [ ] W021.2 — Persistent plan-generation tasks
- [ ] W021.3 — Approved plan-to-render linkage
- [ ] W021.4 — CPU fallback when explicit policy permits

Acceptance: commit reviewable changes and focused regression evidence; record unavailable validation separately. Do not mark complete on source changes alone.

### W022 — Layout options

Cycle 68: fixed stacked left/right interview and blurred-background layouts, CPU/NVENC profile mapping, strict aligned geometry and output timing checks, four new tests. CI 47559551471 passed all four jobs (431 discovered, 426 passed, five skips Linux 3.12). Synthetic single-frame FFmpeg graph smoke passed in isolated container. No speaker inference or multi-source compositing.

- [ ] W022.1 — Safe split-screen layout graph
- [ ] W022.2 — Blurred background layout
- [ ] W022.3 — Podcast interview layout fixtures
- [ ] W022.4 — Profile-specific quality rules

Acceptance: commit reviewable changes and focused regression evidence; record unavailable validation separately. Do not mark complete on source changes alone.

### W023 — Timeline editor foundation

Cycle 69: schema 24 append-only timeline revisions, source-relative manual trim within approved candidate, verified base crop geometry and trim-relative bounded keyframes, stale-save checks with review/permission binding, historical revision metadata and eight tests. CI 47559823527 passed all four jobs. Internal API only; edited rendering and desktop controls deferred D017.

- [ ] W023.1 — Non-destructive edit decision schema
- [ ] W023.2 — Validated manual trim controls
- [ ] W023.3 — Crop keyframe editor state
- [ ] W023.4 — Edit revision and stale-save protection

Acceptance: commit reviewable changes and focused regression evidence; record unavailable validation separately. Do not mark complete on source changes alone.

### W024 — Preview and thumbnails

Cycle 70: fixed 320x180 local PNG thumbnail contract, verified snapshot and approved interval, resource admission, opaque scoped tokens, process-local bounded LRU/TTL cache, digest and permission checks on retrieval; eight synthetic tests; CI 47560051239 passed all four jobs. Full-motion preview and desktop transport remain D018.

- [ ] W024.1 — Bounded local preview contract
- [ ] W024.2 — Synthetic thumbnail generation fixtures
- [ ] W024.3 — Safe media URL/access design
- [ ] W024.4 — Thumbnail cache integrity and expiry preview

Acceptance: commit reviewable changes and focused regression evidence; record unavailable validation separately. Do not mark complete on source changes alone.

### W025 — Clip library improvements

Cycle 71: scoped export detail and paginated candidate lineage, explicit bounded integrity summary, confirmed revision-pinned re-render requests using current approved source with new destination and existing queue safeguards, CLI commands and seven tests; CI 47560284213 passed all four jobs. Historical lineage is candidate-based, not an explicit persisted parent-export link. Desktop UI and edited-revision render integration remain outstanding.

- [ ] W025.1 — Clip metadata detail view
- [ ] W025.2 — Manual re-render request validation
- [ ] W025.3 — Candidate and export lineage navigation
- [ ] W025.4 — Local export integrity summary

Acceptance: commit reviewable changes and focused regression evidence; record unavailable validation separately. Do not mark complete on source changes alone.

### W026 — Caption editor

Cycle 72 (partial): schema 25 caption revisions, actual word/segment initialization, bounded manual cue edits, timestamp overlap prevention, explicit revision approval, stale-save checks and approved ASS payload compilation. Eight tests; CI 47560543009 passed all four jobs. Cycle 73 adds schema 26 caption export linkage, exact approved revision queue/direct rendering and final checks, historical verification/sidecar and CLI controls; four tests; Linux 3.12 CI 47560872618 passed (466 discovered, 461 passed, five skipped). Desktop and native validation remain D019.

- [ ] W026.1 — Word and segment cue editing model
- [ ] W026.2 — Timestamp overlap validation
- [ ] W026.3 — Caption revision and persistence
- [ ] W026.4 — Re-render with approved caption revision

Acceptance: commit reviewable changes and focused regression evidence; record unavailable validation separately. Do not mark complete on source changes alone.

### W027 — Animated captions

Cycle 74: fixed word-highlight and word-pop styles, actual word cue selection with complete segment fallback, bounded trusted 80 ms scale-in transform, fixed lower safe-zone margins, compatible CPU/NVENC profiles, six regression tests including conditional native libass synthetic fixture. CI 47561080376 passed all four jobs (472 discovered, 466 passed, six skips Linux 3.12). No fabricated word timing or freeform ASS. Native font/layout and platform overlay validation remain outstanding.

- [ ] W027.1 — Bounded word emphasis styles
- [ ] W027.2 — ASS animation syntax from trusted templates
- [ ] W027.3 — Safe-zone layout rules
- [ ] W027.4 — Synthetic native caption fixture tests

Acceptance: commit reviewable changes and focused regression evidence; record unavailable validation separately. Do not mark complete on source changes alone.

### W028 — Branding and templates

Cycle 75: schema 27 versioned campaign branding templates, immutable revision and digest checks, explicit local PNG logo-use confirmation, bounded strict PNG subset and asset fingerprint validation, fixed font whitelist and hex colors, trusted ASS preview compilation and fixed logo overlay geometry. Seven synthetic tests; Linux 3.12 CI 47561332549 passed (479 discovered, 473 passed, six skips). Actual compositing/render queue linkage and desktop controls remain D020.

- [ ] W028.1 — Versioned branding template schema
- [ ] W028.2 — Validated local logo reference model
- [ ] W028.3 — Color/font preset controls
- [ ] W028.4 — Trusted template render fixtures

Acceptance: commit reviewable changes and focused regression evidence; record unavailable validation separately. Do not mark complete on source changes alone.

### W029 — Audio processing

Cycle 76: fixed optional single-pass loudnorm profile, compatible NVENC fallback, stream timing validation, bounded stereo PCM sample-peak/RMS/full-scale and silence diagnostics, conservative review-only edge trim suggestions, scoped CLI analysis and seven regression tests including conditional native A/V fixture. CI 47561622710 passed all four jobs (486 discovered, 479 passed, seven skips Linux 3.12); true peak/LUFS measurement and native validation separate.

- [ ] W029.1 — Loudness normalization profile
- [ ] W029.2 — Silence analysis and safe trimming rules
- [ ] W029.3 — Audio peak/clip quality checks
- [ ] W029.4 — Synthetic A/V timing tests

Acceptance: commit reviewable changes and focused regression evidence; record unavailable validation separately. Do not mark complete on source changes alone.

### W030 — Render robustness

Cycle 77: incremental bounded stdout capture, direct child timeout/overflow/cancellation cleanup and POSIX process group on failure, source snapshot and destination disk preflight with reserve, existing output caps retained, six real Python child/space tests. CI pending. Windows descendant lifecycle, render-level cancellation wiring and native FFmpeg checks remain outstanding.

- [ ] W030.1 — Bound subprocess output capture
- [ ] W030.2 — Cancellation and child lifecycle design
- [ ] W030.3 — Disk-space preflight and output limits
- [ ] W030.4 — Native synthetic render regression coverage

Acceptance: commit reviewable changes and focused regression evidence; record unavailable validation separately. Do not mark complete on source changes alone.

### W031 — Render quality control

Cycle 78: explicit finalized-export QC, verified bounded copy, profile/duration checks, full decode status, sampled black frames, stereo PCM coverage and peak diagnostics, recorded exact-byte duplicate hints, CLI and seven synthetic tests; Linux 3.12 CI 47562069186 passed (499 discovered, 492 passed, seven skips). Native detector accuracy and publishing integration remain outstanding.

- [ ] W031.1 — Black-frame detection fixtures
- [ ] W031.2 — Duration and dimension checks by profile
- [ ] W031.3 — Audio-stream and decode quality summaries
- [ ] W031.4 — Duplicate export fingerprint diagnostics

Acceptance: commit reviewable changes and focused regression evidence; record unavailable validation separately. Do not mark complete on source changes alone.

### W032 — Resource settings UI

Cycle 79: desktop Settings page, existing validated preferences and mode controls, atomic revision-checked save, CPU/GPU admission reasons, refresh and resource measurements, fixed Tauri commands and six backend tests; Linux 3.12 CI 47562335880 passed (505 discovered, 498 passed, seven skips). Native desktop build/interactive smoke remain D002/D007; GPU telemetry unavailable through desktop snapshot until trusted tool configuration is wired; VRAM floor remains fixed. No worker started or stopped.

- [ ] W032.1 — Expose validated resource modes
- [ ] W032.2 — RAM/disk/GPU preference controls
- [ ] W032.3 — Explain admission deferral reasons
- [ ] W032.4 — Settings persistence and refresh tests

Acceptance: commit reviewable changes and focused regression evidence; record unavailable validation separately. Do not mark complete on source changes alone.

### W033 — Hardware scheduling

Cycle 80: persistent configurable VRAM minimum (default unchanged), typed model configuration-bound caller estimate preview, optional admission estimate and thermal gates, robust unknown telemetry conversion, bounded GPU rows, explicit temperature/activity signals, desktop VRAM control and seven tests; Linux 3.12 CI 47562632852 passed (512 discovered, 505 passed, seven skips). No measured model memory claim or automatic per-model scheduling; real GPU temperature/activity wiring remains outstanding.

- [ ] W033.1 — Explicit model memory estimate contract
- [ ] W033.2 — GPU/CPU admission edge cases
- [ ] W033.3 — Resource sampling robustness
- [ ] W033.4 — Mock thermal and idle signal interfaces

Acceptance: commit reviewable changes and focused regression evidence; record unavailable validation separately. Do not mark complete on source changes alone.

### W034 — Continuous scheduler foundation

Cycle 81: schema 28 durable stopped-by-default supervisor state, explicit revision-checked start/stop/recover, one-campaign keyset rotation, exclusive tick ownership, boundary stop and interrupted ownership recovery, queue-only CLI and eight regression tests; CI 47562929523 passed all four jobs (520 discovered, 513 passed, seven skips Linux 3.12). Persistent background loop, worker execution, service lifecycle and desktop integration remain D025.

- [ ] W034.1 — Bounded supervisor tick interface
- [ ] W034.2 — Per-campaign fair dispatch
- [ ] W034.3 — Stop-request and shutdown state machine
- [ ] W034.4 — Mock restart and interruption tests

Acceptance: commit reviewable changes and focused regression evidence; record unavailable validation separately. Do not mark complete on source changes alone.

### W035 — Scheduler configuration

Cycle 82: schema 29 opt-in revision-checked campaign processing windows, IANA timezone validation, weekday/overnight rules, UTC dispatch pacing, observed campaign task concurrency check, deterministic preview and scheduler dispatch gates; eight tests; CI 47563239239 passed all four jobs (528 discovered, 521 passed, seven skips Linux 3.12). Windows IANA zone data must be installed separately if unavailable; no automatic dependency downloads. Standalone manual work and actual worker launch are not governed by this queue-only supervisor.

- [ ] W035.1 — Local schedule timezone validation
- [ ] W035.2 — Allowed processing window rules
- [ ] W035.3 — Campaign pacing and concurrency limits
- [ ] W035.4 — Deterministic schedule preview

Acceptance: commit reviewable changes and focused regression evidence; record unavailable validation separately. Do not mark complete on source changes alone.

### W036 — Workflow settings desktop

Cycle 83: source-level campaign workflow panel with per-stage transcription/highlight/render editors, existing policy validators and writer-locked optimistic revisions, explicit save confirmation, fixed bridge commands, aggregate historical progress and non-mutating readiness preview. Seven tests; CI 47564042170 passed all four jobs (535 discovered, 528 passed, seven skips Linux 3.12). Crop policy edits remain CLI-only; native desktop build/interactive validation D007; no tick execution through UI.

- [ ] W036.1 — Transcription policy editor
- [ ] W036.2 — Highlight policy editor
- [ ] W036.3 — Render policy editor
- [ ] W036.4 — Unified progress and manual tick preview

Acceptance: commit reviewable changes and focused regression evidence; record unavailable validation separately. Do not mark complete on source changes alone.

### W037 — Persistent activity diagnostics

Cycle 84: schema 30 bounded 1,000-event diagnostic ring, allowlisted fixed event codes and derived severity/category, keyset filtering, CLI integration and exclusive-create JSON report, desktop Logs view and seven tests; Linux 3.12 CI 47564393393 passed (542 discovered, 535 passed, seven skips). Command completion is not evidence of media success; no paths, IDs, free text or raw exceptions persisted. Native desktop validation and GUI report destination selection remain D007.

- [ ] W037.1 — Bounded redacted event storage design
- [ ] W037.2 — Event severity and category filtering
- [ ] W037.3 — Recent activity desktop view
- [ ] W037.4 — Non-destructive diagnostic export

Acceptance: commit reviewable changes and focused regression evidence; record unavailable validation separately. Do not mark complete on source changes alone.

### W038 — Account capability groundwork

Cycle 85: schema 31 bounded offline mock accounts, fixed platform fixture capabilities, simulated authorization/expiry/refresh/disconnect/revocation, optimistic state checks, credential-free desktop Accounts panel and CLI, eight tests; Linux 3.12 CI 47564702711 passed (550 discovered, 543 passed, seven skips). No network connection, real account identity, token storage, eligibility grant or live publishing. Native UI validation D007; live integrations D005 remain gated.

- [ ] W038.1 — Offline account capability schema
- [ ] W038.2 — Mock account health states
- [ ] W038.3 — Mock token expiry and refresh transitions
- [ ] W038.4 — Redacted account management UI

Acceptance: commit reviewable changes and focused regression evidence; record unavailable validation separately. Do not mark complete on source changes alone.

### W039 — Publishing draft infrastructure

Cycle 86: schema 32 immutable offline drafts, duplicate clip/account prevention, campaign and exact export/permission provenance checks, conservative fixture metadata limits, explicit CLI creation and desktop dry-run preview, eight tests; Linux 3.12 CI 47565034142 passed (558 discovered, 551 passed, seven skips). Desktop draft creation/selection and native validation remain D007. Local eligibility is not publication permission; no live upload or account access.

- [ ] W039.1 — Persistent draft schema with publishing disabled
- [ ] W039.2 — Rights and export provenance checks
- [ ] W039.3 — Platform metadata field validation
- [ ] W039.4 — Explicit dry-run preview UI

Acceptance: commit reviewable changes and focused regression evidence; record unavailable validation separately. Do not mark complete on source changes alone.

### W040 — Publication scheduling mocks

Cycle 87: schema 33 persistent offline calendar reservations, UTC slots with validated IANA timezone display, local-day campaign caps, symmetric UTC spacing and duplicate draft/campaign/account-slot checks, explicit CLI and restart-safe read-only calendar; eight tests; Linux 3.12 CI 47565351127 passed (566 discovered, 559 passed, seven skips). First reservation pins campaign timezone/spacing; no automatic execution, deletion, rescheduling or live publication. GUI calendar and configurable policy lifecycle remain outstanding.

- [ ] W040.1 — Timezone-aware publication slot calculation
- [ ] W040.2 — Campaign daily caps and minimum spacing
- [ ] W040.3 — Duplicate slot prevention
- [ ] W040.4 — Restart-safe simulated scheduler tests

Acceptance: commit reviewable changes and focused regression evidence; record unavailable validation separately. Do not mark complete on source changes alone.

### W041 — Publication reconciliation mocks

Cycle 88: schema 34 durable offline attempt ledger, stable versioned logical idempotency key, explicit due-slot attempt creation and synthetic reconciliation, pending/ambiguous retry fence, terminal accepted/rejected states, bounded cooldown and three attempts, CLI and eight tests; Linux 3.12 CI 47565641328 passed (574 discovered, 567 passed, seven skips). No remote outcome lookup, background retry, real API or publication. Desktop reconciliation remains outstanding.

- [ ] W041.1 — Idempotency key design
- [ ] W041.2 — Mock remote outcome reconciliation
- [ ] W041.3 — Ambiguous result review states
- [ ] W041.4 — Bounded retry and rate-limit fixtures

Acceptance: commit reviewable changes and focused regression evidence; record unavailable validation separately. Do not mark complete on source changes alone.

### W042 — Platform adapter contracts

Cycle 89: five immutable synthetic fixture contracts, bounded exact-field response normalization, stored platform-bound reconciliation, non-overwriting local review manifest and seven regression tests; Linux 3.12 CI 47565909042 passed (581 discovered, 574 passed, seven skips). No real API schemas, SDKs, credential handling, upload or platform capability claims. Manual fallback is a local review manifest, not a media export or publication workflow.

- [ ] W042.1 — Offline YouTube adapter fixtures
- [ ] W042.2 — Offline Instagram/Facebook adapter fixtures
- [ ] W042.3 — Offline TikTok/Snapchat adapter fixtures
- [ ] W042.4 — Manual export capability fallback

Acceptance: commit reviewable changes and focused regression evidence; record unavailable validation separately. Do not mark complete on source changes alone.

### W043 — Platform export presets

Cycle 90: version-1 offline preset contract with per-report overrides and deterministic digest, aspect/duration and metadata checks, approved historical or proposed caption cue length checks, explicit bounded PNG cover inspection, read-only compatibility report and seven tests; Linux 3.12 CI 47566186561 passed (588 discovered, 581 passed, seven skips). Presets are not persisted; recorded video metadata is not a native probe and fixture limits are not official platform requirements. GUI/persistent preset editing and real validation remain outstanding.

- [ ] W043.1 — Versioned configurable aspect/duration presets
- [ ] W043.2 — Metadata and caption length checks
- [ ] W043.3 — Cover image requirement validation
- [ ] W043.4 — Dry-run per-platform compatibility report

Acceptance: commit reviewable changes and focused regression evidence; record unavailable validation separately. Do not mark complete on source changes alone.

### W044 — Metadata authoring

Cycle 91: schema 35 candidate/platform-scoped immutable metadata revisions, exact complete-cue extractive suggestions and refusal, bounded hashtag validation, manual edits, stale/provenance checks and explicit review, CLI and eight tests; Linux 3.12 CI 47566492079 passed (596 discovered, 589 passed, seven skips). Extractive matching is not factual verification. No AI model invocation, automatic hashtag generation, desktop editor or publication draft binding; outstanding validation recorded.

- [ ] W044.1 — Grounded title/description draft schema
- [ ] W044.2 — Hashtag candidate validation
- [ ] W044.3 — Local metadata editing and revision tracking
- [ ] W044.4 — Mock model grounding and refusal fixtures

Acceptance: commit reviewable changes and focused regression evidence; record unavailable validation separately. Do not mark complete on source changes alone.

### W045 — Translation and subtitles

Cycle 92: schema 36 clip/language-scoped immutable translation revisions, narrow validated language tags, exact synthetic translation contract/refusal, preserved source cue timing, explicit review and non-overwriting SRT/VTT export with provenance recheck; eight tests; Linux 3.12 CI 47566839550 passed (604 discovered, 597 passed, seven skips). No real translation model, semantic accuracy guarantee, GUI or publication integration.

- [ ] W045.1 — Offline translation adapter contract
- [ ] W045.2 — Language metadata validation
- [ ] W045.3 — SRT/VTT export support
- [ ] W045.4 — Translation provenance and review workflow

Acceptance: commit reviewable changes and focused regression evidence; record unavailable validation separately. Do not mark complete on source changes alone.

### W046 — Analytics foundation

Cycle 93: schema 37 immutable daily-increment synthetic metrics scoped to accepted mock drafts, idempotent exact replay and conflict refusal, completed UTC-day validation, explicit null vs zero, bounded counts and campaign/clip summaries with coverage; eight tests; Linux 3.12 CI 47567152575 passed (612 discovered, 605 passed, seven skips). No real analytics collection, account access, dashboard or learning; next W047.

- [ ] W046.1 — Normalized synthetic metric schema
- [ ] W046.2 — Idempotent fixture import
- [ ] W046.3 — Campaign and clip aggregate queries
- [ ] W046.4 — Missing-data and timestamp validation

Acceptance: commit reviewable changes and focused regression evidence; record unavailable validation separately. Do not mark complete on source changes alone.

### W047 — Analytics dashboard

Cycle 94: bounded 31-day UTC series for up to two campaigns, paired-row weighted watch/completion proxies, explicit gaps and coverage, fixed-field non-overwriting CSV, typed desktop bridge and Analytics panel source with common-scale daily bars; seven tests. CI pending. Native desktop validation and real provider analytics outstanding. No measured retention curve or publication.

- [ ] W047.1 — Time-series local metric views
- [ ] W047.2 — Campaign comparison filters
- [ ] W047.3 — Watch-time and retention mock summaries
- [ ] W047.4 — CSV export with formula-injection protection

Acceptance: commit reviewable changes and focused regression evidence; record unavailable validation separately. Do not mark complete on source changes alone.

### W048 — Bounded learning

Cycle 98: corrected 20 hard-coded schema 37 migration assertions across 18 test files to use SCHEMA_VERSION; migration behavior and substantive assertions unchanged. Recovery CI 47568149055 Linux Python 3.13 ran 635 tests: 608 passed, 20 failures, seven skipped, no migration exceptions. All 20 failures were stale schema assertions. Corrected CI pending; W049 still queued.

Cycle 97: repaired 25 historical schema downgrade test fixtures across 23 test files to remove the schema 38 synthetic learning table before migration. Strict production migration unchanged. Schema 38 CI 47567951388 failed on Linux (Python 3.13: 635 discovered, 603 passed, 25 errors, seven skipped); recovery CI pending. W049 not started.

Cycle 96: W048.4 schema 38 append-only campaign-specific synthetic learning preferences, canonical fixture digest and campaign/revision-bound proposal preview, recomputed manual apply, explicit reset, bounded audit history, four CLI commands and eight regression tests. CI pending. No production consumer or actual analytics.

Cycle 95: W048.1–3 source implementation: synthetic clip-level observations with minimum independent samples and paired-view floor, disjoint source groups, fixed five-point training-selected proposals and independent holdout rejection, integer loss evidence, eight regression tests. CI pending. W048.4 revision-checked persistent manual apply/reset and production analytics integration not implemented. No automatic changes or provider access.

- [ ] W048.1 — Minimum sample requirements
- [ ] W048.2 — Transparent weighting adjustment proposals
- [ ] W048.3 — Offline holdout evaluation fixtures
- [ ] W048.4 — Manual apply/reset with revision checks

Acceptance: commit reviewable changes and focused regression evidence; record unavailable validation separately. Do not mark complete on source changes alone.

### W049 — Cost reporting

Cycle 103: combined campaign cost/runtime report using one read snapshot, explicit saved/inline assumptions, separate inspection estimate and queued media attempt coverage, null whole-device total and five focused tests. No migration, no native measurement or attribution. Recovery CI 47569088637 Linux jobs passed at inspection; Windows pending if not yet completed.

Cycle 102: schema 39 CI 47568937720 failed all four environments due to a runtime/publication/timeline/media_tasks import cycle (Linux 3.13: 386 discovered, 51 import errors, six skipped; incomplete discovery). Removed runtime dependencies on publication and scheduler modules, retained equivalent local validation and added two fresh-process import tests covering five import orders and dependency isolation. Recovery CI pending; combined cost report not started.

Cycle 101: schema 39 durable queued media runtime attempts, transactional admission/finish linkage, monotonic millisecond timing, explicit unknown interruption and legacy recovery, bounded campaign admission-cohort report and CLI, backup schema validation, five focused tests plus 26 historical downgrade fixtures updated. CI pending. Task durations are not deduplicated device runtime or measured energy; direct and other workers excluded.

Cycle 100: persistent local device cost scenario preferences in existing settings table, explicitly validated namespace separated from resource settings, monotonic revision checks and confirmed set/reset, explicit saved report selection and pinned revision, three CLI commands and six tests. No migration, no new worker timing, no billing or measured energy. CI pending.

Cycle 99: W049 read-only versioned inspection runtime/cost report and CLI, bounded interval coverage, campaign scoping, overlapping interval union, explicit unknown/open/subsecond coverage, optional user-supplied low/high watts and rate in currency microunits, integer energy/cost scenarios and seven tests. No new DB migration; existing inspection journal used. Full media worker monotonic runtime instrumentation, persistent rate preferences, native energy validation and desktop remain outstanding. No bills, revenues, or measured energy claimed.

- [ ] W049.1 — Local runtime and energy estimate schema
- [ ] W049.2 — Configurable rate assumptions
- [ ] W049.3 — Per-campaign informational cost summaries
- [ ] W049.4 — Uncertainty and no-guaranteed-revenue labels

Acceptance: commit reviewable changes and focused regression evidence; record unavailable validation separately. Do not mark complete on source changes alone.

### W050 — Backup and recovery UI

Cycle 106: read-only Settings backup/restore preview panel, strict typed Rust/TS bridge and bounded stdin backend request, explicit trusted-source acknowledgement for restore preview, aggregate coverage/space/worker blockers and four Python tests. No execution token, write IPC or new plugin permissions. Native file picker and native validation deferred; absolute path entry rejects obvious UNC/device/control/traversal paths but local mounts and hostile path races are not fully resolved. CI pending.

Cycle 105: confirmation-bound non-overwriting backup/restore CLI, canonical source/destination and metadata/manifest advisory digest, execution recheck, copied manifest validation, stopped scheduler/no active records gate, paused-campaign and trusted-source confirmation for restore, seven regression tests. No activation, no migration, no overwrite. Digest is not full content authentication or hostile-filesystem race protection; native UI still outstanding. CI pending.

Cycle 104: W050 read-only backup/restore preflight CLI with current-schema validation, existing-destination and sidecar rejection, bounded database size and aggregate-only manifest, lower-bound disk-space check, active-work warning and eight tests. No file creation or restore execution in preview; read-only SQLite may coordinate sidecars for live databases. Native picker, confirmed desktop execution and additional compatibility tests outstanding.

- [ ] W050.1 — Backup preview and destination validation
- [ ] W050.2 — Non-overwriting restore workflow design
- [ ] W050.3 — Database/media manifest distinction
- [ ] W050.4 — Backup compatibility regression tests

Acceptance: commit reviewable changes and focused regression evidence; record unavailable validation separately. Do not mark complete on source changes alone.

### W051 — Security hardening

Cycle 108: fixed argument-error redaction, bounded event counts and stored activity sequence/timestamp checks, diagnostics use existing current-schema database only (no initialization/migration), five synthetic security tests and desktop security/dependency boundary documentation. No native security certification, dependency resolution or permission expansion; CI pending.

Cycle 107: strict shared bounded JSON parser across seven desktop request handlers, duplicate/nonfinite/surrogate/depth/node rejection, lexical local path rules for backup/discovery/enabled render and cross-platform Windows reserved names, text validation for campaign/discovery/render, campaign native stdin migration (legacy explicit CLI argument retained), five regression tests. No permission expansion, no filesystem sandbox or native validation claim. CI pending.

- [ ] W051.1 — Strict desktop IPC contract audit
- [ ] W051.2 — Path and Unicode validation fuzz fixtures
- [ ] W051.3 — Secret redaction tests
- [ ] W051.4 — Dependency and permissions documentation

Acceptance: commit reviewable changes and focused regression evidence; record unavailable validation separately. Do not mark complete on source changes alone.

### W052 — Database maintenance

Cycle 112: non-destructive global retention and unlinked-record preview, eight fixed review categories, strict age cutoff, capped counts and bounded read snapshot, no private row identifiers or paths, six regression tests. Unlinked reservations may be active synchronous workers; old tasks use creation time, not completion. No delete, reclaimable byte estimate, recovery or file access beyond database. CI pending.

Cycle 111: read-only fixed-query EXPLAIN QUERY PLAN report for nine discovery/media/inspection/cost/cache/calendar shapes, sanitized scan/search/sort/automatic-index counts and known index names, bounded preparation, five regression tests. No user SQL, query execution, ANALYZE, schema/index changes or benchmark claim. Source review flags campaign task history, discovery ordering, inspection-cost ordering and correlated media policy lookups for measurement. Native representative data and measured index tradeoffs remain outstanding. CI pending.

Cycle 110: test-only migration prefix replay and fault-injection matrix covering versions 0–39, 40 upgrade/idempotence cases, 39 per-step rollback cases and 38 historical final-step rollback cases at current schema, plus real DDL conflict, future schema/caller transaction protection and health inventory drift tests. Six test methods, 117 matrix cases plus focused assertions. Historical prefixes are derived from the current migration trace, not independent archived release databases. No production migration API or schema change; CI pending.

Cycle 109: corrected cycle 108 disposable diagnostic corruption fixture (schema constraint rejected it; Linux 3.13 689 tests, one fixture error, seven skips). Added W052 current-schema read-only database-health command with static inventory, bounded quick/foreign key checks, page/freelist estimates, sanitized incomplete/incompatible results, no initialization/migration/repair, six tests. Health report is not a full structural or external media integrity verification. CI pending.

- [ ] W052.1 — Read-only integrity diagnostics
- [ ] W052.2 — Migration rollback fixture matrix
- [ ] W052.3 — Index/query plan review
- [ ] W052.4 — Non-destructive retention and orphan previews

Acceptance: commit reviewable changes and focused regression evidence; record unavailable validation separately. Do not mark complete on source changes alone.

### W053 — Accessibility and usability

Cycle 115: shared nonmodal inline focus helper and initiating-control/fallback-heading handling across campaign, media task, discovery job, media review/permission and mock-account confirmations; remaining discovery table captions, workflow policy save guidance and status announcements. No confirmation bypass or backend/schema changes. Source review only; native/TS build and focus timing, folder editor/detail/scan and full async interaction validation remain deferred under D031.

Cycle 114: explicit column headers, captions and named keyboard-scroll regions across nine tables in eight desktop panels; accessible field descriptions and invalid-state markers in campaign, permission, resource and analytics forms; status announcements for loading/empty/error and persistent action feedback. No backend, permissions or schema changes. Native/TS build, assistive technology, confirmation focus restoration and remaining panel audit outstanding.

Cycle 113: desktop shell skip link, focus transfer on page navigation, explicit main landmark name, queue table caption/column headers/keyboard scroll region, pagination status, shared focus/forced-colors CSS, responsive reflow and backup preview checkbox/status semantics. Added native accessibility acceptance checklist. No IPC or schema change. Python CI does not validate frontend, no native/TS build or assistive technology test performed. Remaining W053 form/table and asynchronous state review.

- [ ] W053.1 — Keyboard navigation and visible focus
- [ ] W053.2 — Accessible form errors and table headers
- [ ] W053.3 — Responsive narrow-window layouts
- [ ] W053.4 — Empty/error/loading state consistency

Acceptance: commit reviewable changes and focused regression evidence; record unavailable validation separately. Do not mark complete on source changes alone.

### W054 — Release preparation

Cycle 119: consolidated release acceptance evidence into RELEASE_ACCEPTANCE.md with commit-scoped CI links, 726 Linux 3.13 tests (719 passed, seven native-media skips), three successful offline integration tests and 14 scoped gates. Latest matrix 2/4 successful at review. Native compilation, actual AI/media runtime, dependency audit, packaging, original feature inventory and live platform gates remain outstanding. No release authorization or production change.

Cycle 118: three disposable offline integration tests exercising real local discovery, rights gates, queued transcription/render journal, candidate review, simulated account/draft/calendar/attempt and analytics, runtime reporting, database health and snapshot restore. Test-only generated audio/provider and mocked media encoder/probe; separate genuine simulated-transcript rejection and revoked-permission attempt gate. No native inference/encoding, real media, network or publishing evidence; no production changes. CI pending.

Cycle 117: native build configuration source audit, six static regression tests covering aligned versions, strict local frontend build, capability/Cargo inventory, CSP, 33 fixed IPC commands and read-only Python CI. Added native build/release evidence checklist. No lockfiles fabricated, dependency install, native compilation, permission or packaging change. Prior setup CI status recorded; new tests pending.

Cycle 116: offline setup-diagnostics CLI with fixed PATH inventory, optional package metadata, Python/SQLite and desktop interpreter configuration state; five regression tests and offline setup/troubleshooting documentation. No subprocesses, installation, database, network or GPU/model execution. Corrected stale README entry-point status; native build and dependency audit still deferred. CI pending.

- [x] W054.1 — Offline setup and prerequisite diagnostics (Python CI 47572016969)
- [ ] W054.2 — Native build checklist and reproducible configuration review
- [x] W054.3 — Synthetic end-to-end fixture workflow (CI 47572428626; offline fixture scope)
- [x] W054.4 — Release acceptance evidence checklist (RELEASE_ACCEPTANCE.md; not a release approval)

Acceptance: commit reviewable changes and focused regression evidence; record unavailable validation separately. Do not mark complete on source changes alone.

### W055 — Feature traceability and cleanup

Cycle 122: consolidated 55 existing packages and all 220 checklist IDs into 11 primary acceptance groups and seven cross-cutting overlap clusters; created separate 15-package independent follow-up queue F001–F015. No original requirements removed or automatically closed. Two source review findings prioritized: optional worker timing exception isolation and SQLite internal-object filter literal matching. No reproduction or source fixes in this documentation cycle.

Cycle 121: reconciled all 55 package evidence states with representative named modules in the successful Linux 3.13 log (run 47572428626, 726 tests, 719 passed, seven native skips). 53 packages have observed Python test anchors; W053 remains source-only and W055 documentation. Module counts are non-additive single-line observations, not per-feature acceptance. Historical notes and all 220 IDs preserved; original inventory D006 unresolved.

Cycle 120: all four end-to-end CI jobs confirmed successful; added FEATURE_TRACEABILITY.md mapping all 55 existing packages and preserving all 220 original checklist IDs, primary roadmap scope, representative source, evidence scope and outstanding boundaries. Original 379-entry inventory remains missing (D006). Mapping is not per-feature acceptance or a completion percentage. W055 status/evidence reconciliation and overlap consolidation remain.

- [x] W055.1 — Map backlog packages to roadmap milestones (FEATURE_TRACEABILITY.md)
- [x] W055.2 — Record implemented versus validated statuses (WORK_PACKAGE_EVIDENCE.md; representative scope, not per-feature acceptance)
- [x] W055.3 — Consolidate duplicate backlog items without losing scope (ACCEPTANCE_GROUPS.md)
- [x] W055.4 — Document deferred dependencies and next independent work (FOLLOW_UP_BACKLOG.md)

Acceptance: commit reviewable changes and focused regression evidence; record unavailable validation separately. Do not mark complete on source changes alone.

## Owner/external dependencies — defer, do not block independent work

Project license choice (D001), native toolchain and smoke tests (D002/D004/D007), live eligible accounts/API permissions and explicit live posting authorization (D005/D008), actual local inference/model/runtime validation (D009/D011), reference hardware NVENC benchmarking (D010). D003 baseline resolved; D006 original inventory reconciliation remains open. Use official account eligibility and platform rules. No new authorization is granted by this backlog.
