# Desktop security and release boundaries

Reviewed 2026-12-05, development schema 39. Source review only; no native build, exploit testing, dependency resolution or vulnerability scan has been performed.

## Trust and permissions

- Tauri main-window capability declares no plugin permissions. There is no generic shell, filesystem or HTTP plugin. Registered custom commands remain privileged native entry points and must be reviewed independently of plugin permissions.
- The launcher uses a user-configured absolute trusted Python executable, isolated interpreter mode, fixed command names and bounded stdin/stdout. It does not invoke a shell. The process inherits the launch environment and OS account privileges; do not configure an untrusted interpreter, package or environment.
- Production CSP restricts origins and object loading; development CSP allows local development tooling. Native enforcement, navigation restrictions, process-tree timeout handling, and WebView origin/command authorization need native verification.
- Nine JSON request handlers reject duplicate keys, nonfinite values, invalid Unicode and excessive depth/size. Individual handlers enforce fields, campaign scope, optimistic revisions and confirmation as applicable. These are not a substitute for a trusted UI or OS permissions.
- Path checks are lexical only. Mapped drives, mounts, symlink/reparse resolution and concurrent path replacement remain risks. Use trusted local directories. Backup/restore execution is CLI-only and never automatically activates a restored database.
- The stderr event stream and activity export use fixed codes and bounded numeric fields. CLI parser errors do not echo invalid values. Successful application data responses may intentionally contain private records such as paths, campaign text or transcript excerpts; do not treat them as anonymized logs. Explicit legacy CLI arguments may remain visible in process listings/history. Native campaign edits now use stdin.
- No live account credentials or production publishing integrations are implemented. Fixture account states and analytics are not evidence of real authorization.

## Dependency and build review

Python runtime declares no third-party packages; the build requires setuptools >=68. Optional native tools/models need separate provenance and license review. Frontend manifest specifies React 19, React DOM 19, Tauri API/CLI 2, TypeScript ~5.8.3 and Vite 6.4 ranges. Rust specifies Tauri/Tauri-build 2 and serde_json 1. These are manifest ranges, not verified installed versions or an SBOM.

Before distribution: generate and review dependency lockfiles on trusted build systems; record exact transitive versions and licenses; run supported dependency audits and remediate findings; verify action pins, packaging, signing policy, capability/CSP behavior, and reproducible build provenance. Do not claim a clean vulnerability scan without evidence. License selection and external integration eligibility remain owner decisions. No new permissions or network services are authorized by this review.

Cycle 136: added `backend_cost_report`, a fixed read-only local command with bounded stdin JSON, campaign/interval/mode validation and existing-schema SQLite access. No plugin permissions or remote origins added. Native enforcement and typecheck remain unverified.

Cycle 137: `backend_maintenance_review` fixed health/plan/retention modes, bounded stdin, no arbitrary SQL or mutation. No additional plugin permissions or network origins; native enforcement not verified.

Cycle 142: audited 35 fixed IPC routes and nine native stdin caps. Cost, maintenance and backup previews bypass migrating storage and persistent diagnostic writes; legacy desktop read views may initialize/migrate the database or log activity. Read-only preview scope is not a blanket guarantee for all reads. Native subprocess tree termination, concurrent request limits, WebView origin enforcement and OS filesystem races remain unverified. No new command or permission added.

Cycle 143: fixed `backend_schedule_review` read-only 512-byte stdin route, existing-schema DB only, fixed modes, bounded calendar pages and aggregate day counts. No dispatch/retry/recovery or plugin permissions. Native enforcement unverified.

Cycle 144: fixed `backend_clip_review` 2048-byte stdin route with three existing-schema review modes, exact identifiers/revisions and bounded summaries. Local source and optional selected output bytes may be read; no media decode, task creation, edit, recovery or publication. No new plugin permissions; native enforcement unverified.
