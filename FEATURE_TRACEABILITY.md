# Feature traceability — work-package index

Reviewed 2026-12-05; source baseline `3229b0f4ce0d4bb50fa1bcf6de4a97ee8fe63229`. The roadmap versions below are scope assignments, not releases or version promotions. This maps the **existing 55 packages and 220 checklist entries** in [INDEPENDENT_BACKLOG.md](INDEPENDENT_BACKLOG.md). It is not the missing original 379-entry registry (D006), and packages overlap. Do not calculate a product completion percentage from this table.

## Evidence scope

Latest reviewed Python matrix: [47572428626](https://github.com/larbob1/ClipLard/actions/runs/47572428626), all four jobs successful at commit b971aeb. Linux Python 3.13: 726 tests, 719 passed, seven native-media skips. The full suite includes the offline workflow integration and static desktop configuration guards. This is suite-level evidence, not an independently executed per-feature acceptance matrix. The links below are representative source anchors, not exhaustive file or test inventories. Package-specific historical notes and CI references remain in the original backlog; earlier failures and corrective work are retained.

- **Backend**: implementation and Python test evidence are described in backlog notes; scope may be partial, not a native validation.
- **Fixture / offline fixture**: synthetic or mocked paths, not actual inference, live platform activity, or official API compliance.
- **UI source**: TSX/Rust source exists; compilation and interactive native validation remain outstanding.
- **Static review / documentation**: evidence or configuration review, not runtime verification.
- Remaining requirements are summarized in the rightmost column; deferred register and [release gates](RELEASE_ACCEPTANCE.md) are authoritative for unresolved dependencies.

| ID | Work package | Primary roadmap scope | Representative source | Evidence scope | Outstanding boundary |
|---|---|---|---|---|---|
| W001 | Discovery folder management | 0.4.0 | [desktop_discovery.py](cliplard/desktop_discovery.py) | Backend + UI source | D002/D007 |
| W002 | Bounded discovery scans | 0.4.0 | [bounded_discovery.py](cliplard/bounded_discovery.py) | Backend + UI source | D002/D007 |
| W003 | Discovery queue UI | 0.7.0 | [desktop_discovery_jobs.py](cliplard/desktop_discovery_jobs.py) | Backend + UI source | D002/D007 |
| W004 | Discovery metadata imports | 0.5.0 | [metadata_workflow.py](cliplard/metadata_workflow.py) | Backend | D008; desktop import |
| W005 | Discovery provider contract | 0.5.0 | [provider_contracts.py](cliplard/provider_contracts.py) | Offline fixture | D008 |
| W006 | Source library quality | 0.6.0 | [source_quality.py](cliplard/source_quality.py) | Backend + UI source | D007; byte dedup scope |
| W007 | Permission lifecycle | 0.6.0 | [permission_lifecycle.py](cliplard/permission_lifecycle.py) | Backend | D007; desktop reports |
| W008 | Media inspection UI | 0.6.0 | [inspection_runs.py](cliplard/inspection_runs.py) | Backend + UI source | D012 |
| W009 | Long transcription design | 0.8.0 | [segmented_audio.py](cliplard/segmented_audio.py) | Fixture | D009/D013 |
| W010 | Durable transcription segments | 0.8.0 | [long_transcription.py](cliplard/long_transcription.py) | Backend | D013 |
| W011 | Local model configuration | 0.8.0 | [local_models.py](cliplard/local_models.py) | Backend + UI source | D009/D007 |
| W012 | Transcription caching | 0.8.0 | [transcription_cache.py](cliplard/transcription_cache.py) | Backend | D009/D013 |
| W013 | Transcription quality | 0.8.0 | [transcript_quality.py](cliplard/transcript_quality.py) | Backend | D009; desktop report |
| W014 | Local LLM adapter | 0.9.0 | [local_llm.py](cliplard/local_llm.py) | Offline fixture | D014 |
| W015 | Semantic highlight scoring | 0.9.0 | [semantic_ranking.py](cliplard/semantic_ranking.py) | Fixture | D014; production consumer |
| W016 | Highlight context quality | 0.9.0 | [highlight_context.py](cliplard/highlight_context.py) | Fixture | Real-media quality; integration |
| W017 | Highlight diversity | 0.13.0 | [highlight_diversity.py](cliplard/highlight_diversity.py) | Fixture | Production policy integration |
| W018 | Speaker and scene analysis | 0.11.0 | [speaker_scene.py](cliplard/speaker_scene.py) | Fixture | D015 |
| W019 | Advanced crop tracking | 0.11.0 | [crop_tracking.py](cliplard/crop_tracking.py) | Fixture | D011/D015; render integration |
| W020 | Dynamic crop safety | 0.11.0 | [crop_plans.py](cliplard/crop_plans.py) | Backend | D010/D011; native validation |
| W021 | Automatic crop planning | 0.11.0 | [crop_generation.py](cliplard/crop_generation.py) | Backend | D016; native worker |
| W022 | Layout options | 0.12.0 | [render_profiles.py](cliplard/render_profiles.py) | Backend/fixture | D010; native layouts |
| W023 | Timeline editor foundation | 0.15.0 | [timeline_editor.py](cliplard/timeline_editor.py) | Backend | D017 |
| W024 | Preview and thumbnails | 0.15.0 | [thumbnail_preview.py](cliplard/thumbnail_preview.py) | Backend/fixture | D018 |
| W025 | Clip library improvements | 0.15.0 | [library_details.py](cliplard/library_details.py) | Backend | D007/D017 |
| W026 | Caption editor | 0.12.0 | [caption_editor.py](cliplard/caption_editor.py) | Backend | D019 |
| W027 | Animated captions | 0.12.0 | [caption_styles.py](cliplard/caption_styles.py) | Backend/fixture | D019; native libass |
| W028 | Branding and templates | 0.12.0 | [branding.py](cliplard/branding.py) | Backend/fixture | D020 |
| W029 | Audio processing | 0.12.0 | [audio_analysis.py](cliplard/audio_analysis.py) | Backend/fixture | D021 |
| W030 | Render robustness | 0.10.0 | [media_tools.py](cliplard/media_tools.py) | Backend | D022 |
| W031 | Render quality control | 0.15.0 | [render_quality.py](cliplard/render_quality.py) | Backend/fixture | D023 |
| W032 | Resource settings UI | 0.14.0 | [desktop_resources.py](cliplard/desktop_resources.py) | Backend + UI source | D007/D024 |
| W033 | Hardware scheduling | 0.14.0 | [resources.py](cliplard/resources.py) | Backend + UI source | D024 |
| W034 | Continuous scheduler foundation | 0.23.0 | [scheduler.py](cliplard/scheduler.py) | Backend | D025 |
| W035 | Scheduler configuration | 0.21.0 | [scheduler_config.py](cliplard/scheduler_config.py) | Backend | D025; OS timezone/runtime |
| W036 | Workflow settings desktop | 0.23.0 | [desktop_workflows.py](cliplard/desktop_workflows.py) | Backend + UI source | D007/D025 |
| W037 | Persistent activity diagnostics | 0.1.0 | [activity.py](cliplard/activity.py) | Backend + UI source | D007/D029 |
| W038 | Account capability groundwork | 0.17.0 | [mock_accounts.py](cliplard/mock_accounts.py) | Offline fixture + UI source | D005/D007 |
| W039 | Publishing draft infrastructure | 0.18.0 | [publication_drafts.py](cliplard/publication_drafts.py) | Offline fixture + UI source | D005/D007 |
| W040 | Publication scheduling mocks | 0.21.0 | [mock_publication_schedule.py](cliplard/mock_publication_schedule.py) | Offline fixture | D005; GUI calendar |
| W041 | Publication reconciliation mocks | 0.21.0 | [mock_publication_attempts.py](cliplard/mock_publication_attempts.py) | Offline fixture | D005; GUI reconciliation |
| W042 | Platform adapter contracts | 0.20.0 | [offline_adapters.py](cliplard/offline_adapters.py) | Offline fixture | D005/D008; 0.18/0.19/0.20 |
| W043 | Platform export presets | 0.16.0 | [export_presets.py](cliplard/export_presets.py) | Offline fixture | D005; persistent editor |
| W044 | Metadata authoring | 0.16.0 | [metadata_editor.py](cliplard/metadata_editor.py) | Backend/fixture | Draft binding; desktop editor |
| W045 | Translation and subtitles | 0.16.0 | [translation.py](cliplard/translation.py) | Offline fixture | Real translation; desktop editor |
| W046 | Analytics foundation | 0.22.0 | [synthetic_analytics.py](cliplard/synthetic_analytics.py) | Offline fixture | D005; real metrics |
| W047 | Analytics dashboard | 0.22.0 | [analytics_dashboard.py](cliplard/analytics_dashboard.py) | Offline fixture + UI source | D005/D007 |
| W048 | Bounded learning | 0.22.0 | [learning_preferences.py](cliplard/learning_preferences.py) | Offline fixture | D026 |
| W049 | Cost reporting | 0.22.0 | [campaign_cost.py](cliplard/campaign_cost.py) | Backend/fixture | D027 |
| W050 | Backup and recovery UI | 0.2.0 | [backup_execution.py](cliplard/backup_execution.py) | Backend + UI source | D028 |
| W051 | Security hardening | 0.24.0 | [desktop_validation.py](cliplard/desktop_validation.py) | Backend + UI source | D029 |
| W052 | Database maintenance | 0.24.0 | [database_health.py](cliplard/database_health.py) | Backend | D030 |
| W053 | Accessibility and usability | 0.24.0 | [ACCESSIBILITY_CHECKLIST.md](apps/desktop/ACCESSIBILITY_CHECKLIST.md) | UI source only | D031 |
| W054 | Release preparation | 0.24.0 | [RELEASE_ACCEPTANCE.md](RELEASE_ACCEPTANCE.md) | Backend/fixture + static review | D032; G04–G14 |
| W055 | Feature traceability and cleanup | 1.0.0 | [FEATURE_TRACEABILITY.md](FEATURE_TRACEABILITY.md) | Documentation in progress | D006; remaining W055 |

## Preservation and next review

Every original W001.1–W055.4 checklist identifier remains in the backlog. Cross-cutting assignments use one primary milestone to avoid double counting; associated milestones still retain their acceptance gates. Roadmap 0.3.0, 0.19.0 and other baseline scopes can have earlier work outside the 55-package queue. A mapping row does not prove every original requirement is implemented or validated.

Next: compare actual checklist requirements with source/test anchors and the latest evidence, then group overlaps by shared acceptance dependency without deleting identifiers or historical notes. Track independent follow-up work separately. D006 remains unresolved until the original inventory is available; do not fabricate missing entries.

See [WORK_PACKAGE_EVIDENCE.md](WORK_PACKAGE_EVIDENCE.md) for the reconciled package-level test anchors and evidence boundaries. Historical notes remain unchanged.

See [ACCEPTANCE_GROUPS.md](ACCEPTANCE_GROUPS.md) for the consolidated acceptance groups and [FOLLOW_UP_BACKLOG.md](FOLLOW_UP_BACKLOG.md) for separately identified independent follow-ups. Original checklist scope is preserved.

Cycle 138: all 55 source rows and relative anchors verified against the live repository tree; 220 original checklist IDs preserved. See [FOLLOW_UP_EVIDENCE.md](FOLLOW_UP_EVIDENCE.md) for the later follow-up checkpoint. D006 remains open.

## Cycle 344 — current offline desktop checkpoint

Reviewed baseline `0ace2ee4bfea46682d138e090f8e869aab015298` (2026-12-06). Recounted 55 unique W package rows, 55 evidence rows and 220 unique original checklist IDs. Latest full Python matrix [47623897310](https://github.com/larbob1/ClipLard/actions/runs/47623897310) at `92f9b0f` passed all four Linux/Windows jobs; Linux 3.13 reported 1156 discovered, 1134 passed, 22 skipped. Desktop offline validation [47624105215](https://github.com/larbob1/ClipLard/actions/runs/47624105215) passed at the reviewed baseline. There are 68 fixed native command declarations and 68 frontend invocation sites. These are suite-level and source-level facts, not native acceptance. Historical rows above remain intact.

| Scope | Current source evidence | Remaining independent gap |
|---|---|---|
| Scope W007 | [PermissionEditor](apps/desktop/src/PermissionEditor.tsx) shows warning and impact summaries | Broader related worker/record coverage; native acceptance |
| W023/W026/W028/W031 | [ClipReviewPanel](apps/desktop/src/ClipReviewPanel.tsx) exposes revision-bound and export quality review | Full editing, persistence and native output validation |
| Scope W038 | [MockAccountsPanel](apps/desktop/src/MockAccountsPanel.tsx) and [mockAccountContract](apps/desktop/src/mockAccountContract.ts) expose validated simulated accounts | Native interaction; real accounts remain separately gated |
| Scope W039 | [MockDraftPanel](apps/desktop/src/MockDraftPanel.tsx) and [desktop_draft_inventory](cliplard/desktop_draft_inventory.py) expose paginated read-only preview | Explicit mock draft creation in desktop; current creation is CLI-only |
| W040/W041 | [ScheduleReviewPanel](apps/desktop/src/ScheduleReviewPanel.tsx) exposes read-only calendar/attempt summaries and pinned draft previews | Explicit offline reservation form and detail inspection; no automatic retries |
| Scope W043 | [ExportCompatibilityPanel](apps/desktop/src/ExportCompatibilityPanel.tsx) exposes configurable read-only fixture checks | Persistent presets, native acceptance and separately confirmed cover inspection |
| W044/W045 | [DraftCompatibilityPanel](apps/desktop/src/DraftCompatibilityPanel.tsx) exposes approved metadata and subtitle reference checks | Desktop metadata/subtitle authoring and review, not automatic revision consumption |

Next independent work is the R001–R006 queue in [NEXT_ENGINEERING_QUEUE.md](NEXT_ENGINEERING_QUEUE.md). This is a selective review of current source gaps, not a full per-feature acceptance audit or a new count of original features. D001–D032 are not waived; D006 remains open. **NOT RELEASE READY.**

## Cycle 385 — R001–R006 source evidence refresh

Baseline `d437bb11df2b31ae1ffe15d1ae73519d93d6c79e`. Recounted **55 unique W packages, 55 traceability rows, 220 unique checklist IDs**. Existing checkboxes and historical evidence remain unchanged; unchecked does not mean unimplemented, checked does not waive native gates. The missing original 379-entry inventory remains D006.

| Follow-up | Representative current source | Remaining boundary |
|---|---|---|
| R001 / W038–W039 | [DraftCreatePanel](apps/desktop/src/DraftCreatePanel.tsx), [desktop_draft_create](cliplard/desktop_draft_create.py), [desktop_draft_recovery](cliplard/desktop_draft_recovery.py) | Native acceptance and restart-durable session recovery; mock only |
| R002 / W040–W041 | [ReservationPanel](apps/desktop/src/ReservationPanel.tsx), [RecordedAttemptPanel](apps/desktop/src/RecordedAttemptPanel.tsx), [desktop_slot_recovery](cliplard/desktop_slot_recovery.py) | Native timezone/interaction, restart durability; no live dispatch |
| R003 / W044 | [MetadataEditorPanel](apps/desktop/src/MetadataEditorPanel.tsx), [desktop_metadata_editor](cliplard/desktop_metadata_editor.py) | Native acceptance; no automatic draft replacement |
| R004 / W045 | [SubtitleEditorPanel](apps/desktop/src/SubtitleEditorPanel.tsx), [desktop_subtitle_editor](cliplard/desktop_subtitle_editor.py) | Native acceptance, sidecar export UI, cross-language golden parity |
| R005 / W013 | [TranscriptQualityPanel](apps/desktop/src/TranscriptQualityPanel.tsx), [desktop_transcript_quality](cliplard/desktop_transcript_quality.py), [desktop_transcript_inventory](cliplard/desktop_transcript_inventory.py) | Recorded timing only; no speech accuracy or actual inference validation |
| R006 / W004 | [MetadataImportPanel](apps/desktop/src/MetadataImportPanel.tsx), [desktop_metadata_import](cliplard/desktop_metadata_import.py), [desktop_metadata_import_recovery](cliplard/desktop_metadata_import_recovery.py) | Native picker/acceptance, restart durability, persistent metadata browse surface |

Cycle 383 full Python matrix passed; cycle 384 desktop contracts passed and both Linux Python jobs passed. Windows cycle 384 still running at review. See [NEXT_ENGINEERING_QUEUE.md](NEXT_ENGINEERING_QUEUE.md) for R007–R013. No original scope deleted; no global completion percentage or release readiness claimed.
