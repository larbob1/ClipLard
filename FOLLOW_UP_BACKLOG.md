# Independent follow-up backlog

Prepared 2026-12-05 from current source review and known open scope. These 15 **new follow-up packages** use F identifiers to avoid altering W001–W055 or claiming to recover the original 379-feature list. Each is a planned work unit, not a unique product feature. Inspect live repository and existing tests first, correct regressions before new work, skip owner/external blockers and preserve authorization/permission fences. No native installs, release, live account connections, data deletion or expansion of permissions is authorized by this queue.

| ID | Priority | Traceable existing scope | Task | Acceptance boundary |
|---|---|---|---|---|
| F001 | P0 | W049/W030, D027/D022 | Isolate worker timing failures | Make optional monotonic telemetry fail closed to unknown duration without changing task success, failure or export journal; test clock exceptions before/after work and no stranded slots; preserve BaseException interruption. |
| F002 | P0 | W052, D030 | Correct database schema inventory | Use literal SQLite internal-name prefix matching, test unexpected similarly named objects, document schema-name-only scope; no repair/migration/delete. |
| F003 | P0 | W051/W054, D029/D032 | Desktop source consistency audit | Review TSX imports, JSX wrappers, useId/ref wiring and static IPC inventory; add focused source guards where useful; native compile remains separately blocked. |
| F004 | P1 | W053, D031 | Finish inline focus source coverage | Folder editor/detail/scan and remaining asynchronous confirmation paths; no keyboard trap, no focus theft; document native acceptance. |
| F005 | P1 | W007/W008, D012 | Read-only permissions and inspection UX | Scoped permission expiry/revocation impact previews, sanitized aggregate reporting, explicitly distinguish native probe execution and reconciliation. |
| F006 | P1 | W010/W011/W012, D009/D013 | Long transcription launch readiness | Build read-only plan/config/asset identity validation and resource estimates with fixtures; no model load or production inference or simulated transcript promotion. |
| F007 | P1 | W023/W025, D017 | Timeline revision render preflight | Validate exact approved source, immutable edit revision, bounded trim and crop geometry; design pinned render request and fail closed until execution contract reviewed. |
| F008 | P1 | W026/W028, D019/D020 | Caption and branding revision compatibility | Read-only revision-bound composition preview, stale asset and permission rejection; no arbitrary ASS or unverified logo usage. |
| F009 | P1 | W031/W025, D023 | Export QC and lineage summaries | Read-only scope-bound recorded QC/lineage and missing/changed indicators; actual native decoding and publication policy separately gated. |
| F010 | P1 | W034/W035/W036, D025 | Scheduler state and policy diagnostics | Read-only readiness, deterministic window and queue ownership reporting; no background loop, automatic worker launch or reservation clearing. |
| F011 | P1 | W039/W044/W045, D005 | Metadata revision draft preview | Exact approved metadata and translation provenance, stale source rejection and offline-only compatibility review; no live account or actual posting. |
| F012 | P2 | W040/W041, D005 | Offline calendar and attempt review | Read-only schedule and synthetic reconciliation summaries with pending/ambiguous state visibility; never infer remote outcomes. |
| F013 | P2 | W049/W047, D027 | Campaign cost report usability | Read-only scoped bounded report views; synthetic scenario assumptions and unknown device attribution explicit; no real energy/revenue claim. |
| F014 | P2 | W050/W052, D028/D030 | Maintenance review integration | Expose bounded read-only health/retention summaries, no deletion/repair/activation; separate review of native paths and confirmed backup execution. |
| F015 | P2 | W054/W055, D006/D032 | Evidence and independent backlog drift guards | Test/check ID preservation, source anchors and documented release status; never infer product completeness or fabricate missing original inventory. |

## Execution order

F001 and F002 are concrete source risks observed at the baseline: `media_tasks.execute_task` calls injected monotonic timing after admission and in completion/failure handling; `database_health.report` uses SQL LIKE with an unescaped underscore. These are review findings, not reproduced failures; reproduce using focused tests before correction. F003 is a source audit, not a frontend compilation claim. P1/P2 tasks remain subject to current implementation and dependency review; split or reorder if necessary. If a native step or owner decision is required, record it in DEFERRED.md and continue the next independent task.

Acceptance: each implementation cycle records commit, test evidence, skipped or unavailable runtime validation and remaining scope. No backlog item is complete solely because code exists. D001/D005/D006/D032 and the other deferred items remain open.

## Implementation evidence

Cycle 123 (F001): optional monotonic sampling catches ordinary exceptions and invalid readings as unknown, preserves BaseException interruption and durable recovery, and leaves actual task/journal errors unchanged. Four regression methods cover six transcription clock/outcome cases, start/end interruption, committed synthetic export and encoder-failure review. Existing known-duration test retained. Source defect identified; pre-fix reproduction not executed separately. CI pending; no native inference/encoding.

Cycle 124 (F002): reproduced LIKE underscore wildcard defect in a disposable in-memory SQLite database: two valid similarly named user tables excluded by historical predicate, both retained by literal-prefix GLOB. Corrected read-only schema inventory to case-normalized literal sqlite_ prefix exclusion; added regression test covering two tables, a view, genuine SQLite autoindexes, privacy, byte preservation and historical predicate. Inventory checks names/types only, not full definitions. No schema or repair changes. CI pending.
F001 CI 47573405480 at cycle 124: tests (ubuntu-latest, 3.13): success; tests (ubuntu-latest, 3.12): success; tests (windows-latest, 3.13): in_progress; tests (windows-latest, 3.12): success.

Cycle 125 (F003): source audit of recent JSX/form/focus changes and direct named backend imports across desktop panels; 100 backend exports inventoried, no missing backend imports found. Added Python local-module named import guard and offline TypeScript compiler-API syntax/local-import checker using existing dependency; no new dependencies. Sandbox has tsc 5.8.3 but cannot resolve github.com to obtain complete checkout; parser not run against repository, no typecheck/native build claimed. F001 4/4 CI; F002 status recorded below.
F002 CI 47573576598: tests (ubuntu-latest, 3.12): success; tests (windows-latest, 3.12): success; tests (windows-latest, 3.13): success; tests (ubuntu-latest, 3.13): success.

Cycle 126 (F004): added named discovery folder detail/register/edit/scan focus regions with nested return targets, form confirmation guidance, persistent scan busy/history status, and scope-generation fencing for delayed detail/history responses. Campaign navigation clears stale editors/reviews and fences delayed edit fetches; media library audit/inspection panels gain focus restoration, mutually exclusive source review actions and stale-preview/detail fencing. No backend, permissions, native dialog removal or confirmation bypass. Frontend compiler and native interaction checks remain pending.
F003 CI 47573838451: tests (windows-latest, 3.13): in_progress; tests (ubuntu-latest, 3.12): success; tests (windows-latest, 3.12): success; tests (ubuntu-latest, 3.13): success.

Cycle 127 (F005): reused permission lifecycle aggregates inside existing read snapshot for desktop permission detail, 30-day campaign warnings and source-scoped related record counts, fixed-state inspection totals across pages, strict frontend response validation and read-only UI explanations. Two regression methods cover scope, no file fingerprint/probe or mutation, and history pagination. Existing IPC names/permissions and schema unchanged. Counts omit other worker types/downstream records and do not authorize processing or publication. CI pending; frontend/native validation outstanding.
F003 static Python guards passed all four CI jobs (47573838451); F004 source-only native validation remains outstanding.
