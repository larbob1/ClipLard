# Follow-up evidence ledger

Reviewed baseline: `f9413e2f92201e560c99746549f6620cf4759495`, [run 47576731350](https://github.com/larbob1/ClipLard/actions/runs/47576731350), [Linux 3.13 job 145851642408](https://github.com/larbob1/ClipLard/actions/runs/47576731350/job/145851642408). Log reports 768 tests, 761 passed, seven native-media skips. Matrix observation: tests (ubuntu-latest, 3.13): success; tests (windows-latest, 3.13): success; tests (windows-latest, 3.12): success; tests (ubuntu-latest, 3.12): success. Evidence belongs to that baseline, not to this documentation/test commit.

Each row identifies one representative observed test or source anchor, not full feature acceptance. Native UI source, fixture execution and backend checks are distinct. All remaining deferred boundaries stay open.

| ID | Representative source | Observed test or evidence | Remaining boundary |
|---|---|---|---|
| F001 | [worker_runtime.py](cliplard/worker_runtime.py) | test_optional_clock_failure_preserves_transcription_outcome — passed | Native workloads and device attribution |
| F002 | [database_health.py](cliplard/database_health.py) | test_literal_internal_prefix_keeps_similarly_named_objects — passed | Schema definitions and historical database recovery |
| F003 | [check-source.mjs](apps/desktop/scripts/check-source.mjs) | test_local_typescript_named_import_inventory — passed | Full compiler/typecheck and native build |
| F004 | [DiscoveryFolders.tsx](apps/desktop/src/DiscoveryFolders.tsx) | Source only; no native focus test observed | Native keyboard, assistive technology and asynchronous interaction |
| F005 | [permission_lifecycle.py](cliplard/permission_lifecycle.py) | test_desktop_review_summary_is_scoped_and_read_only — passed | Native inspection and UI |
| F006 | [long_readiness.py](cliplard/long_readiness.py) | test_plan_and_verified_assets_without_runtime_or_mutation — passed | Actual inference and durable production integration |
| F007 | [timeline_preflight.py](cliplard/timeline_preflight.py) | test_preflight_binds_trim_and_profile_without_rendering — passed | Exact edited timeline rendering |
| F008 | [composition_preflight.py](cliplard/composition_preflight.py) | test_composition_rebases_whole_cues_without_export — passed | Native caption/branding compositing |
| F009 | [export_review.py](cliplard/export_review.py) | test_lineage_review_is_read_only_and_distinguishes_hash_from_qc — passed | Native decode and persistent QC |
| F010 | [scheduler_readiness.py](cliplard/scheduler_readiness.py) | test_readiness_matches_rotation_and_window_without_dispatch — passed | Continuous scheduler, real process and hardware checks |
| F011 | [draft_review.py](cliplard/draft_review.py) | test_draft_review_preserves_immutable_draft_and_separate_hashtags — passed | Live integration and translated metadata |
| F012 | [calendar_review.py](cliplard/calendar_review.py) | test_calendar_review_due_reconciliation_and_terminal — passed | Native UI and external eligibility |
| F013 | [desktop_cost.py](cliplard/desktop_cost.py) | test_desktop_cost_report_read_only_scenario_and_saved — passed | Native IPC/UI, real power attribution |
| F014 | [desktop_maintenance.py](cliplard/desktop_maintenance.py) | test_desktop_maintenance_modes_preserve_database — passed | Native IPC/UI and representative performance measurement |
| F015 | [test_evidence_inventory.py](tests/test_evidence_inventory.py) | Documentation/static guard implemented; CI pending | Original 379-entry inventory, current release acceptance |

13 representative tests were individually observed passing in the named Linux log. F004 is source-only and F015 is newly implemented; no claim of 15 fully accepted packages. The previous 55-package and 220-checklist evidence is retained in [WORK_PACKAGE_EVIDENCE.md](WORK_PACKAGE_EVIDENCE.md). The original 379-entry registry is unavailable. No product-completion percentage or release promotion is justified.

Cycle 139 (F015 corrective): CI 47576993807 Linux 3.13 reported 773 tests, one failure, seven native-media skips. Release gate row regex incorrectly expected bare IDs, while actual first cells include IDs and titles. Corrected anchored matcher to require the existing titled row format, preserving exact unique G01–G14 coverage and the development-only decision. Direct source inspection confirmed previous matcher found zero rows, new matcher found all 14 in order; D001–D032 references and release/inventory text present. No production code or release status changes. Corrective Python CI pending; N001 remains next.

F015 corrective CI 47577156725: tests (windows-latest, 3.12): in_progress; tests (windows-latest, 3.13): success; tests (ubuntu-latest, 3.12): success; tests (ubuntu-latest, 3.13): success.
