# Consolidated acceptance groups

Checkpoint 2026-12-05; baseline `461ae5b34be61782e889b9878f66db8758729e8a`. This groups the existing 55 work packages and 220 original checklist identifiers for shared planning and acceptance work. **No original requirement is deleted, merged into an indistinguishable requirement, marked passed, or renumbered.** Original detailed wording, historical evidence and open scope remain in [INDEPENDENT_BACKLOG.md](INDEPENDENT_BACKLOG.md). Groups are neither new features nor a completion count.

## Primary groups

Every W001–W055 package belongs to exactly one primary group; all four checklist IDs inherit that assignment. Cross-cutting references below are intentionally non-additive.

| Group | Shared scope | Original package IDs | Original checklist count | Deferred links | Release gates | Consolidation boundary |
|---|---|---|---:|---|---|---|
| A01 | Discovery and source review | W001, W002, W003, W004, W005, W006 | 24 | D002/D007/D008 | G05/G11 | Shared pagination, bounded scans/imports, stale-state guards and metadata-only discovery; provider-specific live integration remains distinct. |
| A02 | Permission and inspection | W007, W008 | 8 | D012/D029 | G03/G11 | Evidence, revocation and inspection are separate from publication authorization; native probe and interrupted-work recovery remain gated. |
| A03 | Transcription and model provenance | W009, W010, W011, W012, W013 | 20 | D009/D013 | G07 | Reuse verified identity, coverage, timing and cache permission checks; actual inference and downstream integration remain separate. |
| A04 | Highlight selection and scoring | W014, W015, W016, W017 | 16 | D014/D026 | G07 | Share grounded segment evidence and deterministic evaluation; context, diversity and semantic ranking have distinct quality gates. |
| A05 | Tracking, crop and layout | W018, W019, W020, W021, W022 | 20 | D010/D011/D015/D016 | G07/G08 | Consolidate detector/plan provenance, shot-boundary fixtures and layout checks; no claim of real speaker association. |
| A06 | Editing, preview and media export | W023, W024, W025, W026, W027, W028, W029, W030, W031 | 36 | D017–D023 | G08/G09 | Reuse exact approved revisions, safe staging, verified export lineage and quality diagnostics; timeline/caption/branding and decoder acceptance remain distinct. |
| A07 | Resource admission and orchestration | W032, W033, W034, W035, W036 | 20 | D024/D025 | G05/G09 | Shared resource decisions, scheduling state and recovery; queue-only scheduling is not worker dispatch or continuous service. |
| A08 | Diagnostics, persistence and desktop safety | W037, W050, W051, W052, W053 | 20 | D028–D031 | G03/G04/G05/G10 | Shared strict IPC, sanitized reports, backup/retention review and accessibility evidence; no automated deletion, permission expansion or native security claim. |
| A09 | Offline publishing lifecycle | W038, W039, W040, W041, W042, W043, W044, W045 | 32 | D005/D008 | G11/G12 | Share draft provenance, explicit fixture account, idempotent attempts and metadata/subtitle review; real platforms remain independent external gates. |
| A10 | Synthetic analytics and cost | W046, W047, W048, W049 | 16 | D026/D027 | G09/G12 | Shared coverage, bounded reporting and synthetic calibration; measured energy, real metrics and production learning are distinct. |
| A11 | Release and traceability | W054, W055 | 8 | D001/D002/D004/D006/D032 | G01–G14 | Reuse CI evidence and release gate documents; missing original inventory, native build and distribution decisions remain unresolved. |

Total: 11 groups, 55 distinct packages, 220 original checklist entries.

## Cross-cutting acceptance reuse

These are overlap clusters, not equivalent requirements. References are examples of related checks, not permission to remove any test or requirement.

| Shared acceptance work | Related original requirements | Consolidation rule |
|---|---|---|
| Read-only diagnostics and privacy | W006.3–4, W008.4, W012.4, W037.1–4, W049.3–4, W051.3, W052.1/3/4 | One shared privacy/bounds checklist; retain individual query and integrity semantics. |
| Revision/permission fencing | W001.3–4, W003.3, W007.1–4, W012.2, W020.1–2, W021.3, W023.4, W025.2–3, W026.3–4, W039.2, W044.3, W045.4, W048.4 | Reuse stale-write and revoked-input tests; never substitute local permission for publication authorization. |
| Resource budgets and lifecycle | W002.1–2, W008.2, W010.2, W021.2/4, W030.1–4, W032.2–3, W033.1–4, W034.3–4, W035.3 | Shared stopped-worker, interruption and admission fixture design; distinguish OS process cleanup from DB recovery. |
| Native desktop interaction | W001–W003, W008.3, W011.4, W032, W036, W037.3, W038.4, W039.4, W047.1–2, W050, W051, W053, W054.2 | One Windows/Linux build and IPC/accessibility run plan; test every actual control separately. |
| Offline model and media evaluation | W009.4, W013.3, W014.3–4, W015.4, W017.1, W018.1/4, W019.4, W022.3–4, W024.2, W027.4, W028.4, W029.4, W030.4, W031.1 | Reuse generated fixtures and provenance; actual inference/encoding/quality thresholds each need their own validation. |
| Calendar and retry semantics | W034.1–4, W035.1–4, W040.1–4, W041.1–4 | Shared timezone/clock/restart edge cases; local processing and mock publication are distinct queues. |
| Evidence and release | W054.1–4, W055.1–4 | Keep one scoped evidence ledger; source traceability, runtime validation and release approval are separate. |

## Acceptance rules

A shared test may provide evidence to multiple requirements only when its observed assertions support each one. Preserve separate backend, fixture, native, provider and release scope. A pass at one layer never closes another. If work changes an interface, re-run affected tests; no test suppression to get a green matrix. For detailed package evidence see [WORK_PACKAGE_EVIDENCE.md](WORK_PACKAGE_EVIDENCE.md); for external gates see [RELEASE_ACCEPTANCE.md](RELEASE_ACCEPTANCE.md). D006 remains open until the original 379-entry inventory is provided.

The next independent implementation queue is [FOLLOW_UP_BACKLOG.md](FOLLOW_UP_BACKLOG.md). It is a new planning queue, separate from the original 55-package baseline and not a reconstruction of the missing 379 entries.

After F001–F015, see [NEXT_ENGINEERING_QUEUE.md](NEXT_ENGINEERING_QUEUE.md) for independent implementation tasks. No original grouping or acceptance boundary changed.
