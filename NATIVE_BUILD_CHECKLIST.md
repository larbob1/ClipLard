# Native build and release evidence checklist

Baseline: development v0.1.0, Python v0.1.0.dev0, schema 39. Source configuration reviewed on 2026-12-05. This is not a release or permission to install dependencies, distribute artifacts, sign packages or publish content.

## Source configuration findings

| Area | Observed source | Remaining evidence |
|---|---|---|
| Version alignment | Python 0.1.0.dev0; npm, Cargo and Tauri 0.1.0 | Verify installed binary and backend version |
| Frontend | Node 22 documented, Vite local-only development host, strict TypeScript/noEmit | Actual TypeScript and production build |
| Native | Tauri 2 and Rust edition 2021, 37 fixed custom IPC names (current static inventory) | Actual Linux/Windows native build and IPC smoke |
| Permissions | Empty main capability permission list, no plugin dependencies in Cargo | Runtime capability, navigation and CSP enforcement |
| Launcher | Absolute configured interpreter, isolated Python mode, fixed command dispatch | Trusted installed interpreter identity, timeout/process lifecycle smoke |
| Packaging | bundle.active=false; no reviewed installer icons/config | Packaging design, signing decision, installer/uninstaller and upgrade evidence |
| Lockfiles | package-lock.json and Cargo.lock absent from baseline | Review resolved transitive dependencies, generate lockfiles on approved trusted build environment |
| CI | Python regression matrix, read-only contents and pinned action SHAs | Native matrix, action runtime review (Node 20 deprecation reported in CI), exact toolchain provenance |
| License | No project license selected | Owner decision, third-party attribution, distribution eligibility |

Static contract tests in tests/test_desktop_build_contract.py detect unreviewed drift in the existing development configuration. A passing check is not native compilation, a vulnerability assessment or proof of isolation. Changes to command inventory, CSP, dependencies or bundling must receive explicit review; do not simply relax the guard.

## Required evidence before a reproducible native build

- [ ] Identify exact commit, OS/version/architecture, compiler, Node/npm, Rust/Cargo, Python/SQLite and WebView versions; use trusted environments.
- [ ] Record exact resolved npm/Cargo/build dependencies, licenses, provenance and vulnerability review; retain reviewed lockfiles and local caches. No lockfile is fabricated from manifest ranges.
- [ ] Establish separate approved Windows and Linux build environments. On Linux verify Tauri system libraries and graphics/display stack; on Windows verify required native compiler/SDK/WebView components.
- [ ] Build a non-editable Python package from the reviewed source and install in a dedicated trusted environment using reviewed local artifacts. Confirm isolated Python import and setup-diagnostics without using real data.
- [ ] With reviewed lockfiles and dependency caches, run the documented frontend typecheck/build and native compilation. Verify offline behavior separately; cached builds are not automatically reproducible.
- [ ] Retain sanitized logs and artifact SHA-256 digests. Repeat clean builds, record any nondeterminism, and do not claim byte-for-byte reproducibility unless measured.

## Required native acceptance

- [ ] Start with a disposable fixture data directory and no real credentials; verify initial status, error handling, version compatibility and all typed bridge commands.
- [ ] Exercise timeout, invalid/malformed input, refresh after uncertain mutation, permission boundaries and recovery behavior. Verify no implicit live publishing or provider network calls.
- [ ] Complete apps/desktop/ACCESSIBILITY_CHECKLIST.md on each target platform.
- [ ] Validate optional FFmpeg, local model and GPU workloads separately; report actual output/latency rather than tool detection.
- [ ] Validate trusted backup and non-overwriting restore, scheduler stop/recovery and migration smoke without using the only copy of any real data.
- [ ] Only after packaging, license, dependency and signing decisions are approved: validate install, uninstall, upgrade and artifact distribution on disposable systems.

Evidence record: commit, platform, tool versions, command/test identifier, pass/fail/skipped, sanitized log or artifact reference, unresolved defect, owner decision where required. All unchecked entries are outstanding. Existing Python CI is evidence for backend tests only.

See [RELEASE_ACCEPTANCE.md](RELEASE_ACCEPTANCE.md) for the commit-scoped acceptance matrix and observed native-test skips. No native checklist item is marked passed by Python-only evidence.

## Local build preparation — cycle 179

Reference evidence: [local validation report](https://github.com/larbob1/ClipLard/blob/5fde3b0da0bfa9e2ec3dd376d9196345fb4e6d3e/LOCAL_VALIDATION_REPORT.md), source db71d231c2339f25a51296e6a42dae68614cb65a. No installation is authorized by this document.

| Layer | Observed gap | Review before next approved session |
|---|---|---|
| Linux desktop | Missing WebKitGTK/JavaScriptCoreGTK 4.1 pkg-config entries; AppIndicator probe missing | Verify official Tauri 2 Arch prerequisite list and current CachyOS repository package availability; do not assume one AppIndicator pkg-config name is mandatory for every build. |
| Node/npm | Host Node 26.14.0 vs documented Node 22 baseline; all eight project packages missing | Prefer reviewed Node 22 baseline or separately validate host version; resolve declared React 19, Tauri 2, TypeScript ~5.8.3, Vite 6 and type packages. |
| Rust | Rust/Cargo available, tauri crate unavailable in offline cache | Review dependency resolution and Cargo.lock; no fabricated lockfile. |
| Python | Core passed on 3.14.10; setuptools unavailable | Prepare dedicated trusted non-editable installed Python backend, preferably 3.12/3.13 baseline or explicitly validated 3.14; review build artifacts and dependencies. |
| AI inference | Faster-Whisper, CTranslate2, PyAV/OpenCV and runtime assets not established | Defer optional inference installation to a separate approval scope after desktop launch; no driver replacement or model download implied. |
| Windows | Not tested locally | Separate Windows C++ build tools, SDK and WebView2 environment required. |

Official reference: https://v2.tauri.app/start/prerequisites/ (Arch section checked 2026-12-05). Upstream lists webkit2gtk-4.1, base-devel, curl, wget, file, openssl, appmenu-gtk-module, libappindicator-gtk3, librsvg and xdotool. Verify actual installed packages and repository availability; avoid blind system upgrades or partial upgrades. Do not run privileged package commands from automation.

Before installing anything: review a separate approval for package sources, scope, lockfile resolution and system changes. For the next local validation batch, first use a disposable checkout and data directory (including a disposable OS app-data location for desktop launch), record exact commit, run npm run check:dependencies, npm run check:source, npm run check:backend-types when the compiler is available, then after approved dependency provisioning run actual npm run build and native Tauri build without bundling. Test isolated installed Python import and fixed IPC; ensure no personal data is initialized or migrated. Retain sanitized evidence and lockfile diffs for review. Stop at first unsafe or unapproved operation; continue other read-only checks.

The new dependency inventory checks metadata and lockfile presence only. Neither proves compatible versions, dependency provenance, lockfile validity or successful compilation. No changes to manifest ranges, native permissions, bundle settings, system packages or driver configuration.

## Explicit desktop backend data directory (development builds)

The native launcher now requires both `CLIPLARD_PYTHON` and `CLIPLARD_DESKTOP_DATA_DIR` in its launch environment. Choose an absolute, existing, trusted directory. For smoke testing, create a new empty disposable directory and use its absolute path, not your normal application data or an existing project database. The launcher rejects missing, relative, unavailable, non-directory and direct symlink paths, canonicalizes the directory, and passes `--data-dir` before the fixed CLI subcommand. Missing or invalid configuration fails closed; the backend does not run. This applies to all current development builds, including release-mode test binaries. CLI default behavior is unchanged.

This is an operator-selected storage location, not an OS sandbox or a defense against hostile directory replacement, symlinked database files or arbitrary source paths. Do not choose untrusted directories; native runtime and Windows path behavior remain unverified. No new WebView option, IPC handler or capability permission is exposed.

For the next approved smoke, use an empty fixture directory and an installed non-editable backend in a dedicated environment. Set both environment variables before launch; on Linux use export, on PowerShell use $env assignments. First confirm the CLI with the explicit --data-dir, then launch the desktop and verify the fixture database is the only database initialized. Also isolate WebView/application cache via a disposable OS profile or approved platform-specific isolation; the backend directory alone does not isolate all native runtime state.

## Persistent caption revision acceptance — cycle 252

Use only a disposable synthetic database and an approved native development environment. The fixed IPC inventory is now 59, not the older historical counts. None of the following is marked passed by static checks or Python-only tests.

- [ ] Run installed dependency checks, source/strict backend checks, long-highlight contract assertions, actual React TypeScript build, and native compilation.
- [ ] Open saved draft history, browse revision metadata (including after revocation), confirm exact lookup and clamped pages, and verify no private correction text in historical responses.
- [ ] Preview corrections across pages, reject an invalid/stale request, verify text and save controls disappear, explicitly restore the last verified request through fresh eligibility checks, and test close/reset/replay change with late responses.
- [ ] Prepare a nonempty correction set, verify plaintext/backups disclosure and explicit confirmation, save once, repeat exact save without a duplicate, test uncertain-result lookup and separately confirmed retry, confirm no automatic writes on navigation.
- [ ] Recover a saved multi-page revision, verify exact identities and timing, revoke permission and ensure further text reads fail while historical metadata remains readable.
- [ ] Inspect sanitized logs and command arguments; private correction text travels via bounded stdin, not argv or diagnostic persistence.
- [ ] Review the read-only single-record removal selection; no destructive control is enabled. Actual removal requires separate generation/retirement design and approval, with disposable concurrency/restore fixtures first.

## Generation-bound caption removal acceptance — cycle 261

Current fixed IPC inventory: 62. Supersedes the earlier 59-route and preview-only notes above. Use a disposable synthetic database, never a real user database, for these checks. These are acceptance requirements, not completed native tests.

- [ ] Run strict TypeScript checks and contract assertions, actual React build and native compilation. Confirm the three removal routes have fixed argument and response contracts.
- [ ] Open removal review for one historical revision; recovered text and any parallel draft replay/editor must close. Check metadata only, distinct preview and confirmation actions, warning about retained plaintext copies and invalidated pending confirmations.
- [ ] Try stale/missing selection, malformed response, wrong generation and double click. Confirm no unintended write, no implicit refresh or retry, and no stale result appears after changing scope.
- [ ] Confirm one logical removal on the disposable fixture; refresh history and verify only the selected row is removed, parents and other revisions preserved. Confirm prior save confirmations fail, including duplicate retry. Freshly prepared same-content recreation requires separate confirmation.
- [ ] Simulate uncertain commit response. Check the original generation and selection receipt, distinguish matched from unknown, and verify no current-absence or erasure assertion. Supersession and restore clear or replace the marker; no automatic retry.
- [ ] Verify removal after permission revocation without opening source media. Check history refresh and receipt behavior on both platforms, and confirm no caption text enters logs/arguments or diagnostic persistence.

## Automated source-only validation — cycle 262

The separate desktop-source workflow runs eleven fixed source/contract checks on a hosted Linux runner with an already installed TypeScript compiler. It does not resolve or install npm dependencies; missing compiler fails the workflow explicitly rather than treating a skipped suite as success. It reports actual compiler and Node versions, per-suite outcomes, and fails if any child fails. Local equivalents use the existing dependency via npm run check:offline, or an explicitly selected absolute CLIPLARD_TYPESCRIPT_MODULE path. No native launch, real React/Tauri typecheck, dependency integrity claim or user database access is part of this workflow. The runner compiler may differ from the declared ~5.8.3 range; lockfiles and installed dependency acceptance remain deferred.

## Compiler-independent runtime contracts — cycle 263

The first hosted source workflow (47605276851) failed before running any assertions: Node 24.22.3 was installed, but the expected global TypeScript module was absent. The full local check:offline command continues to require the compiler and eleven suites. Hosted CI now explicitly chooses nine runtime-only assertion suites using Node 24+ built-in TypeScript stripping when the compiler is absent. Both compiler-dependent suites are reported BLOCKED in workflow summary and machine-readable runner output. The runtime-only result cannot satisfy compiler checks, real React/Tauri typechecking, dependency compatibility, native compilation or native IPC acceptance. Both modes use the same assertion bodies; the runtime-only mode imports the same self-contained TypeScript modules directly rather than transpiling them. Any selected assertion failure fails the job; no compiler installation or network dependency resolution is attempted.

The previous Python workflow (47605276865) also failed its new static test due to a mistakenly escaped newline in the permissions assertion. Corrected that assertion to test the actual read-only YAML line break. New workflow results are pending.

## First runtime contract results — cycle 264

Hosted workflow 47605540779 successfully executed eight of nine isolated runtime suites using Node 24.22.3 without the TypeScript compiler. The long-highlight test module failed before running assertions because lineage and draft save fixtures both declared a top-level receipt variable. Renamed these independent fixtures and their references, preserving the assertions. A static scan of the revised module found 71 unique top-level declaration names (limited to simple declarations, not a substitute for parsing). The Python permission-newline regression was corrected: Linux 3.13 ran 942 tests, 932 passed and ten skipped, both Linux jobs successful. New frontend workflow results are pending. Strict backend/source compiler checks and native acceptance are still blocked; this is not a release-ready claim.

Cycle 265 evidence: hosted desktop workflow 47605718193 executed all nine runtime assertion suites successfully, including long-highlight, advisory draft, caption correction, saved revision and removal contracts. This closes the runtime fixture syntax regression only. The two compiler-based suites were blocked; actual React/Tauri/native acceptance remains unchecked.

Cycle 268: current fixed route inventory is 63, adding the read-only advisory conversion review route. Native acceptance must verify original versus saved revision discrimination, exact fingerprints and prior review drift, metadata-only response and rejection of any false production readiness. Previous runtime verifier assertions passed (47606340388); actual native IPC remains unverified.

## Conversion prerequisite review acceptance — cycle 269

- [ ] In a disposable synthetic database, select original captions and separately a saved correction from historical revision history; confirm no text displayed in the metadata-only review and no implicit conversion or fallback.
- [ ] Open and close review during delayed replay; change draft/campaign or navigate away and confirm stale result is not displayed. Verify recovered text clears and removal/history are mutually exclusive with active review.
- [ ] Check absolute source origin beyond 600 seconds, clip-local duration, caption counts and explicit native/production blockers. Recheck exact prior digest, rotate generation or change eligibility, and confirm prior results are hidden on mismatch. A new review must be explicit.
- [ ] Confirm no candidate, transcript, media output, render or publication is created. Actual React/native IPC execution unverified.

Cycle 271: conversion review acceptance now checks v2 enclosing digest and independent v1 coordinate manifest digest, explicit trim-relative caption basis, old-review digest rejection and generation rotation. Arithmetic checked does not establish measured duration, actual decoder seek or production authority. Native acceptance remains unchecked.

## Receipt inventory and native seek acceptance — cycle 288

The new read-only observation IPC route is included in the fixed routing inventories; no permission expansion. Verify its native launch, malformed scope/digest rejection, current eligibility, missing historical coverage, exact recheck and stale-response cancellation in a disposable database. The offline PCM reference comparator is a fixture diagnostic only. Native acceptance must retain independently generated nonperiodic reference samples, actual trusted decoder executable and loaded dependency identities, sequential reference decode and absolute seek output comparison, boundary/overlap cases, codec/resampling/timestamp limitations, and exact commit/platform/tool evidence. Loaded Faster-Whisper/CTranslate2/PyAV and CPU/CUDA dependency identity and model asset reads are still unverified. No new acceptance item is marked passed.

## Lossless native seek fixture — cycle 289

Optional Python native regression exercises six absolute PCM windows in a disposable lossless Matroska fixture with an independently generated reference and sequential decode. Record actual test outcome per platform; absence of FFmpeg is a skip, not a pass. This covers only the tested zero-origin mono 16 kHz fixture, not compressed codecs, nonzero origins, resampling, loaded dependencies or production admission. No native acceptance box checked solely from fixture construction.

Cycle 290 extends the lossless fixture matrix to four fixed container/codec pairs. Each native profile needs an observed pass or explicitly reported failure/skip; direct isolated FFmpeg experiment is not owner acceptance. Test nonzero start times, resampling and lossy codec delay separately before generalizing. No native acceptance item marked complete.

Cycle 291 adds fixed timing diagnostics with independently generated marker plateaus and checked container/stream origin. Direct isolated FFmpeg 7.1.5 observations show sample-count and sequential-slice discrepancies on 44.1/48 kHz inputs, including offset 48 kHz. Do not claim seek acceptance for general resampling; compare native outcomes on both target platforms, retain strict length and investigate a bounded sequential-reference strategy separately. The diagnostic interior comparison excludes transition and edge samples; it cannot certify waveform fidelity. No acceptance checkbox completed.

Cycle 292 stages a bounded sequential resampling candidate, not a production fix. Validate exact EOF sample coverage, repeated decode, absolute slice/overlap consistency, resource cost and actual timestamp continuity across native platforms. Longer media requires separate bounded storage or streaming design and permission/cleanup review. Direct isolated fixture comparisons are not native acceptance. No acceptance checkbox completed.

Cycle 293 stages private sequential PCM storage for at most two hours. Synthetic storage validation is not native execution or cleanup-after-crash evidence. Review streaming subprocess lifecycle, concurrent disk budgets, revocation, temporary storage privacy and abnormal termination on both platforms before any worker activation. No acceptance checkbox completed.

Cycle 294 stages bounded stdout streaming into the private PCM spool. Test actual decoder cancellation, deadline, nonzero exit, oversized/short output, cleanup, disk pressure and permission changes on both platforms. The direct-child lifecycle and POSIX group cleanup do not establish Windows descendant containment or hard disk-I/O deadlines. Synthetic Python subprocess tests are not native FFmpeg acceptance. No acceptance checkbox completed.

Cycle 295 connects the streamed candidate to the four fixed native timing profiles and requires matching full reference fingerprints and absolute slices. Record actual native outcomes separately from synthetic subprocess cleanup; keep general timing, long duration, resource, permission, crash and loaded-runtime gates open. No native acceptance checkbox completed.

Cycle 296 stages an existing-attempt ownership fence only. Native acceptance must exercise it with real decoder cancellation, verified snapshot identity, resource/permission changes and cleanup before production integration. No actual live resource measurement or native seek/runtime proof. No acceptance checkbox completed.

Cycle 297 stages an internal owned-window streaming context. Verify real decoder cancellation and source-copy cleanup under revocation, reservation changes, source drift and exceptions on target platforms; test full-boundary cost. It leaves the existing attempt reservation untouched, and must not be activated until timeline continuity and completion-transaction fences are reviewed. No acceptance checkbox completed.

Cycle 298 stages pure exact-grid supplied frame metadata continuity review. Native acceptance must separately establish selected stream, complete enumeration, audio/video origin and codec delay/discard semantics. Coarse timestamps and fractional endpoints are unsupported; do not widen tolerance to claim acceptance. No native continuity or A/V sync proof and no acceptance checkbox completed.

Cycle 299 stages bounded FFprobe metadata capture and optional native PCM fixture review. Validate actual executable/version, complete enumeration, selected stream, side-data semantics and independently established video-relative origin. Large frame metadata capture may exceed the 4 MiB bound; never accept partial coverage. Native continuity and A/V sync remain unverified.

Cycle 300 stages incremental compact frame enumeration. Native acceptance must confirm output grammar/version, EOF, actual long-duration capture costs, selected stream/side data and independent A/V origin. Two-hour synthetic metadata coverage is not two-hour native decode evidence. No acceptance checkbox completed.

Cycle 301 stages narrow exact declared A/V interval checks. Matching headers do not establish actual audiovisual synchronization, video continuity or edit-list semantics. Native fixture tests and composed source-bound review remain pending. No acceptance checkbox completed.

Cycle 302 stages a source-bound composed metadata review. Native acceptance must still establish video frame continuity, edit-list semantics, actual source decode and loaded runtime, plus permission/resource lifecycle. Mocked probe calls and pure parser matches are not native acceptance. No acceptance checkbox completed.

Cycle 303 stages pure supplied progressive CFR video-frame metadata continuity review. Native acceptance must independently establish selected cadence, time base, explicit durations, presentation order, side data, full EOF and decoded contents. VFR, B-frame/reordered, interlaced and repeat-picture cases remain unsupported. No acceptance checkbox completed.

Cycle 304 stages bounded native progressive MPEG-4 video frame metadata streaming. Confirm actual target FFprobe output grammar, explicit duration, cadence and presentation flags with synthetic native fixtures; unsupported versions remain deferred. No native acceptance checkbox completed.

Cycle 305 composes both metadata streams and corrects an observed FFprobe 7.1.5 omitted field_order header compatibility issue while requiring explicit progressive per-frame flags. Combined schema 2 is not native continuity or admission authority. Run complete native fixture harness, including container edit-list semantics, before production review. No acceptance checkbox completed.

Cycle 306 stages narrow MOV direct edit-list review. Only absent or exact identity edits with matched declared durations are candidates; unknown inspected hierarchy/fragmentation and ambiguous tracks are rejected. Sample tables and opaque metadata are not inspected. Native end-to-end tests and source-bound integration remain pending. No acceptance checkbox completed.

Cycle 307 composes direct MOV edit checks with both frame metadata scans under source identity boundaries. Optional full native aligned/delayed test added; actual execution still required. Handler/grid mapping is not a native track-ID or sample-table audit. No acceptance checkbox completed.

Cycle 308 stages explicit native track-ID reconciliation and pure bounded stts payload validation. Source-bound sample-table traversal, composition offsets, sample/chunk coverage and actual native acceptance remain pending. No acceptance checkbox completed.

Cycle 309 stages optional source sample-table timing review (stts and stsz declared count/extent, ctts rejected). Sample size values, chunk mapping, data references and payload coverage remain unverified. Actual native fixture and combined source-bound integration pending.

Cycle 310 requires direct sample timing reconciliation in the unified metadata diagnostic. Verify native actual fixture execution, sample description/data-reference constraints and sample/chunk byte ranges before any admission review. No acceptance checkbox completed.

Cycle 311 stages pure supplied sample/chunk layout review only. Source-bound table location, local data references, cross-track range overlap and native execution remain pending. No acceptance checkbox completed.

Cycle 312 stages optional direct local reference inspection and pure paired chunk-overlap checking. Source-bound actual layout traversal, codec payload semantics, native fixture execution and production admission remain pending. No acceptance checkbox completed.

Cycle 313 stages opt-in actual chunk table traversal and paired layout comparison under existing direct MOV inspector. Combined source-bound mandatory reference/layout check and native acceptance remain pending. No acceptance checkbox completed.

Cycle 314 integrates mandatory direct reference and chunk-layout checks into the combined diagnostic (schema 5). Early independent container preflight and actual native fixture acceptance still required; codec payload semantics, actual bytes and runtime remain unverified. No acceptance checkbox completed.

Cycle 315 stages standalone container-only preflight (derived candidate expectations plus required reference/layout checks). Unified early invocation and final independent native reconciliation remain pending, as does actual native fixture acceptance. No acceptance checkbox completed.

Cycle 316 requires early complete container preflight and final independent native reconciliation with three digest pins. Actual native fixture execution and production admission remain pending. No acceptance checkbox completed.

Cycle 317: isolated FFmpeg/FFprobe detected, complete source checkout blocked by GitHub DNS failure. Native repository harness not run. Offline setup diagnostics now reports explicit desktop data-directory configuration states without paths, directory creation, DB access or subprocesses. Detected settings do not establish isolation, writability, launcher compatibility or native build acceptance.

Cycle 318 adds workflow-scoped prerequisite detection and troubleshooting guidance to offline setup JSON. A detected group is not native acceptance; platform libraries, dependency resolution, configured interpreter execution, fixture isolation, codec validation and real inference remain separate. No native execution or new acceptance checkbox.

Cycle 319: Settings setup panel source uses a fixed no-argument diagnostic IPC and projected response contract; static and isolated contract checks pending. Native GUI/typecheck/compilation not performed. Existing explicit interpreter and directory launcher prerequisites remain. No acceptance checkbox completed.

## Short candidate caption editor acceptance — cycle 400 (R009)

Reviewed source `5efa7733dd5994988b629a8f1f92ad164aa5a391`. Current fixed route inventory is 85. All checks below remain outstanding as native acceptance. Use disposable synthetic data and an approved build environment, never the owner's real records.

- [ ] Actual React typecheck/build and Tauri build on Windows/Linux; exercise both caption IPC routes, bounded stdin, malformed scope/Unicode, timeout and no private text in argv/logs.
- [ ] Select approved candidates, load segment/word cues, edit timing/text, add/remove cues, verify explicit preparation and save, then separate approval; test stale source/permission/head/approval fences and navigation during delayed responses.
- [ ] Independently compare SRT byte count/digest with actual backend output; confirm schematic style previews do not imply rendered output or saved styles. Verify fixed font availability, glyph bounds, safe-zone clearance and ASS timing with synthetic decoded media separately.
- [ ] Interrupt save and approval results, inspect exact recorded historical references after revocation, test matching/conflicting/absent/unavailable and explicit acknowledgement. No automatic retry. Confirm app-session scope and record restart-durability gap rather than claiming persisted recovery.
- [ ] Review approved current caption in composition with exact trim/profile; reject intersecting or rounding-lost cues, superseded and unapproved revisions. Verify actual media output and native integration only in approved separate render test.
- [ ] Verify keyboard focus, accessible input names, cue removal, confirmation/error announcements and reflow. Record exact commit, OS, tools, results and sanitized evidence; no WCAG or release claim.

## Branding template acceptance — cycle 407 (R010)

Reviewed source `6703e4e3ede4bfd7a42b9309202585abab9b3860`; fixed IPC inventory 88. Use disposable synthetic fixtures and approved Windows/Linux build environments. All checks remain outstanding for native acceptance.

- [ ] Actual frontend typecheck/build and Tauri build; exercise branding inventory, preparation/save and recovery IPC, exact field/size rejection and bounded stdin. No logo path or private settings in diagnostic logs.
- [ ] Browse campaign-scoped heads, empty/clamped pages and refresh. Verify recorded logo metadata does not trigger asset access; logo-bearing templates remain read-only. Create stable identity, edit name/font/color/style, prepare and separately confirm append; reject stale head, repeated confirmation and changed settings.
- [ ] Verify static style sample is clearly illustrative; actual font availability, ASS glyph bounds, safe zones and decoded output require separate native media tests. Check keyboard, focus, color input and reflow.
- [ ] Interrupt write response; inspect exact matching/conflicting/absent/unavailable observation including superseded head; require acknowledgement and fresh inventory, no automatic retry. Record restart durability as outstanding.
- [ ] Compose current exact branding with approved captions and matching profile; reject stale revision and style mismatch. Verify actual native logo selection/confirmation and composition only after separate asset handling review; no arbitrary path access or publication.

## Managed subtitle sidecar acceptance — cycle 416 (R011)

Reviewed source `cc314b13638476f485cffb3627035703e834928b`; fixed IPC inventory 91. All checks below remain outstanding for native acceptance; use disposable synthetic fixture data roots only.

- [ ] Actual React typecheck/build, Windows/Linux Tauri build and exact fixed preparation/export/recovery IPC; reject unknown fields, oversized input, arbitrary paths and unconfirmed exports.
- [ ] Load approved current translation; prepare both SRT and VTT; inspect Unicode, immutable timestamps, canonical bytes and size/digest; clear preview on scope/format/edit/refresh and reject stale/revoked source.
- [ ] Confirm managed path under configured data root; verify non-overwriting hard link, actual file bytes, duplicate refusal and unsupported filesystem errors. Do not use actual user media or change exported video.
- [ ] Interrupt receipt; inspect matching/conflicting/absent/unavailable managed files; verify independent size/digest, no content/path disclosure or current eligibility claim, explicit acknowledgement, no retry. Restart durability still open.
- [ ] Exercise keyboard/focus/reflow, Windows path/reparse behavior and native hostile filesystem concurrency separately. Optional native destination picker remains separately gated. No publication permission or platform contact.

## Synthetic learning preference acceptance — cycle 426 (R012)

Reviewed source `6de9f2500daae8c7b6cace5a0cfa1b18dc4f7605`; fixed IPC inventory 95. All native checks remain outstanding; disposable synthetic data root only.

- [ ] Actual React typecheck/build and Linux/Windows Tauri IPC for inventory, proposal, change and recovery; reject malformed keys, oversized input, stale baseline and unconfirmed writes.
- [ ] Verify campaign isolation, history pagination, all five fixed fixtures, current/evaluated/recommended weights, loss units, rejection reasons, independent digests and capacity boundary. No live metrics/model training or production consumer.
- [ ] Explicit apply/reset confirmation on first-page snapshot; exact before/after revisions, immutable prior history, stale and duplicate refusal, rollback on receipt failure.
- [ ] Interrupt response and inspect matching/conflicting/absent/unavailable historical target/prior/current head; explicit acknowledgement, fresh history, no retry or write attribution. Restart durability remains open.
- [ ] Keyboard-only navigation, focus recovery, labels, live status, reflow and assistive technology validation; no claim from source review alone.

## R013 cross-language contract and accessibility acceptance — cycle 442

Source checkpoint: `881e49c2cd6653167634da258c606cf408bae0d2`; cycle 440 Python matrix 47663589057 passed all four jobs, cycle 441 desktop offline contracts 47663828402 and both Linux jobs in 47663828383 passed, Windows pending at inspection. Cycle 442 adds inventory/read-only and draft reset focus handling; new CI pending. Offline contract/static evidence is not native acceptance.

- [ ] Build and run actual Linux/Windows React/Tauri application; exercise fixed IPC request/response bounds, duplicate JSON rejection, exact stdin delivery, and malformed replies without trusting a partial receipt.
- [ ] Verify keyboard navigation to pinned editors, row removal, explicit read/prepare focus, write-start remounts, session dismissal and inventory page replacement; ensure ordinary refresh and delayed completions do not unexpectedly move focus.
- [ ] With assistive technology, verify mounted session summary announces pending, uncertain, recorded receipt and idle transitions; verify names, validation text, scroll regions, visible focus and narrow-window reflow. Check overlapping session announcements and actual errors.
- [ ] Simulate failed preparations, stale data and interrupted writes using disposable synthetic data; ensure confirmation remains explicit, recovery is read-only, uncertain results do not become verified receipts, and no automatic retry occurs. Restart-durable recovery remains separately outstanding.

R014 metadata recovery source checkpoint (cycle 445): with a disposable database, verify matching superseded target, conflicting and absent target, revoked/missing source, malformed record and unavailable inspection; confirm no content disclosure, no write attribution, no session reset on unavailable inspection, and explicit acknowledgement followed by fresh editor load. Test navigation, keyboard focus and interrupted IPC on actual Linux/Windows. Restart-durable recovery remains separately open.

R014 translation recovery source checkpoint (cycle 448): separately exercise translation revision versus managed subtitle file recovery. Verify superseded, matching, conflicting and absent revision observations, malformed stored text/chronology, missing source/export, revoked permission, language scope, unavailable inspection lock and explicit acknowledgement. Recorded export state is not verified bytes, cue alignment or eligibility; no text disclosure or write attribution. Test native IPC and keyboard/navigation with disposable data. Restart durability remains open.

R015 mock draft/reservation guard (cycle 451): exercise unavailable, stale, matching, conflicting and absent inspection, acknowledgement and reset across navigation using disposable mock data. Only an owned successful observation plus acknowledgement may clear uncertainty; no write attribution or automatic retry. Confirm saved receipt dismissal remains available. Native interaction and restart durability unverified.
