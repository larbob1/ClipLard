# Desktop shell

Tauri 2 / React / TypeScript development scaffold. Native execution and frontend builds remain unverified. The dashboard requests actual local source counts through a fixed read-only Tauri command; other metrics are unavailable until implemented. No generic shell command, external account access or publishing capability is exposed.

Requirements: Node.js 22, npm, Rust stable, Python 3.12+, and the OS prerequisites listed at https://v2.tauri.app/start/prerequisites/.

From the repository root, install the Python package into a dedicated virtual environment (non-editable install for isolated interpreter mode). Set CLIPLARD_PYTHON to the absolute path of that environment's Python executable and CLIPLARD_DESKTOP_DATA_DIR to an absolute existing trusted backend data directory in the process environment launching Tauri (use an empty disposable directory for smoke testing). Only use a trusted interpreter and installed package; do not set this to an untrusted executable. No HTTP service or token is required for this fixed native IPC command.

From apps/desktop, after reviewing dependency versions:

```sh
npm install
npm run build
npm run tauri dev
```

Dependency lockfiles and icons must be generated and reviewed before reproducible builds. Native packaging and GUI validation remain outstanding. Browser-only Vite preview will report backend unavailable because it has no Tauri IPC.

The read-only bridge now invokes the fixed `desktop-status` command. Dashboard, Campaigns and Processing display real historical counts with manual refresh. Campaign list is limited to the first 25 by name; totals cover all campaigns. No credentials, source paths or permission evidence exposed by the structured fields. Legacy `status` CLI remains v2. No account, queue or campaign mutation controls. Native compilation and bridge smoke remain outstanding.

Desktop status contract v2 adds 25-item campaign pages (`desktop-status --page N`, zero-based, maximum 40000; clamps to last available page). The Campaigns view can explicitly pause/resume through a typed native command that validates campaign UUID, boolean and expected mode. Resume requires user confirmation and rejects a changed mode. These controls do not start workers, cancel running processes, change policies or enable publishing. If the bridge times out, refresh before retrying. Creation/editing and individual queue controls remain CLI-only. Native build and IPC validation pending.

Campaigns now supports creation, editing and duplication through typed detail/save commands. New and duplicate campaigns are manual and paused; mode changes require a separate resume. A content revision prevents overwriting newer campaign preference changes. Copies carry only the original topic and numeric preferences, not workflow policies, sources, permissions, media or accounts. Save failures may be ambiguous; refresh before retrying creation or duplication. No deletion, automatic worker startup or publishing. Native build and IPC validation pending.

Processing now includes a paginated task history with campaign name/ID, kind and state filters. Queued cancellation and failed transcription retry require confirmation; attempt checks prevent stale actions. Refresh after ambiguous outcomes. Running tasks and review-required exports remain CLI recovery only. No process termination or automatic retry.

Source videos, Permissions and Clips now expose bounded local library records, candidate transcript excerpts with explicit separate source review confirmation, approval/rejection and export integrity checks. No video player or permission-edit controls yet. Native build and IPC validation pending.

Source/Permissions views now support exact registered-source detail, explicit record/renew/revoke, optional expiry and byte eligibility checks. Evidence is sent through bounded stdin, not arguments or logs. Refresh after uncertain outcomes. No acquisition or publishing; native execution pending.

Source records expose Inspection history: fixed read-only IPC, 25-item pages, stored probe metadata and sanitized failures. Probe execution and recovery remain CLI-only/deferred. Native validation pending.

The Settings page now includes resource mode, worker cap, disk/RAM minimums, GPU utilization threshold and pause-on-reported-gaming controls. Refresh reads current backend settings and admission reasons; saves require a matching revision. GPU and idle/gaming measurements are intentionally unknown in the desktop snapshot. No native build or interactive test is claimed.

W033 adds a configurable minimum free VRAM preference and a temperature display (unknown without telemetry). The desktop does not infer gaming, idle state or actual GPU temperature, and native validation remains outstanding.

Campaign cards now expose per-stage transcription, highlight and render policy editors with revision-checked saves, explicit confirmation, trusted render profile selection and read-only workflow preview. Crop generation is visible in preview but retains its CLI policy editor. No tick executes through this UI. Native desktop validation remains deferred.

Logs now displays the bounded local activity ring with severity/category filters, refresh and older-event navigation. Diagnostic JSON export is CLI-only; no arbitrary file write exposed through IPC. Native desktop validation remains deferred.

Accounts displays offline mock fixtures with explicit simulated authorization, expiry, refresh, disconnect and revocation controls. No real account login or credential inputs. Native build/interaction validation remains outstanding.

Publishing exposes an explicit offline preview for a stored campaign/draft ID. Draft creation is CLI-only; the preview never publishes or establishes publication permission. Native testing remains outstanding.

Analytics provides an offline fixture report for one or two stored campaign IDs and up to 31 UTC days, with coverage and common-scale daily views. CSV export is CLI-only. Native compilation and interaction testing remain outstanding.

Settings includes a read-only database backup/restore preflight using bounded typed stdin IPC. Enter absolute local paths; trust the source before restore preview. No execution token, filesystem write IPC, new permissions or activation. Native picker/build/GUI validation remain deferred. Confirmed execution remains CLI-only.

W053 adds keyboard skip navigation, page-heading focus, visible focus/reflow foundations and queue table semantics. See ACCESSIBILITY_CHECKLIST.md for required native acceptance evidence; frontend build and assistive technology checks remain outstanding.

Before preparing a native environment, run `python -m cliplard setup-diagnostics` from the repository root. It reports detection only, never executes or installs tools. See ../../OFFLINE_SETUP.md. No reproducible native offline build or dependency lockfile validation is claimed.

See ../../NATIVE_BUILD_CHECKLIST.md for source configuration review, static guards and required native/reproducibility evidence. Packaging remains disabled; lockfiles and native execution are outstanding.

After approved dependency installation, run `npm run check:source` to recursively parse the TS/TSX source inventory and verify direct named local imports and local stylesheet references using the installed TypeScript compiler API. This does not install packages, start Vite, typecheck React props or compile Tauri. `npm run build` remains the actual frontend typecheck/build gate.

Processing includes a read-only queued task inspection panel. Copy the campaign ID from task history, select kind and optional CPU/GPU comparison, and inspect up to 25 records per page. The fixed queue-inspection command does not start workers, verify permissions or resources, or recover tasks; task controls remain separate. Native validation pending.

## Explicit desktop backend data directory (development builds)

The native launcher now requires both `CLIPLARD_PYTHON` and `CLIPLARD_DESKTOP_DATA_DIR` in its launch environment. Choose an absolute, existing, trusted directory. For smoke testing, create a new empty disposable directory and use its absolute path, not your normal application data or an existing project database. The launcher rejects missing, relative, unavailable, non-directory and direct symlink paths, canonicalizes the directory, and passes `--data-dir` before the fixed CLI subcommand. Missing or invalid configuration fails closed; the backend does not run. This applies to all current development builds, including release-mode test binaries. CLI default behavior is unchanged.

This is an operator-selected storage location, not an OS sandbox or a defense against hostile directory replacement, symlinked database files or arbitrary source paths. Do not choose untrusted directories; native runtime and Windows path behavior remain unverified. No new WebView option, IPC handler or capability permission is exposed.

For the next approved smoke, use an empty fixture directory and an installed non-editable backend in a dedicated environment. Set both environment variables before launch; on Linux use export, on PowerShell use $env assignments. First confirm the CLI with the explicit --data-dir, then launch the desktop and verify the fixture database is the only database initialized. Also isolate WebView/application cache via a disposable OS profile or approved platform-specific isolation; the backend directory alone does not isolate all native runtime state.

## Transient advisory caption corrections

After explicitly replaying a saved advisory editing draft, select **Load caption text** to read up to eight cues. Choose one cue, edit plain text, and request a preview; pagination pins the current base and revision and resubmits the complete bounded patch list. Reset a single cue or discard all corrections to return to the original. A rejected preview hides cue text until reload or close. Closing the editor, closing replay or navigating away discards component state. No changes are saved to the draft, transcript, media, export or publishing queue. Eligibility is checked on each read, not continuously; there is no export or production permission. Native UI, WebView privacy settings, keyboard/focus behavior and actual frontend build remain unverified. Use synthetic permitted fixture data for native acceptance.

Setup diagnostics in Settings distinguishes fixed interpreter and data-directory configuration reasons without displaying raw paths or backend guidance. The check requires a working native bridge; if unavailable, use `python -m cliplard setup-diagnostics` in the intended local environment. Detected files/directories do not establish executable identity, data isolation or writability. No automatic repair, installation or launch configuration changes.

Dashboard getting-started suggestions use current stored global campaign/source counts, not permission or readiness evidence. Navigation does not create campaigns or start workers. Campaign cards display their local IDs for review forms; Schedule exposes the existing read-only scheduler and simulated calendar panels. Status refresh is available throughout the workspace; it does not verify process liveness. Native interaction remains untested.

Scheduler, mock calendar and cost review forms now select campaigns explicitly from the current shared paginated status list (names and IDs). No implicit first-campaign selection. Changing campaign pages or refreshing global status clears these review panels; submit a new review explicitly. The list is not readiness evidence. Native keyboard and interactive validation remain pending.

Offline draft and clip revision/export reviews use the shared paginated campaign selector. Changing campaign clears the associated target and clip revision references; changing clip target or review mode clears dependent references. Enter the exact saved target ID and revision references explicitly; no review runs automatically. Refresh or shared campaign pagination clears the review panels. Native interaction remains unverified.

Synthetic analytics now has an independent paginated campaign browser. Explicit primary and optional distinct comparison selections persist while browsing other pages, and global status refresh resets the panel. Reports remain synthetic; campaign list records are not permission or readiness evidence. Date selection matches the existing backend UTC constraints. Native interaction remains unverified.

Candidate and export library rows can open a selected read-only revision or lineage review. The campaign and target are pinned to the displayed record; candidate review still needs the exact saved timeline/caption/branding revision references as applicable. No automatic review or rendering. Library page/filter/refresh changes close the selected review. The manual review panel remains available; native interaction is unverified.

Clip timeline and composition review now supports explicit Load recorded references, followed by separate Use actions. References are not automatically applied or submitted. Only the latest recorded approved caption for an approved candidate can be applied through this helper; the final review still checks current source bytes, payload integrity and eligibility. Manual references remain available. Branding selection and native interaction validation remain outstanding.

Composition reference lookup now includes up to 25 current recorded branding template IDs/revisions/digests from the selected campaign. Explicitly enable branding and choose Use recorded branding reference. Template payloads, names, logos and profile compatibility are not inspected. Larger inventories require manual exact references for omitted IDs; final composition preflight retains all integrity and compatibility checks. Native interaction remains unverified.

Composition reviews offer only the twelve caption-enabled fixed render profiles; timeline reviews offer all twenty-six. An incompatible profile is cleared on mode change rather than silently replaced. Profile descriptions show layout, caption style, encoder and edited crop requirements, not current hardware availability or media compatibility. Branding style and timing still require final preflight; native rendering remains unverified.

After loading recorded references, clip review blocks selections that conflict with that snapshot (scope, candidate approval, latest timeline, approved latest caption and known branding head). Failed refresh clears prior revision fields; successful refresh retains them for explicit correction. If the ordered branding prefix is truncated, manually entered IDs beyond its boundary remain unknown rather than invalid. Manual exact references without lookup remain supported. Final backend checks remain mandatory; snapshot agreement is not current eligibility or payload verification.

Publishing includes a recorded mock draft browser: select a campaign, load inventory, select a draft, then explicitly run the existing offline preview. The browser has 25 records per page and never certifies eligibility or account readiness. Inventory/preview identities must agree. Manual exact ID entry remains available; refresh and page changes clear selection. Native interaction remains unverified.

Valid mock calendar rows can open an inline offline draft preview pinned to the recorded campaign, draft ID and platform. A separate preview action is required; the result identity must match the selected row. Page changes, refresh and campaign changes close the preview. Invalid calendar records expose no action. No retry, reconciliation or publication is performed; native interaction remains unverified.

A fixed bounded desktop draft review bridge now supports recorded metadata/translation references and exact read-only compatibility results. Response projection checks draft identity, revision hashes, approval-aware selection, title/description comparisons and subtitle-only translation metadata. The UI is not exposed yet; native compilation and interaction remain unverified. No draft writes or live publishing.

After an offline draft preview, the metadata/subtitle compatibility panel can explicitly load saved revision references, choose metadata-only or metadata plus an approved latest subtitle language, and separately run the exact compatibility review. It compares stored and reviewed titles/descriptions, lists reviewed but unapplied hashtags and reports subtitle cue counts/duration/hash. Reference refresh and failed review reset the selection; changing draft previews unmounts the panel. The first 25 languages are listed; omitted languages require the existing exact CLI. No editing, publication, subtitle generation or translation file writes; native interaction remains unverified.

Mock draft previews now share platform-specific metadata validation with the compatibility panel, require exact offline response fields and valid reason combinations, and project only validated fields. Draft/calendar review results are hidden when the selected scope is invalid. Mock readiness describes the preview time only. Native interaction remains unverified.

The simulated account inventory projects only exact validated fixture records and capabilities, checks deterministic ordering and recorded health at observation time, and validates confirmed change responses. Clock-regressed and revision-exhausted fixtures cannot be changed through the UI. Missing or incompatible inventory directs the user to Settings → Setup diagnostics and an explicit refresh; inspection does not initialize a database. Native interaction remains unverified.

A fixed 2048-byte native export compatibility bridge now accepts exact fixture preset fields and a draft identity/hash. The desktop contract validates recorded geometry, duration, text and cue lengths, fixture flags and independently recomputes the ordered compatibility blockers. No cover path can be passed. UI integration and native acceptance remain outstanding; no live platform requirements or publication permission are implied.

Loaded draft previews now include a configurable offline export compatibility panel. Choose aspect ratio, duration bounds, title/description/caption limits and optional cover requirement, then explicitly run the review. The six-check comparison table reflects the exact selected preset; editing or resetting fields clears the result. Cover inspection remains CLI-only and a required cover is a blocker in the desktop panel. Fixture limits are not live platform requirements; no native media probe, publication or export mutation. Native interaction remains unverified.

Draft creation and export inventory now have fixed bounded native commands and strict frontend projections. The creation flow binds the recorded export digest and simulated account revision/platform, checks canonical metadata SHA-256 using Web Crypto, and validates the exact returned immutable draft. Native runtime, Web Crypto availability and UI are not yet validated. No live publishing or new file access.

Publishing now includes an offline mock draft creation panel: select campaign, load a recorded export page and simulated account snapshot, select an exact export/ready fixture, enter reviewed title/description, prepare a read-only plan, and separately check and confirm saving the immutable local mock draft. Changing selections clears preparation. An unverified create result blocks further creation in that panel until explicit review/reset; inspect the separate draft inventory first. Navigation can discard the panel's transient state, not the stored draft; duplicate export/account pairs are rejected by the backend. A verified receipt can open a pinned draft preview. No automatic retry, scheduling, upload, account connection or publication. Native compilation, Web Crypto and interactions remain unverified.

Cycle 349: confirmed draft creation ownership and pending/uncertain/saved references now live at App scope, surviving navigation, campaign-page changes and status refresh while the app remains open. Recovery references omit metadata text and contain exact campaign/export/account/plan and metadata digests. Other workspaces show a notice with a return-to-Publishing action. Uncertain results require explicit review/reset; absence is not proof of failure. No automatic retry, no persistent journal across app restarts. Exact recorded-pair lookup and native validation remain outstanding.

Cycle 351: Publishing now exposes explicit read-only exact draft pair recovery after an uncertain create. It compares stored canonical metadata and provenance hashes with the prepared session reference. Matching/conflicting records can be inspected through a pinned draft preview; absent/unavailable results remain uncertain. Recovery is app-session scoped across workspace navigation, blocks simultaneous lookup/reset and does not convert a matching row into a verified creation receipt. Explicit acknowledgement is required to reset; no automatic retry, restart-durable journal or publication authority. Native interaction remains unverified.

Cycle 353: fixed 2048-byte native reservation communication and strict frontend contracts are staged. UTC date/time input is canonical and round-tripped; returned local time is compared against both the UTC instant and the named timezone, including DST repeated-hour offsets. The plan digest is independently verified using Web Crypto before explicit confirmation; the receipt must match the plan. Runtime timezone database disagreements fail closed, and native/Web Crypto compatibility is unverified. UI integration remains pending. No automatic execution, retry or live publication.

Cycle 354: the main Publishing draft preview now includes explicit offline calendar reservation preparation. Enter a UTC date/time, named calendar timezone and minimum spacing; review the exact prepared UTC/local time, account revision, daily count and plan hash before checking confirmation and saving one simulated slot. Calendar-pinned previews remain inspection-only. A global app-session receipt/uncertainty panel survives navigation and refresh and links to Schedule for manual review; no automatic retry and no restart-persistent journal. Native interaction remains unverified; no dispatch or live publishing.

Cycle 356: the application-level uncertain reservation panel now offers explicit exact historical slot lookup, comparing recorded draft/provenance hashes and time/timezone/spacing. Matching or conflicting records show their stored values; absent and unavailable remain uncertain. Lookup ownership survives workspace navigation, blocks overlapping lookups/reset and never converts a record into a verified receipt. Manual acknowledgement is required to reset. No automatic retry, restart-persistent journal, attempt inspection or live publication. Native interaction unverified.
