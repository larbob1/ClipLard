"""Static desktop development configuration guards, not a native build test."""
import json
from pathlib import Path
import re
import shutil
import subprocess
import tempfile
import tomllib
import unittest

from cliplard import __version__

ROOT=Path(__file__).resolve().parents[1]
DESKTOP=ROOT/"apps"/"desktop"
NATIVE=DESKTOP/"src-tauri"
EXPECTED_HANDLERS=frozenset(["backend_status","backend_campaign_state","backend_campaign_detail","backend_campaign_save","backend_tasks","backend_queue_inspection","backend_long_run_history","backend_attempt_evidence","backend_execution_observations","backend_long_highlight_review","backend_long_proposal_preflight","backend_long_clip_lineage","backend_advisory_lineage_history","backend_advisory_lineage_save","backend_advisory_lineage_lookup","backend_advisory_caption_compatibility","backend_advisory_draft_prepare","backend_advisory_draft_save","backend_advisory_draft_history","backend_advisory_draft_lookup","backend_advisory_draft_replay","backend_advisory_caption_page","backend_advisory_caption_correction_preview","backend_advisory_caption_revision_prepare","backend_advisory_caption_revision_save","backend_advisory_caption_revision_history","backend_advisory_caption_revision_lookup","backend_advisory_caption_revision_replay","backend_advisory_caption_removal_preview","backend_advisory_caption_removal_confirmed","backend_advisory_caption_removal_receipt","backend_advisory_conversion_review","backend_task_control","backend_library","backend_library_preview","backend_library_review","backend_library_verify","backend_permission_detail","backend_permission_check","backend_permission_change","backend_discovery_folders","backend_discovery_detail","backend_discovery_save","backend_discovery_history","backend_discovery_scan","backend_discovery_jobs","backend_discovery_cancel","backend_source_audit","backend_inspection_history","backend_models_list","backend_resources","backend_resources_save","backend_workflows","backend_workflow_save","backend_activity","backend_mock_accounts","backend_mock_account_change","backend_draft_inventory","backend_draft_review","backend_export_inventory","backend_draft_create","backend_slot_reservation","backend_slot_recovery","backend_attempt_detail","backend_metadata_editor","backend_journal_recovery","backend_metadata_recovery","backend_subtitle_editor","backend_translation_recovery","backend_subtitle_sidecar","backend_subtitle_export","backend_subtitle_recovery","backend_learning_inventory","backend_learning_proposal","backend_learning_change","backend_learning_recovery","backend_transcript_quality","backend_transcript_inventory","backend_metadata_import","backend_metadata_import_recovery","backend_metadata_library","backend_branding_inventory","backend_branding_editor","backend_branding_recovery","backend_timeline_editor","backend_timeline_recovery","backend_caption_editor","backend_caption_recovery","backend_draft_recovery","backend_export_compatibility","backend_mock_draft_preview","backend_analytics","backend_cost_report","backend_maintenance_review","backend_schedule_review","backend_clip_review","backend_backup_preview","backend_setup_diagnostics"])


def read_json(path):
    return json.loads(path.read_text(encoding="utf-8"))


def read_toml(path):
    return tomllib.loads(path.read_text(encoding="utf-8"))


def directives(value):
    result={}
    for raw in value.split(";"):
        words=raw.split()
        if not words:
            continue
        if words[0] in result:
            raise ValueError("Duplicate CSP directive")
        result[words[0]]=set(words[1:])
    return result


class DesktopBuildContractTests(unittest.TestCase):
    def test_development_versions_aligned(self):
        python=read_toml(ROOT/"pyproject.toml")
        frontend=read_json(DESKTOP/"package.json")
        native=read_toml(NATIVE/"Cargo.toml")
        config=read_json(NATIVE/"tauri.conf.json")
        self.assertEqual(python["project"]["version"],__version__)
        self.assertRegex(__version__,r"^\d+\.\d+\.\d+\.dev\d+$")
        base=__version__.split(".dev",1)[0]
        self.assertEqual(frontend["version"],base)
        self.assertEqual(native["package"]["version"],base)
        self.assertEqual(config["version"],base)
        self.assertIs(frontend["private"],True)
        self.assertIs(config["bundle"]["active"],False)

    def test_local_development_build_and_strict_typecheck(self):
        frontend=read_json(DESKTOP/"package.json")
        config=read_json(NATIVE/"tauri.conf.json")
        compiler=read_json(DESKTOP/"tsconfig.json")["compilerOptions"]
        self.assertEqual(frontend["scripts"]["dev"],"vite --host 127.0.0.1 --port 1420 --strictPort")
        self.assertEqual(frontend["scripts"]["build"],"tsc --noEmit && vite build")
        self.assertEqual(config["build"],{
            "beforeDevCommand":"npm run dev","devUrl":"http://127.0.0.1:1420",
            "beforeBuildCommand":"npm run build","frontendDist":"../dist"})
        self.assertIs(compiler["strict"],True)
        self.assertIs(compiler["noEmit"],True)
        self.assertEqual(compiler["jsx"],"react-jsx")

    def test_capability_inventory_is_reviewed(self):
        files=list((NATIVE/"capabilities").iterdir())
        self.assertEqual([p.name for p in files],["main.json"])
        cap=read_json(files[0])
        self.assertEqual(cap["identifier"],"main")
        self.assertEqual(cap["windows"],["main"])
        self.assertEqual(cap["permissions"],[])
        self.assertNotIn("remote",cap)
        config=read_json(NATIVE/"tauri.conf.json")
        self.assertEqual([w["label"] for w in config["app"]["windows"]],["main"])
        native=read_toml(NATIVE/"Cargo.toml")
        self.assertEqual(set(native["dependencies"]),{"tauri","serde_json"})
        self.assertEqual(set(native["build-dependencies"]),{"tauri-build"})
        self.assertEqual(native["dependencies"]["tauri"]["features"],[])
        self.assertEqual(native["build-dependencies"]["tauri-build"]["features"],[])

    def test_production_policy_remains_restrictive(self):
        config=read_json(NATIVE/"tauri.conf.json")
        security=config["app"]["security"]
        self.assertEqual(directives(security["csp"]),{
            "default-src":{"'self'"},"script-src":{"'self'"},"style-src":{"'self'"},
            "img-src":{"'self'","data:"},"object-src":{"'none'"},"base-uri":{"'none'"},
            "connect-src":{"'self'","ipc:","http://ipc.localhost"}})
        dev=directives(security["devCsp"])
        self.assertEqual(dev["connect-src"],{"'self'","ipc:","http://ipc.localhost","ws://127.0.0.1:1420"})
        self.assertEqual(dev["object-src"],{"'none'"})

    def test_fixed_ipc_names_match_frontend(self):
        rust=(NATIVE/"src"/"main.rs").read_text(encoding="utf-8")
        frontend=(DESKTOP/"src"/"backend.ts").read_text(encoding="utf-8")
        matches=re.findall(r"generate_handler!\[([^\]]+)\]",rust)
        self.assertEqual(len(matches),1)
        registered=[name.strip() for name in matches[0].split(",") if name.strip()]
        commands=re.findall(r"#\[tauri::command\]\s*async fn (\w+)\(",rust)
        invokes=re.findall(r'invoke<unknown>\("([^"]+)"',frontend)
        for values in (registered,commands,invokes):
            self.assertEqual(len(values),len(set(values)))
            self.assertEqual(set(values),EXPECTED_HANDLERS)
        self.assertIn('command.args(["-I", "-m", "cliplard", "--data-dir"]).arg(data_dir).args(args)',rust)

    def test_clip_reference_lookup_reuses_fixed_route(self):
        rust=(NATIVE/"src"/"main.rs").read_text(encoding="utf-8")
        handler=rust.split("async fn backend_clip_review(",1)[1].split("#[tauri::command]",1)[0]
        self.assertIn('Some("timeline"|"composition"|"export"|"references")',handler)
        self.assertIn('Some("references")&&!obj["options"].as_object().is_some_and(|v|v.is_empty())',handler)
        self.assertIn('run_backend_input(&["desktop-clip-review"],Some(bytes))',handler)
        frontend=(DESKTOP/"src"/"backend.ts").read_text(encoding="utf-8")
        self.assertEqual(frontend.count('invoke<unknown>("backend_clip_review"'),1)

    def test_desktop_launcher_requires_operator_selected_data_directory(self):
        rust=(NATIVE/"src"/"main.rs").read_text(encoding="utf-8")
        helper=rust.split("fn configured_data_dir()",1)[1].split("// Private launcher",1)[0]
        launcher=rust.split("fn run_backend_input(",1)[1].split("#[tauri::command]",1)[0]
        self.assertIn('std::env::var_os("CLIPLARD_DESKTOP_DATA_DIR")',helper)
        self.assertIn("!path.is_absolute()",helper)
        self.assertIn("symlink_metadata(&path)",helper)
        self.assertIn("info.file_type().is_symlink()",helper)
        self.assertIn("path.canonicalize()",helper)
        self.assertIn("resolved.parent().is_none()",helper)
        self.assertIn("let data_dir = configured_data_dir()?;",launcher)
        self.assertLess(launcher.index("configured_data_dir()?"),launcher.index("command.spawn()"))
        self.assertNotIn("unwrap_or",helper)
        frontend=(DESKTOP/"src"/"backend.ts").read_text(encoding="utf-8")
        self.assertNotIn("CLIPLARD_DESKTOP_DATA_DIR",frontend)

    def test_cli_explicit_desktop_data_directory_leaves_default_uncreated(self):
        from contextlib import redirect_stdout,redirect_stderr
        from io import StringIO
        from unittest.mock import patch
        from cliplard.__main__ import main
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve()
            default=root/"normal"
            isolated=root/"fixture data"
            isolated.mkdir()
            with patch("cliplard.__main__.default_data_dir",return_value=default),redirect_stdout(StringIO()) as out,redirect_stderr(StringIO()):
                self.assertEqual(main(["--data-dir",str(isolated),"desktop-status","--page","0"]),0)
            result=json.loads(out.getvalue())
            self.assertEqual(result["schema_version"],2)
            self.assertEqual(result["campaign_count"],0)
            self.assertFalse(result["publishing_enabled"])
            self.assertTrue((isolated/"cliplard.sqlite3").is_file())
            self.assertFalse(default.exists())

    def test_python_ci_remains_read_only_and_offline_regression(self):
        # Narrow source check; not a YAML parser or action provenance audit.
        workflow=(ROOT/".github"/"workflows"/"python-tests.yml").read_text(encoding="utf-8")
        self.assertIn("permissions:\n  contents: read",workflow)
        self.assertIn("persist-credentials: false",workflow)
        self.assertIn("python -m unittest discover -s tests -v",workflow)
        self.assertIn("ubuntu-latest, windows-latest",workflow)
        self.assertIn('"3.12", "3.13"',workflow)
        self.assertNotIn("contents: write",workflow)

    def test_local_typescript_named_import_inventory(self):
        # Narrow static guard for the flat, direct named-import convention.
        # The TypeScript compiler parser and actual typecheck remain separate.
        source=DESKTOP/"src"
        modules={p.stem:p for p in source.iterdir() if p.suffix in (".ts",".tsx")}
        self.assertIn("backend",modules)
        self.assertIn("App",modules)
        import_pattern=r'import\s+(?:type\s+)?\{([^}]+)\}\s+from\s+["\x27]\./([^"\x27]+)["\x27]'
        export_pattern=r'\bexport\s+(?:async\s+)?(?:const|function|type|interface|class|enum)\s+(\w+)'
        checked=0
        for path in modules.values():
            text=path.read_text(encoding="utf-8")
            for names,target in re.findall(import_pattern,text):
                with self.subTest(source=path.name,target=target):
                    self.assertIn(target,modules)
                    if target not in modules:
                        continue
                    exports=set(re.findall(export_pattern,modules[target].read_text(encoding="utf-8")))
                    for item in names.split(","):
                        name=re.sub(r"^type\s+","",item.strip()).split(" as ")[0]
                        if name:
                            self.assertIn(name,exports)
                            checked+=1
        self.assertGreater(checked,0)

    def test_source_check_uses_existing_local_compiler(self):
        frontend=read_json(DESKTOP/"package.json")
        self.assertEqual(frontend["scripts"]["check:source"],"node scripts/check-source.mjs")
        script=(DESKTOP/"scripts"/"check-source.mjs").read_text(encoding="utf-8")
        self.assertIn('import ts from "./typescript-loader.mjs"',script)
        self.assertIn("ts.createSourceFile",script)
        self.assertIn("source.parseDiagnostics",script)

    def test_backend_typecheck_is_explicitly_source_only(self):
        frontend=read_json(DESKTOP/"package.json")
        self.assertEqual(frontend["scripts"]["check:backend-types"],"node scripts/check-backend-types.mjs")
        script=(DESKTOP/"scripts"/"check-backend-types.mjs").read_text(encoding="utf-8")
        self.assertIn("ts.getPreEmitDiagnostics",script)
        self.assertIn("virtual_ipc_declaration:true",script)
        self.assertIn("real_tauri_types_checked:false",script)
        self.assertIn("native_build_performed:false",script)

    def test_cost_contract_source_wired(self):
        frontend=read_json(DESKTOP/"package.json")
        self.assertEqual(frontend["scripts"]["test:cost-contract"],"node scripts/test-cost-contract.mjs")
        backend=(DESKTOP/"src"/"backend.ts").read_text(encoding="utf-8")
        self.assertIn("validInspectionCoverage(i,endUtc-startUtc)",backend)
        self.assertIn("costEstimateMatches(i.covered_wall_seconds",backend)
        self.assertTrue((DESKTOP/"src"/"costContract.ts").is_file())
        self.assertTrue((DESKTOP/"scripts"/"test-cost-contract.mjs").is_file())

    def test_review_contract_source_wired(self):
        frontend=read_json(DESKTOP/"package.json")
        self.assertEqual(frontend["scripts"]["test:review-contract"],"node scripts/test-review-contract.mjs")
        backend=(DESKTOP/"src"/"backend.ts").read_text(encoding="utf-8")
        self.assertIn("!validPermissionRecord(v)",backend)
        self.assertIn("!validDiagnosticState(r,mode)",backend)
        self.assertTrue((DESKTOP/"src"/"reviewContract.ts").is_file())
        self.assertTrue((DESKTOP/"scripts"/"test-review-contract.mjs").is_file())

    def test_fixed_native_command_routing_and_json_caps(self):
        # Static inventory, not a native security test.
        rust=(NATIVE/"src"/"main.rs").read_text(encoding="utf-8")
        cli=(ROOT/"cliplard"/"__main__.py").read_text(encoding="utf-8")
        expected={"backend_status":"desktop-status","backend_campaign_state":"desktop-campaign-state","backend_campaign_detail":"desktop-campaign-detail","backend_campaign_save":"desktop-campaign-save","backend_tasks":"desktop-tasks","backend_queue_inspection":"queue-inspection","backend_long_run_history":"long-transcription-list","backend_attempt_evidence":"long-transcription-evidence-page","backend_execution_observations":"long-transcription-observations","backend_long_highlight_review":"long-transcription-highlights","backend_long_proposal_preflight":"long-transcription-proposal-preflight","backend_long_clip_lineage":"long-transcription-clip-lineage","backend_advisory_lineage_history":"long-transcription-lineage-history","backend_advisory_lineage_save":"long-transcription-lineage-save","backend_advisory_lineage_lookup":"long-transcription-lineage-lookup","backend_advisory_caption_compatibility":"long-transcription-caption-compatibility","backend_advisory_draft_prepare":"long-transcription-draft-prepare","backend_advisory_draft_save":"long-transcription-draft-save","backend_advisory_draft_history":"long-transcription-draft-history","backend_advisory_draft_lookup":"long-transcription-draft-lookup","backend_advisory_draft_replay":"long-transcription-draft-replay","backend_advisory_caption_page":"long-transcription-caption-page","backend_advisory_caption_correction_preview":"long-transcription-caption-correction-preview","backend_advisory_caption_revision_prepare":"long-transcription-caption-revision-prepare","backend_advisory_caption_revision_save":"long-transcription-caption-revision-save","backend_advisory_caption_revision_history":"long-transcription-caption-revision-history","backend_advisory_caption_revision_lookup":"long-transcription-caption-revision-lookup","backend_advisory_caption_revision_replay":"long-transcription-caption-revision-replay","backend_advisory_caption_removal_preview":"long-transcription-caption-removal-preview","backend_advisory_caption_removal_confirmed":"long-transcription-caption-removal-confirmed","backend_advisory_caption_removal_receipt":"long-transcription-caption-removal-receipt","backend_advisory_conversion_review":"long-transcription-conversion-review","backend_task_control":"desktop-task-control","backend_library":"desktop-library","backend_library_preview":"desktop-library-preview","backend_library_review":"desktop-library-review","backend_library_verify":"desktop-library-verify","backend_permission_detail":"desktop-permission-detail","backend_permission_check":"desktop-permission-check","backend_permission_change":"desktop-permission-change","backend_discovery_folders":"desktop-discovery-folders","backend_discovery_detail":"desktop-discovery-detail","backend_discovery_save":"desktop-discovery-save","backend_discovery_history":"desktop-discovery-history","backend_discovery_scan":"desktop-discovery-scan","backend_discovery_jobs":"desktop-discovery-jobs","backend_discovery_cancel":"desktop-discovery-cancel","backend_source_audit":"desktop-library-audit","backend_inspection_history":"media-inspection-history","backend_models_list":"models-list","backend_resources":"desktop-resources","backend_resources_save":"desktop-resources-save","backend_workflows":"desktop-workflows","backend_workflow_save":"desktop-workflow-save","backend_activity":"activity-list","backend_mock_accounts":"mock-accounts","backend_mock_account_change":"mock-account-change","backend_draft_inventory":"desktop-draft-inventory","backend_draft_review":"desktop-draft-review","backend_export_inventory":"desktop-export-inventory","backend_draft_create":"desktop-draft-create","backend_slot_reservation":"desktop-slot-reservation","backend_slot_recovery":"desktop-slot-recovery","backend_attempt_detail":"desktop-attempt-detail","backend_metadata_editor":"desktop-metadata-editor","backend_metadata_recovery":"desktop-metadata-recovery","backend_journal_recovery":"desktop-journal-recovery","backend_subtitle_editor":"desktop-subtitle-editor","backend_translation_recovery":"desktop-translation-recovery","backend_subtitle_sidecar":"desktop-subtitle-sidecar","backend_subtitle_export":"desktop-subtitle-export","backend_subtitle_recovery":"desktop-subtitle-recovery","backend_learning_inventory":"desktop-learning-inventory","backend_learning_proposal":"desktop-learning-proposal","backend_learning_change":"desktop-learning-change","backend_learning_recovery":"desktop-learning-recovery","backend_transcript_quality":"desktop-transcript-quality","backend_transcript_inventory":"desktop-transcript-inventory","backend_metadata_import":"desktop-metadata-import","backend_metadata_import_recovery":"desktop-metadata-import-recovery","backend_metadata_library":"desktop-metadata-library","backend_branding_inventory":"desktop-branding-inventory","backend_branding_editor":"desktop-branding-editor","backend_branding_recovery":"desktop-branding-recovery","backend_timeline_editor":"desktop-timeline-editor","backend_timeline_recovery":"desktop-timeline-recovery","backend_caption_editor":"desktop-caption-editor","backend_caption_recovery":"desktop-caption-recovery","backend_draft_recovery":"desktop-draft-recovery","backend_export_compatibility":"desktop-export-compatibility","backend_mock_draft_preview":"mock-draft-preview","backend_analytics":"synthetic-dashboard","backend_cost_report":"desktop-cost-report","backend_maintenance_review":"desktop-maintenance-review","backend_schedule_review":"desktop-schedule-review","backend_clip_review":"desktop-clip-review","backend_backup_preview":"desktop-backup-preview","backend_setup_diagnostics":"setup-diagnostics"}
        limits={"backend_advisory_caption_revision_prepare":16384,"backend_advisory_caption_revision_save":16384,"backend_advisory_caption_correction_preview":16384,"backend_advisory_draft_save":4096,"backend_campaign_save":8192,"backend_permission_change":16384,"backend_discovery_save":16384,"backend_resources_save":4096,"backend_workflow_save":8192,"backend_mock_account_change":2048,"backend_draft_inventory":512,"backend_draft_review":2048,"backend_export_inventory":512,"backend_draft_create":16384,"backend_slot_reservation":2048,"backend_slot_recovery":2048,"backend_attempt_detail":2048,"backend_metadata_editor":16384,"backend_metadata_recovery":1024,"backend_journal_recovery":1024,"backend_subtitle_editor":32768,"backend_translation_recovery":1024,"backend_subtitle_sidecar":2048,"backend_subtitle_export":2048,"backend_subtitle_recovery":2048,"backend_learning_inventory":512,"backend_learning_proposal":1024,"backend_learning_change":2048,"backend_learning_recovery":2048,"backend_transcript_quality":512,"backend_transcript_inventory":512,"backend_metadata_import":16384,"backend_metadata_import_recovery":16384,"backend_metadata_library":8192,"backend_branding_inventory":512,"backend_branding_editor":2048,"backend_branding_recovery":1024,"backend_timeline_editor":16384,"backend_timeline_recovery":1024,"backend_caption_editor":32768,"backend_caption_recovery":1024,"backend_draft_recovery":1024,"backend_export_compatibility":2048,"backend_cost_report":2048,"backend_maintenance_review":512,"backend_schedule_review":512,"backend_clip_review":2048,"backend_backup_preview":16384}
        actual={}
        for block in rust.split("#[tauri::command]")[1:]:
            handler=re.search(r"async fn (\w+)",block).group(1)
            direct=re.findall(r'run_backend(?:_input)?\(&\["([^"]+)"',block)
            indirect=re.findall(r'vec!\["([^"]+)"',block)
            commands=direct+indirect
            self.assertEqual(len(commands),1,handler)
            actual[handler]=commands[0]
            if commands[0] in ("desktop-permission-detail","desktop-permission-check"):
                self.assertIn('for action in ("desktop-permission-detail","desktop-permission-check"):',cli)
            else:
                self.assertIn('add_parser("'+commands[0]+'"',cli)
            cap=re.findall(r"bytes\.len\(\)\s*>\s*(\d+)",block)
            self.assertEqual(cap,[str(limits[handler])] if handler in limits else [],handler)
        self.assertEqual(actual,expected)
        self.assertEqual(set(actual),EXPECTED_HANDLERS)
        self.assertIn("stdout.take(65537)",rust)
        self.assertIn("Duration::from_secs(10)",rust)
        self.assertIn("read_bounded_json(sys.stdin.buffer,desktop_maintenance.MAX_INPUT)",cli)
        self.assertIn("read_bounded_json(sys.stdin.buffer,desktop_cost.MAX_INPUT)",cli)
        self.assertIn("read_bounded_json(sys.stdin.buffer,desktop_backup.MAX_INPUT)",cli)
        self.assertIn("read_bounded_json(sys.stdin.buffer,desktop_schedule.MAX_INPUT)",cli)
        self.assertIn("read_bounded_json(sys.stdin.buffer,desktop_clip_review.MAX_INPUT)",cli)
        self.assertIn("read_bounded_json(sys.stdin.buffer,desktop_draft_inventory.MAX_INPUT)",cli)
        self.assertIn("read_bounded_json(sys.stdin.buffer,desktop_draft_review.MAX_INPUT)",cli)
        self.assertIn("read_bounded_json(sys.stdin.buffer,desktop_export_compatibility.MAX_INPUT)",cli)
        self.assertIn("read_bounded_json(sys.stdin.buffer,desktop_export_inventory.MAX_INPUT)",cli)
        self.assertIn("read_bounded_json(sys.stdin.buffer,desktop_draft_create.MAX_INPUT)",cli)
        self.assertIn("read_bounded_json(sys.stdin.buffer,desktop_draft_recovery.MAX_INPUT)",cli)
        self.assertIn("read_bounded_json(sys.stdin.buffer,desktop_slot_reservation.MAX_INPUT)",cli)
        self.assertIn("read_bounded_json(sys.stdin.buffer,desktop_slot_recovery.MAX_INPUT)",cli)
        self.assertIn("read_bounded_json(sys.stdin.buffer,desktop_attempt_detail.MAX_INPUT)",cli)
        self.assertIn("read_bounded_json(sys.stdin.buffer,desktop_metadata_editor.MAX_INPUT)",cli)
        self.assertIn("read_bounded_json(sys.stdin.buffer,desktop_subtitle_editor.MAX_INPUT)",cli)
        self.assertIn("read_bounded_json(sys.stdin.buffer,desktop_transcript_quality.MAX_INPUT)",cli)
        self.assertIn("read_bounded_json(sys.stdin.buffer,desktop_transcript_inventory.MAX_INPUT)",cli)
        self.assertIn("read_bounded_json(sys.stdin.buffer,desktop_metadata_import.MAX_INPUT)",cli)
        self.assertIn("read_bounded_json(sys.stdin.buffer,desktop_metadata_import_recovery.MAX_INPUT)",cli)
        self.assertIn("read_bounded_json(sys.stdin.buffer,desktop_metadata_library.MAX_INPUT)",cli)
        self.assertIn("read_bounded_json(sys.stdin.buffer,desktop_timeline_editor.MAX_INPUT)",cli)
        self.assertIn("read_bounded_json(sys.stdin.buffer,desktop_timeline_recovery.MAX_INPUT)",cli)
        self.assertIn("read_bounded_json(sys.stdin.buffer,desktop_caption_editor.MAX_INPUT)",cli)
        self.assertIn("read_bounded_json(sys.stdin.buffer,desktop_caption_recovery.MAX_INPUT)",cli)

    def test_explicit_editor_focus_navigation_is_scoped(self):
        app=(DESKTOP/"src"/"App.tsx").read_text(encoding="utf-8")
        self.assertIn("pendingFocus.current=null;",app)
        self.assertIn("if(!intent||intent.section!==active)return;",app)
        self.assertIn("},[active,focusRequest]);",app)
        self.assertIn('requestWorkspaceFocus("Clips","caption")',app)
        self.assertIn('requestWorkspaceFocus("Clips","timeline")',app)
        self.assertIn('navigate("Publishing","metadata")',app)
        self.assertIn('navigate("Publishing","subtitle")',app)
        for panel,heading in (("CaptionEditorPanel","caption"),("TimelineEditorPanel","timeline"),
                ("MetadataEditorPanel","metadata"),("SubtitleEditorPanel","subtitle")):
            source=(DESKTOP/"src"/(panel+".tsx")).read_text(encoding="utf-8")
            self.assertIn('<h2 id="'+heading+'-editor-heading" tabIndex={-1} ref={editorHeading}>',source)

    def test_inventory_actions_and_draft_reset_keep_persistent_focus(self):
        specs=(
            ("DraftCreatePanel","loadExports","focus.fallback.current?.focus();","setBusy("),
            ("DraftCreatePanel","loadAccounts","focus.fallback.current?.focus();","setBusy("),
            ("MockDraftPanel","browse","heading.current?.focus();","setBrowsing("),
            ("MockDraftPanel","check","heading.current?.focus();","setBusy("),
            ("MetadataLibraryPanel","loadInventory","inventoryHeading.current?.focus();","setBusy("),
            ("MetadataLibraryPanel","previewRetention","retentionHeading.current?.focus();","setBusy("),
        )
        for panel,operation,focus,busy in specs:
            with self.subTest(panel=panel,operation=operation):
                source=(DESKTOP/"src"/(panel+".tsx")).read_text(encoding="utf-8")
                block=source.split("async function "+operation+"(",1)[1].split("\n  }",1)[0]
                self.assertLess(block.index("lock.current=true;"),block.index(focus))
                self.assertLess(block.index(focus),block.index(busy))
                self.assertLess(block.index(focus),block.index("await "))
        draft=(DESKTOP/"src"/"DraftCreatePanel.tsx").read_text(encoding="utf-8")
        reset=draft.split("function startAgain(",1)[1].split("\n  }",1)[0]
        self.assertLess(reset.index("if(lock.current||!creation.reset(reviewed))return;"),reset.index("focus.fallback.current?.focus();"))
        self.assertLess(reset.index("focus.fallback.current?.focus();"),reset.index("resetInputs();"))
        mock=(DESKTOP/"src"/"MockDraftPanel.tsx").read_text(encoding="utf-8")
        self.assertIn("<h2 ref={heading} tabIndex={-1}>",mock)
        library=(DESKTOP/"src"/"MetadataLibraryPanel.tsx").read_text(encoding="utf-8")
        self.assertIn("<h2 ref={inventoryHeading} tabIndex={-1}>",library)
        self.assertIn('<h3 ref={retentionHeading} tabIndex={-1} className="inline-review-focus">',library)

    def test_session_summary_is_mounted_and_uses_only_fixed_session_states(self):
        app=(DESKTOP/"src"/"App.tsx").read_text(encoding="utf-8")
        marker='<p className="muted" role="status" aria-atomic="true" aria-label="Local write sessions">{sessionSummary({'
        self.assertEqual(app.count(marker),1)
        block=app.split(marker,1)[1].split("})}</p>",1)[0]
        self.assertEqual(block.count(".state.state"),10)
        for name,controller in (("draft","draftCreation"),("reservation","reservation"),("metadata","metadataWrite"),("subtitle","subtitleWrite"),("subtitleExport","subtitleExport"),("timeline","timelineWrite"),("caption","captionWrite"),("branding","brandingWrite"),("learning","learningWrite"),("metadataImport","metadataImport")):
            self.assertIn(name+":"+controller+".state.state,",block)
        self.assertNotIn(".reference",block)
        self.assertLess(app.index(marker),app.index('{active!=="Publishing"&&draftCreation.state.state'))
        self.assertIn('"test-session-summary.mjs"',(DESKTOP/"scripts"/"check-offline.mjs").read_text(encoding="utf-8"))

    def test_session_dismissal_restores_workspace_focus_only_after_success(self):
        app=(DESKTOP/"src"/"App.tsx").read_text(encoding="utf-8")
        self.assertIn("function restoreWorkspaceFocus(){pageHeading.current?.focus();}",app)
        self.assertEqual(app.count("onDismissed={restoreWorkspaceFocus}"),9)
        panels=(
            ("ReservationPanel","ReservationSessionPanel",1),
            ("MetadataEditorPanel","MetadataWriteSessionPanel",1),
            ("SubtitleEditorPanel","SubtitleWriteSessionPanel",1),
            ("SubtitleEditorPanel","SubtitleExportSessionPanel",2),
            ("LearningInventoryPanel","LearningWriteSessionPanel",2),
            ("BrandingEditorPanel","BrandingWriteSessionPanel",2),
            ("CaptionEditorPanel","CaptionWriteSessionPanel",2),
            ("TimelineEditorPanel","TimelineWriteSessionPanel",2),
            ("MetadataImportPanel","MetadataImportSessionPanel",2),
        )
        for file,panel,count in panels:
            with self.subTest(panel=panel):
                source=(DESKTOP/"src"/(file+".tsx")).read_text(encoding="utf-8")
                block=source.split("export function "+panel+"(",1)[1].split("\nexport function ",1)[0]
                self.assertIn("onDismissed:()=>void",block)
                self.assertEqual(block.count("onDismissed();"),count)
                self.assertEqual(block.count("{setAck(false);onDismissed();}"),count)
                self.assertTrue(any("<"+panel+" " in line and "onDismissed={restoreWorkspaceFocus}" in line for line in app.splitlines()))
                self.assertEqual(block.count("if(controller.dismiss(")+block.count("if(controller.reset("),count)

    def test_async_editor_focus_precedes_busy_and_snapshot_removal(self):
        operations={
            "CaptionEditorPanel":("open","prepareRevision"),
            "TimelineEditorPanel":("open","prepareRevision"),
            "MetadataEditorPanel":("open","prepare","browse"),
            "SubtitleEditorPanel":("open","prepareRevision","prepareSidecar"),
        }
        for panel,names in operations.items():
            source=(DESKTOP/"src"/(panel+".tsx")).read_text(encoding="utf-8")
            self.assertIn("const editorHeading=useRef<HTMLHeadingElement>(null);",source)
            self.assertEqual(source.count("editorHeading.current?.focus()"),len(names))
            for name in names:
                with self.subTest(panel=panel,operation=name):
                    block=source.split("async function "+name+"(",1)[1].split("\n  }",1)[0]
                    self.assertIn("if(lock.current||blocked",block)
                    self.assertIn("lock.current=true;editorHeading.current?.focus();setBusy(true);",block)
                    self.assertLess(block.index("if(lock.current||blocked"),block.index("editorHeading.current?.focus()"))
                    self.assertLess(block.index("editorHeading.current?.focus()"),block.index("await "))
                    self.assertIn("lock.current=false;setBusy(false);",block)

    def test_confirmed_write_focus_uses_persistent_workspace_before_remount(self):
        app=(DESKTOP/"src"/"App.tsx").read_text(encoding="utf-8")
        self.assertEqual(app.count("onWriteStart={restoreWorkspaceFocus}"),7)
        for panel in ("CaptionEditorPanel","TimelineEditorPanel","MetadataEditorPanel",
                      "SubtitleEditorPanel","BrandingInventoryPanel","LearningInventoryPanel",
                      "MetadataImportPanel"):
            with self.subTest(app_panel=panel):
                tag=app.split("<"+panel+" ",1)[1].split("/>",1)[0]
                self.assertIn("onWriteStart={restoreWorkspaceFocus}",tag)
                self.assertIn(".state.state",tag)
        inventory=(DESKTOP/"src"/"BrandingInventoryPanel.tsx").read_text(encoding="utf-8")
        self.assertIn("onWriteStart={onWriteStart}",inventory)
        operations={
            "CaptionEditorPanel":("write",),
            "TimelineEditorPanel":("commit",),
            "MetadataEditorPanel":("write",),
            "SubtitleEditorPanel":("write","writeSidecar"),
            "BrandingEditorPanel":("submit",),
            "LearningInventoryPanel":("submitChange",),
            "MetadataImportPanel":("commit",),
        }
        for panel,names in operations.items():
            source=(DESKTOP/"src"/(panel+".tsx")).read_text(encoding="utf-8")
            self.assertIn("onWriteStart:()=>void",source)
            self.assertEqual(source.count("onWriteStart();"),len(names))
            for name in names:
                with self.subTest(panel=panel,operation=name):
                    block=source.split("async function "+name+"(",1)[1].split("\n  }",1)[0]
                    self.assertIn("lock.current=true;onWriteStart();",block)
                    self.assertLess(block.index("if(lock.current||blocked"),block.index("onWriteStart();"))
                    self.assertLess(block.index("onWriteStart();"),block.index("await "))
                    self.assertIn("lock.current=false;",block)

    def test_editor_row_removal_focus_and_status_are_stable(self):
        caption=(DESKTOP/"src"/"CaptionEditorPanel.tsx").read_text(encoding="utf-8")
        timeline=(DESKTOP/"src"/"TimelineEditorPanel.tsx").read_text(encoding="utf-8")
        self.assertIn('ref={cueHeading} tabIndex={-1} className="inline-review-focus"',caption)
        self.assertIn("cueHeading.current?.focus();edit(cues.filter",caption)
        self.assertIn('<p role="status">{cues.length}',caption)
        self.assertIn('ref={keyframeHeading} tabIndex={-1} className="inline-review-focus"',timeline)
        self.assertIn("keyframeHeading.current?.focus();edit({...decision,keyframes:decision.keyframes.filter",timeline)
        self.assertIn('aria-label={"View position for keyframe "+(i+1)}',timeline)
        self.assertIn('aria-label={"Remove keyframe "+(i+1)}',timeline)
        self.assertIn('<p role="status">{decision.keyframes.length}',timeline)
        self.assertNotIn('{!valid&&<p role="status">',timeline)
        self.assertNotIn('{!validCaptionCues(cues,selected.duration_ms)&&<p role="status">',caption)

    def test_legacy_paginated_response_scope_guards(self):
        backend=(DESKTOP/"src"/"backend.ts").read_text(encoding="utf-8")
        self.assertIn("matchesClampedPage(page,result.page,result.campaign_count,result.page_size)",backend)
        self.assertIn("densePageRows(value.campaigns)",backend)
        for name,collection in (("readTasks","tasks"),("readLibrary","items"),("readDiscoveryFolders","items"),
                ("readDiscoveryJobs","items"),("readSourceAudit","items"),("readInspectionHistory","items"),("readModels","items")):
            with self.subTest(route=name):
                block=backend.split("export async function "+name+"(",1)[1].split("\n}",1)[0]
                self.assertIn("matchesClampedPage(page,v.page,v.total,v.page_size)",block)
                self.assertIn("densePageRows(v."+collection+")",block)
        self.assertIn('filters.kind==="all"||t.kind===filters.kind',backend)
        self.assertIn('filters.state==="all"||t.state===filters.state',backend)
        self.assertEqual(backend.count('state==="all"||i.state===state'),2)
        runner=(DESKTOP/"scripts"/"check-offline.mjs").read_text(encoding="utf-8")
        self.assertIn('"test-legacy-page-contract.mjs"',runner)

    def test_shared_backend_input_delivery_and_route_caps(self):
        rust=(NATIVE/"src"/"main.rs").read_text(encoding="utf-8")
        launcher=rust.split("fn run_backend_input(",1)[1].split("#[cfg(test)]",1)[0]
        self.assertIn("data.is_empty() || data.len() > 32768",launcher)
        self.assertIn("let result = write_backend_input(stdin, &data);",launcher)
        self.assertIn("sender.send(result)",launcher)
        self.assertNotIn("let _ = stdin.write_all",launcher)
        self.assertLess(launcher.index("input_result.recv_timeout"),launcher.index("decode_backend_response(&bytes)"))
        self.assertIn("serde_json::from_slice(bytes)",launcher)
        self.assertLess(launcher.index("serde_json::from_slice(bytes)"),launcher.index("unique_response_keys(bytes)?"))
        self.assertIn("serde_json::from_slice(&bytes[start..i])",launcher)
        self.assertIn("if !keys.insert(key)",launcher)
        self.assertIn("scopes.last_mut().and_then(Option::as_mut)",launcher)
        self.assertIn("if !value.is_object()",launcher)
        self.assertIn("bytes.is_empty() || bytes.len() > 65536",launcher)
        self.assertIn("Backend input delivery incomplete; inspect before retrying.",launcher)
        self.assertEqual(launcher.count("Instant::now() + Duration::from_secs(10)"),1)
        stdin_routes=[]
        for block in rust.split("#[tauri::command]")[1:]:
            if "Some(bytes)" not in block:
                continue
            name=re.search(r"async fn (\w+)",block).group(1)
            caps=re.findall(r"bytes\.len\(\)\s*>\s*(\d+)",block)
            self.assertEqual(len(caps),1,name)
            self.assertLessEqual(int(caps[0]),32768,name)
            self.assertRegex(block,r'run_backend_input\(&\["[a-z0-9-]+"(?:,\s*(?:&[a-z0-9_]+|[a-z0-9_]+\.as_str\(\)|"--[a-z0-9-]+"))*\],\s*Some\(bytes\)\)')
            stdin_routes.append(name)
        self.assertEqual(len(stdin_routes),47)
        self.assertEqual(len(EXPECTED_HANDLERS)-len(stdin_routes),51)

    def test_historical_metadata_recovery_requires_owned_observation(self):
        hook=(DESKTOP/"src"/"useMetadataWriteSession.ts").read_text(encoding="utf-8")
        self.assertIn("await readMetadataRecovery(owner.reference)",hook)
        self.assertNotIn('reviewMetadataEditor({mode:"open"',hook)
        contract=(DESKTOP/"src"/"metadataAuthoringContract.ts").read_text(encoding="utf-8")
        self.assertIn('reviewed===true&&check.state==="observed"&&check.owner===state',contract)
        panel=(DESKTOP/"src"/"MetadataEditorPanel.tsx").read_text(encoding="utf-8")
        session=panel.split("export function MetadataWriteSessionPanel",1)[1]
        for marker in ('check.state==="observed"&&check.owner===state','check.state!=="observed"||check.owner!==state','check.result.target','check.result.head','check.result.approval_status'):
            self.assertIn(marker,session)

    def test_legacy_recovery_retains_exact_request_identity(self):
        for file,prefix in (("draftCreateContract","Draft"),("reservationContract","Slot")):
            with self.subTest(contract=file):
                source=(DESKTOP/"src"/(file+".ts")).read_text(encoding="utf-8")
                helper="matches"+prefix+"RecoveryReference"
                self.assertIn("return {reference:{...r},state:",source)
                self.assertIn(helper+"(current,result.reference)",source)
                self.assertIn(helper+"(current,check.result.reference)",source)
                self.assertIn("recoveryKeys.every(k=>expected[k]===reference[k])",source)

    def test_legacy_draft_and_reservation_reset_require_owned_observation(self):
        for contract,hook,fn in (("draftCreateContract","useDraftCreationSession","resetDraftSession"),
                                 ("reservationContract","useReservationSession","resetReservationSession")):
            with self.subTest(contract=contract):
                source=(DESKTOP/"src"/(contract+".ts")).read_text(encoding="utf-8")
                self.assertIn('reviewed===true&&check.state==="observed"&&check.owner===current',source)
                controller=(DESKTOP/"src"/(hook+".ts")).read_text(encoding="utf-8")
                self.assertIn(fn+"(current.current,recoveryCurrent.current,reviewed)",controller)
        draft=(DESKTOP/"src"/"DraftCreatePanel.tsx").read_text(encoding="utf-8")
        self.assertIn("recoveryBusy||!recovered||!recoveryAcknowledged",draft)
        reservation=(DESKTOP/"src"/"ReservationPanel.tsx").read_text(encoding="utf-8")
        self.assertIn('state.state==="uncertain"&&(!ack||!result)',reservation)

    def test_historical_translation_recovery_requires_owned_observation(self):
        hook=(DESKTOP/"src"/"useSubtitleWriteSession.ts").read_text(encoding="utf-8")
        self.assertIn("await readTranslationRecovery(owner.reference)",hook)
        self.assertNotIn('reviewSubtitleEditor({mode:"open"',hook)
        contract=(DESKTOP/"src"/"subtitleAuthoringContract.ts").read_text(encoding="utf-8")
        self.assertIn('reviewed===true&&check.state==="observed"&&check.owner===state',contract)
        panel=(DESKTOP/"src"/"SubtitleEditorPanel.tsx").read_text(encoding="utf-8")
        session=panel.split("export function SubtitleWriteSessionPanel",1)[1].split("export function SubtitleExportSessionPanel",1)[0]
        for marker in ('check.state==="observed"&&check.owner===state','check.state!=="observed"||check.owner!==state','check.result.target','check.result.head','check.result.approval_status','check.result.export_state'):
            self.assertIn(marker,session)

    def test_historical_translation_recovery_bridge_is_fixed_and_read_only(self):
        rust=(NATIVE/"src"/"main.rs").read_text(encoding="utf-8")
        route=rust.split("async fn backend_translation_recovery(",1)[1].split("#[tauri::command]",1)[0]
        for marker in ('obj.len()!=7','(1..=1000).contains(&v)','bytes.len()>1024',
                       'primary.bytes().all(|b|b.is_ascii_lowercase())',
                       'run_backend_input(&["desktop-translation-recovery"],Some(bytes))'):
            self.assertIn(marker,route)
        frontend=(DESKTOP/"src"/"backend.ts").read_text(encoding="utf-8")
        self.assertIn('parseTranslationRecovery(await invoke<unknown>("backend_translation_recovery",{payload:r}),r)',frontend)
        self.assertIn('"test-translation-recovery.mjs"',(DESKTOP/"scripts"/"check-offline.mjs").read_text(encoding="utf-8"))

    def test_journal_recovery_panel_is_app_owned_and_explicit(self):
        app=(DESKTOP/"src"/"App.tsx").read_text(encoding="utf-8")
        panel=(DESKTOP/"src"/"JournalRecoveryPanel.tsx").read_text(encoding="utf-8")
        self.assertEqual(app.count("<JournalRecoveryPanel controller={journalRecovery}/>"),1)
        self.assertLess(app.index("<JournalRecoveryPanel controller={journalRecovery}/>"),app.index('{active === "Dashboard" ?'))
        for marker in ("beginJournalAcknowledgement(current.current,owner,confirmed===owner)",
                       "settleJournalAcknowledgement(current.current,operation,result)",
                       "Refresh journal inventory","do not repeat the acknowledgement",
                       "this is not complete startup clearance or permission to retry",
                       "authoringJournalEvidenceRows(reviewed)", "expandedPairEvidenceRows(reviewed)", "journalEvidenceRows(reviewed)", "Recorded candidate/export states",
                       'else setNotice("Acknowledgement result unverified'):
            self.assertIn(marker,panel)
        self.assertNotIn("localStorage",panel)

    def test_supported_journal_inventory_gates_revision_writers(self):
        app=(DESKTOP/"src"/"App.tsx").read_text(encoding="utf-8")
        panel=(DESKTOP/"src"/"JournalRecoveryPanel.tsx").read_text(encoding="utf-8")
        self.assertIn("const journalRecovery=useJournalRecovery()",app)
        self.assertIn("useEffect(()=>{void inventory(false);},[])",panel)
        self.assertIn('active.current=owner;setWriting(true);update({state:"idle"})',panel)
        self.assertIn('update({state:"idle"});active.current=null;setWriting(false)',panel)
        self.assertEqual(panel.count("if(active.current!==null)return;"),3)
        for kind,name in (("metadata","Metadata"),("subtitle","Subtitle")):
            hook=(DESKTOP/"src"/f"use{name}WriteSession.ts").read_text(encoding="utf-8")
            editor=(DESKTOP/"src"/f"{name}EditorPanel.tsx").read_text(encoding="utf-8")
            self.assertIn(f"use{name}WriteSession(journalRecovery)",app)
            self.assertLess(hook.index(f'journal.claim("{kind}")'),hook.index("update(pending)"))
            self.assertIn("finally{journal.finish(claim);}",hook)
            self.assertIn("!request||!controller.writeAvailable",editor)
            self.assertIn("disabled={blocked||!save||!controller.writeAvailable}",editor)
            self.assertIn("disabled={blocked||!approval||!controller.writeAvailable}",editor)

    def test_fixed_desktop_revision_cli_routes_use_fresh_journal_admission(self):
        cli=(ROOT/"cliplard"/"__main__.py").read_text(encoding="utf-8")
        for kind in ("metadata","subtitle"):
            self.assertIn(f'print(json.dumps(desktop_write_admission.report(args.data_dir,"{kind}",raw)))',cli)
        self.assertNotIn("execute_admitted(",cli)

    def test_journal_recovery_bridge_is_bounded_and_fixed(self):
        rust=(DESKTOP/"src-tauri"/"src"/"main.rs").read_text(encoding="utf-8")
        frontend=(DESKTOP/"src"/"backend.ts").read_text(encoding="utf-8")
        cli=(ROOT/"cliplard"/"__main__.py").read_text(encoding="utf-8")
        route=rust.split("async fn backend_journal_recovery(",1)[1].split("#[tauri::command]",1)[0]
        for value in ('"inventory"=>obj.len()==1','"review"=>obj.len()==2&&kind',
                      '"acknowledge"=>obj.len()==6&&kind','bytes.len()>1024',
                      'run_backend_input(&["desktop-journal-recovery"],Some(bytes))'):
            self.assertIn(value,route)
        self.assertIn("read_bounded_json(sys.stdin.buffer,desktop_journal_recovery.MAX_INPUT)",cli)
        self.assertEqual(frontend.count('invoke<unknown>("backend_journal_recovery"'),1)
        self.assertIn('parseJournalInventory(await invokeJournalRecovery({mode:"inventory"}))',frontend)
        self.assertIn('parseJournalReview(await invokeJournalRecovery({mode:"review",kind}),kind,',frontend)
        self.assertIn('parseJournalReceipt(await invokeJournalRecovery(r),r)',frontend)

    def test_historical_metadata_recovery_bridge_is_fixed_and_read_only(self):
        rust=(NATIVE/"src"/"main.rs").read_text(encoding="utf-8")
        route=rust.split("async fn backend_metadata_recovery(",1)[1].split("#[tauri::command]",1)[0]
        for marker in ('obj.len()!=7','(1..=1000).contains(&v)','bytes.len()>1024',
                       'run_backend_input(&["desktop-metadata-recovery"],Some(bytes))'):
            self.assertIn(marker,route)
        frontend=(DESKTOP/"src"/"backend.ts").read_text(encoding="utf-8")
        self.assertIn('parseMetadataRecovery(await invoke<unknown>("backend_metadata_recovery",{payload:r}),r)',frontend)
        self.assertIn('"test-metadata-recovery.mjs"',(DESKTOP/"scripts"/"check-offline.mjs").read_text(encoding="utf-8"))

    def test_short_caption_ui_requires_app_owned_confirmed_write(self):
        app=(DESKTOP/"src"/"App.tsx").read_text(encoding="utf-8")
        panel=(DESKTOP/"src"/"CaptionEditorPanel.tsx").read_text(encoding="utf-8")
        hook=(DESKTOP/"src"/"useCaptionWriteSession.ts").read_text(encoding="utf-8")
        library=(DESKTOP/"src"/"MediaLibrary.tsx").read_text(encoding="utf-8")
        self.assertIn("const captionWrite=useCaptionWriteSession()",app)
        self.assertIn("<CaptionWriteSessionPanel",app)
        self.assertIn("controller={captionWrite} pinned={captionTarget}",app)
        self.assertIn('item.state==="approved"&&onCaption',library)
        self.assertIn("captionSaveRequest(selected,captionMode,cues,saveAck)",panel)
        self.assertIn("captionApprovalRequest(selected,captionMode,cues,approvalAck)",panel)
        self.assertIn("await controller.submit(r,selected)",panel)
        self.assertIn("update(pending)",hook)
        self.assertLess(hook.index("update(pending)"),hook.index("await reviewCaptionEdit(r)"))
        self.assertNotIn("invoke<",panel)
        self.assertNotIn("localStorage",panel)

    def test_subtitle_sidecar_preview_remains_read_only_and_revision_scoped(self):
        panel=(DESKTOP/"src"/"SubtitleEditorPanel.tsx").read_text(encoding="utf-8")
        for marker in ("subtitleSidecarSelection(selected,format)",
                       "visibleSubtitleSidecar(sidecar,selected,format,!blocked)",
                       "await prepareSubtitleSidecar(sidecarRequest)",
                       "matchesSubtitleSidecar(result,selected,format)",
                       "canonicalSubtitleSidecarPayload(preview)",
                       "function clear(){clearSidecar();",
                       "setSnapshot(null)",
                       "Prepare approved subtitle file (read only)"):
            self.assertIn(marker,panel)
        route=panel.split("async function prepareSidecar()",1)[1].split("return <section",1)[0]
        self.assertNotIn("controller.submit",route)
        self.assertNotIn("reviewSubtitleEditor",route)
        self.assertNotIn("dangerouslySetInnerHTML",panel)
        self.assertNotIn("createObjectURL",panel)

    def test_subtitle_export_ui_requires_app_owned_confirmed_write(self):
        app=(DESKTOP/"src"/"App.tsx").read_text(encoding="utf-8")
        panel=(DESKTOP/"src"/"SubtitleEditorPanel.tsx").read_text(encoding="utf-8")
        hook=(DESKTOP/"src"/"useSubtitleExportSession.ts").read_text(encoding="utf-8")
        self.assertIn("const subtitleExport=useSubtitleExportSession()",app)
        self.assertIn("<SubtitleExportSessionPanel",app)
        self.assertIn("exportController={subtitleExport}",app)
        self.assertIn("subtitleConfirmedExport(preview,selected,format,exportAck)",panel)
        self.assertIn("await exportController.submit(exportRequest,preview,selected)",panel)
        self.assertIn("subtitleManagedFilename(preview.selection,preview.plan.plan_sha256)",panel)
        self.assertLess(hook.index("update(pending)"),hook.index("await exportSubtitleSidecar(r,p)"))
        self.assertNotIn("localStorage",hook)
        self.assertNotIn("invoke<",panel)

    def test_learning_recovery_fixed_read_only_route(self):
        rust=(NATIVE/"src"/"main.rs").read_text(encoding="utf-8")
        route=rust.split("async fn backend_learning_recovery(",1)[1].split("#[tauri::command]",1)[0]
        for marker in ('obj.len()!=keys.len()','p.len()!=fields.len()','bytes.len()>2048',
                       'run_backend_input(&["desktop-learning-recovery"],Some(bytes))'):
            self.assertIn(marker,route)
        self.assertNotIn("desktop-learning-change",route)
        cli=(ROOT/"cliplard"/"__main__.py").read_text(encoding="utf-8")
        self.assertIn("read_bounded_json(sys.stdin.buffer,desktop_learning_recovery.MAX_INPUT)",cli)
        hook=(DESKTOP/"src"/"useLearningWriteSession.ts").read_text(encoding="utf-8")
        self.assertIn("await readLearningRecovery(owner.reference)",hook)
        self.assertIn("acknowledgeLearningRecovery(current.current,currentRecovery.current,ack)",hook)
        panel=(DESKTOP/"src"/"LearningInventoryPanel.tsx").read_text(encoding="utf-8")
        self.assertIn("void controller.inspect()",panel)
        self.assertIn("original write remains uncertain",panel)

    def test_learning_write_ui_requires_explicit_app_owned_confirmation(self):
        app=(DESKTOP/"src"/"App.tsx").read_text(encoding="utf-8")
        panel=(DESKTOP/"src"/"LearningInventoryPanel.tsx").read_text(encoding="utf-8")
        hook=(DESKTOP/"src"/"useLearningWriteSession.ts").read_text(encoding="utf-8")
        self.assertIn("const learningWrite=useLearningWriteSession()",app)
        self.assertIn("<LearningWriteSessionPanel",app)
        for marker in ("learningConfirmedApply(reviewed,writeBaseline,fixture,applyAck)",
                       "learningConfirmedReset(reviewedReset,writeBaseline,resetAck)",
                       "await controller.submit(r,review,writeBaseline)",
                       "selected?.selection.page===0", "Confirm synthetic preference reset"):
            self.assertIn(marker,panel)
        self.assertLess(hook.index("update(pending)"),hook.index("await reviewLearningChange(r)"))
        self.assertNotIn("localStorage",hook)

    def test_learning_change_fixed_confirmed_route(self):
        rust=(NATIVE/"src"/"main.rs").read_text(encoding="utf-8")
        route=rust.split("async fn backend_learning_change(",1)[1].split("#[tauri::command]",1)[0]
        for marker in ('v<1000','v<=100&&v%5==0','"prepare_reset" if obj.len()==4',
                       '"apply" if obj.len()==8','"reset" if obj.len()==6','==Some(true)',
                       'bytes.len()>2048','run_backend_input(&["desktop-learning-change"],Some(bytes))'):
            self.assertIn(marker,route)
        cli=(ROOT/"cliplard"/"__main__.py").read_text(encoding="utf-8")
        self.assertIn("read_bounded_json(sys.stdin.buffer,desktop_learning_change.MAX_INPUT)",cli)
        backend=(DESKTOP/"src"/"backend.ts").read_text(encoding="utf-8")
        self.assertLess(backend.index("await expectedLearningChangePlan(r,metadataHash)"),
                        backend.index('invoke<unknown>("backend_learning_change"'))

    def test_learning_proposal_fixed_synthetic_route(self):
        rust=(NATIVE/"src"/"main.rs").read_text(encoding="utf-8")
        route=rust.split("async fn backend_learning_proposal(",1)[1].split("#[tauri::command]",1)[0]
        for marker in ('obj.len()!=4','v<=1000','v<=100&&v%5==0','"insufficient_samples_v1"','bytes.len()>1024',
                       'run_backend_input(&["desktop-learning-proposal"],Some(bytes))'):
            self.assertIn(marker,route)
        self.assertNotIn("desktop-learning-apply",route)
        cli=(ROOT/"cliplard"/"__main__.py").read_text(encoding="utf-8")
        self.assertIn("read_bounded_json(sys.stdin.buffer,desktop_learning_proposal.MAX_INPUT)",cli)
        backend=(DESKTOP/"src"/"backend.ts").read_text(encoding="utf-8")
        self.assertIn('verifyLearningProposal(await invoke<unknown>("backend_learning_proposal",{payload:r}),r,metadataHash)',backend)

    def test_learning_proposal_review_is_scoped_and_read_only(self):
        panel=(DESKTOP/"src"/"LearningInventoryPanel.tsx").read_text(encoding="utf-8")
        for marker in ("learningProposalSelection(selected,fixture)",
                       "visibleLearningProposal(proposal,selected,fixture,!blocked)",
                       "await prepareLearningProposal(proposalRequest)",
                       "matchesLearningProposal(result,selected,fixture)",
                       "clearProposal();setFixture",
                       "clearProposal();setInventory(null)",
                       "Evaluate synthetic scenario (read only)",
                       "p.evaluated_semantic", "p.proposed_semantic"):
            self.assertIn(marker,panel)
        self.assertNotIn("invoke<",panel)
        self.assertNotIn("localStorage",panel)
        self.assertNotIn("applyLearning",panel)

    def test_learning_inventory_is_read_only_and_campaign_scoped(self):
        rust=(NATIVE/"src"/"main.rs").read_text(encoding="utf-8")
        route=rust.split("async fn backend_learning_inventory(",1)[1].split("#[tauri::command]",1)[0]
        for marker in ('obj.len()!=2','v<=39','bytes.len()>512','run_backend_input(&["desktop-learning-inventory"],Some(bytes))'):
            self.assertIn(marker,route)
        cli=(ROOT/"cliplard"/"__main__.py").read_text(encoding="utf-8")
        self.assertIn("read_bounded_json(sys.stdin.buffer,desktop_learning_inventory.MAX_INPUT)",cli)
        app=(DESKTOP/"src"/"App.tsx").read_text(encoding="utf-8")
        self.assertIn('<LearningInventoryPanel key={"learning:"+reviewKey+":"+learningWrite.state.state} source={reviewSource} controller={learningWrite} onWriteStart={restoreWorkspaceFocus}/>',app)
        panel=(DESKTOP/"src"/"LearningInventoryPanel.tsx").read_text(encoding="utf-8")
        self.assertIn("visibleLearningInventory(inventory,request,available&&!busy)",panel)
        self.assertIn("await readLearningInventory(r)",panel)
        self.assertNotIn("invoke<",panel)
        self.assertNotIn("localStorage",panel)
        self.assertIn("test-learning-inventory.mjs",(DESKTOP/"scripts"/"check-offline.mjs").read_text(encoding="utf-8"))

    def test_subtitle_recovery_bridge_is_read_only_and_guarded(self):
        rust=(NATIVE/"src"/"main.rs").read_text(encoding="utf-8")
        route=rust.split("async fn backend_subtitle_recovery(",1)[1].split("#[tauri::command]",1)[0]
        for marker in ('reference.len()!=fields.len()', 'obj.len()!=selection_fields.len()',
                       '(1..=1048576).contains(&v)', 'bytes.len()>2048',
                       'run_backend_input(&["desktop-subtitle-recovery"],Some(bytes))'):
            self.assertIn(marker,route)
        self.assertNotIn("destination",route)
        self.assertNotIn("desktop-subtitle-export",route)
        cli=(ROOT/"cliplard"/"__main__.py").read_text(encoding="utf-8")
        self.assertIn("read_bounded_json(sys.stdin.buffer,desktop_subtitle_recovery.MAX_INPUT)",cli)
        hook=(DESKTOP/"src"/"useSubtitleExportSession.ts").read_text(encoding="utf-8")
        self.assertIn("await observeSubtitleExport(reference)",hook)
        self.assertIn("acknowledgeSubtitleExport(current.current,currentRecovery.current,ack)",hook)
        panel=(DESKTOP/"src"/"SubtitleEditorPanel.tsx").read_text(encoding="utf-8")
        self.assertIn("void controller.inspect()",panel)
        self.assertIn("original export remains uncertain",panel)

    def test_subtitle_export_bridge_requires_exact_managed_confirmation(self):
        rust=(NATIVE/"src"/"main.rs").read_text(encoding="utf-8")
        route=rust.split("async fn backend_subtitle_export(",1)[1].split("#[tauri::command]",1)[0]
        for marker in ('obj.len()!=fields.len()','obj["confirmed"].as_bool()!=Some(true)',
                       'obj["plan_sha256"].as_str()', 'bytes.len()>2048',
                       'run_backend_input(&["desktop-subtitle-export"],Some(bytes))'):
            self.assertIn(marker,route)
        self.assertNotIn("destination",route)
        cli=(ROOT/"cliplard"/"__main__.py").read_text(encoding="utf-8")
        self.assertIn("read_bounded_json(sys.stdin.buffer,desktop_subtitle_export.MAX_INPUT)",cli)
        backend=(DESKTOP/"src"/"backend.ts").read_text(encoding="utf-8")
        self.assertLess(backend.index("await verifySubtitleExportPreparation(r,p,metadataHash)"),
                        backend.index('invoke<unknown>("backend_subtitle_export"'))

    def test_subtitle_sidecar_route_is_fixed_read_only_preparation(self):
        rust=(NATIVE/"src"/"main.rs").read_text(encoding="utf-8")
        route=rust.split("async fn backend_subtitle_sidecar(",1)[1].split("#[tauri::command]",1)[0]
        for marker in ('obj.len()!=fields.len()','(1..=1000).contains(&v)','v<=4102444800',
                       'Some("srt"|"vtt")','bytes.len()>2048',
                       'run_backend_input(&["desktop-subtitle-sidecar"],Some(bytes))'):
            self.assertIn(marker,route)
        self.assertNotIn("destination",route)
        cli=(ROOT/"cliplard"/"__main__.py").read_text(encoding="utf-8")
        self.assertIn("read_bounded_json(sys.stdin.buffer,desktop_subtitle_sidecar.MAX_INPUT)",cli)

    def test_branding_recovery_bridge_and_acknowledgement_are_read_only(self):
        rust=(NATIVE/"src"/"main.rs").read_text(encoding="utf-8")
        route=rust.split("async fn backend_branding_recovery(",1)[1].split("#[tauri::command]",1)[0]
        for marker in ('obj.len()!=5','obj.contains_key(*k)','(1..=10000).contains(&v)','bytes.len()>1024',
                       'run_backend_input(&["desktop-branding-recovery"],Some(bytes))'):
            self.assertIn(marker,route)
        cli=(ROOT/"cliplard"/"__main__.py").read_text(encoding="utf-8")
        self.assertIn("read_bounded_json(sys.stdin.buffer,desktop_branding_recovery.MAX_INPUT)",cli)
        hook=(DESKTOP/"src"/"useBrandingWriteSession.ts").read_text(encoding="utf-8")
        inspect=hook.split("async function inspect()",1)[1].split("function dismiss",1)[0]
        self.assertIn("await readBrandingRecovery(owner.reference)",inspect)
        self.assertNotIn("reviewBrandingEdit",inspect)
        panel=(DESKTOP/"src"/"BrandingEditorPanel.tsx").read_text(encoding="utf-8")
        self.assertIn("void controller.inspect()",panel)
        self.assertIn("original save remains uncertain",panel)
        self.assertIn("Acknowledge observation and require fresh inventory",panel)

    def test_branding_editor_bridge_requires_exact_logo_free_confirmation(self):
        rust=(NATIVE/"src"/"main.rs").read_text(encoding="utf-8")
        route=rust.split("async fn backend_branding_editor(",1)[1].split("#[tauri::command]",1)[0]
        common={"mode","campaign_id","template_id","expected_revision","expected_head_sha256","name","font","color","caption_style"}
        found={mode:set(re.findall(r'"(\w+)"',fields)) for mode,fields in
               re.findall(r'"(\w+)"=>&\[([^\]]+)\]',route)}
        self.assertEqual(found,{"prepare":common,"save":common|{"confirmed","plan_sha256"}})
        for marker in ('obj.len()!=fields.len()','rev>=10000','Some(true)','bytes.len()>2048',
                       'run_backend_input(&["desktop-branding-editor"],Some(bytes))'):
            self.assertIn(marker,route)
        cli=(ROOT/"cliplard"/"__main__.py").read_text(encoding="utf-8")
        self.assertIn("read_bounded_json(sys.stdin.buffer,desktop_branding_editor.MAX_INPUT)",cli)

    def test_branding_editor_ui_requires_app_owned_confirmed_save(self):
        app=(DESKTOP/"src"/"App.tsx").read_text(encoding="utf-8")
        panel=(DESKTOP/"src"/"BrandingInventoryPanel.tsx").read_text(encoding="utf-8")
        editor=(DESKTOP/"src"/"BrandingEditorPanel.tsx").read_text(encoding="utf-8")
        hook=(DESKTOP/"src"/"useBrandingWriteSession.ts").read_text(encoding="utf-8")
        self.assertIn("const brandingWrite=useBrandingWriteSession()",app)
        self.assertIn("<BrandingWriteSessionPanel",app)
        self.assertIn("controller={brandingWrite}",app)
        self.assertIn("item.logo!==null",panel)
        self.assertIn("crypto.getRandomValues",panel)
        self.assertIn("brandingConfirmedSave(visible,request,ack)",editor)
        self.assertIn("await controller.submit(save,visible)",editor)
        self.assertLess(hook.index("update(pending)"),hook.index("await reviewBrandingEdit(r)"))
        self.assertNotIn("localStorage",editor)
        self.assertNotIn("invoke<",editor)

    def test_branding_inventory_bridge_and_panel_are_read_only(self):
        rust=(NATIVE/"src"/"main.rs").read_text(encoding="utf-8")
        route=rust.split("async fn backend_branding_inventory(",1)[1].split("#[tauri::command]",1)[0]
        for marker in ('obj.len()!=2','hex_id(v,32)','v<=40000','bytes.len()>512',
                       'run_backend_input(&["desktop-branding-inventory"],Some(bytes))'):
            self.assertIn(marker,route)
        cli=(ROOT/"cliplard"/"__main__.py").read_text(encoding="utf-8")
        self.assertIn("read_bounded_json(sys.stdin.buffer,desktop_branding_inventory.MAX_INPUT)",cli)
        panel=(DESKTOP/"src"/"BrandingInventoryPanel.tsx").read_text(encoding="utf-8")
        app=(DESKTOP/"src"/"App.tsx").read_text(encoding="utf-8")
        self.assertIn("<BrandingInventoryPanel",app)
        self.assertIn("visibleBrandingInventory(inventory,request,available&&!busy)",panel)
        self.assertIn("await readBrandingInventory(r)",panel)
        self.assertNotIn("invoke<",panel)
        self.assertNotIn("logo.path",panel)
        self.assertNotIn("<img",panel)

    def test_short_caption_recovery_route_and_ui_are_read_only(self):
        rust=(NATIVE/"src"/"main.rs").read_text(encoding="utf-8")
        route=rust.split("async fn backend_caption_recovery(",1)[1].split("#[tauri::command]",1)[0]
        for marker in ('obj.len()!=7','obj.contains_key(*k)','Some("save")','Some("approve")',
                       'obj["plan_sha256"].is_null()', 'bytes.len()>1024',
                       'run_backend_input(&["desktop-caption-recovery"],Some(bytes))'):
            self.assertIn(marker,route)
        hook=(DESKTOP/"src"/"useCaptionWriteSession.ts").read_text(encoding="utf-8")
        inspect=hook.split("async function inspect()",1)[1].split("function dismiss",1)[0]
        self.assertIn("await readCaptionRecovery(owner.reference)",inspect)
        self.assertNotIn("reviewCaptionEdit",inspect)
        panel=(DESKTOP/"src"/"CaptionEditorPanel.tsx").read_text(encoding="utf-8")
        self.assertIn("void controller.inspect()",panel)
        self.assertIn("original operation remains uncertain",panel)
        self.assertIn("Acknowledge observation and require fresh editor load",panel)

    def test_short_caption_route_has_exact_fields_and_confirmation(self):
        rust=(NATIVE/"src"/"main.rs").read_text(encoding="utf-8")
        route=rust.split("async fn backend_caption_editor(",1)[1].split("#[tauri::command]",1)[0]
        expected={
            "open":{"mode","campaign_id","candidate_id","caption_mode"},
            "prepare":{"mode","campaign_id","candidate_id","caption_mode","expected_revision","expected_head_sha256","expected_base_sha256","expected_approved_at","cues"},
            "save":{"mode","campaign_id","candidate_id","caption_mode","expected_revision","expected_head_sha256","expected_base_sha256","expected_approved_at","cues","confirmed","plan_sha256"},
            "approve":{"mode","campaign_id","candidate_id","expected_revision","expected_head_sha256","expected_base_sha256","expected_approved_at","confirmed"},
        }
        found={mode:set(re.findall(r'"(\w+)"',fields)) for mode,fields in
               re.findall(r'"(\w+)"=>&\[([^\]]+)\]',route)}
        self.assertEqual(found,expected)
        for marker in ('obj.len()!=fields.len()', 'obj.contains_key(*k)',
                       'cues.len()>100', 'start<previous', 'end>120000',
                       'matches!(mode,"save"|"approve")', 'Some(true)',
                       'mode=="save"', 'hex_id(s,64)', 'bytes.len()>32768'):
            self.assertIn(marker,route)
        self.assertIn('run_backend_input(&["desktop-caption-editor"],Some(bytes))',route)
        self.assertIn("inspect before another write",route)

    def test_advisory_caption_text_bridge_is_read_only_and_bounded(self):
        rust=(NATIVE/"src"/"main.rs").read_text(encoding="utf-8")
        frontend=(DESKTOP/"src"/"backend.ts").read_text(encoding="utf-8")
        cli=(ROOT/"cliplard"/"__main__.py").read_text(encoding="utf-8")
        page=rust.split("async fn backend_advisory_caption_page(",1)[1].split("#[tauri::command]",1)[0]
        patch=rust.split("async fn backend_advisory_caption_correction_preview(",1)[1].split("#[tauri::command]",1)[0]
        for route in (page,patch):
            for field,size in (("campaign_id",32),("lineage_sha256",64),("draft_sha256",64)):
                self.assertIn(f"hex_id(&{field},{size})",route)
            self.assertNotIn("confirm-",route)
        self.assertIn("page>249",page)
        self.assertIn("page!=0&&expected_base.is_none()",page)
        self.assertIn('"--expected-base-sha256"',page)
        self.assertIn("correction_json.into_bytes()",patch)
        self.assertIn("bytes.len()>16384",patch)
        self.assertIn("Some(bytes)",patch)
        self.assertNotIn("correction_json.as_str()",patch)
        self.assertIn("read_bounded_json(sys.stdin.buffer,advisory_caption_pages.MAX_INPUT)",cli)
        read=frontend.split("export async function readAdvisoryCaptionPage(",1)[1].split("export async function",1)[0]
        preview=frontend.split("export async function previewAdvisoryCaptionCorrections(",1)[1]
        for operation in (read,preview):
            self.assertIn("captionReplaySnapshot(replay)",operation)
            self.assertIn("return await verifyAdvisoryCaptionTextPage(",operation)
        self.assertIn("validateAdvisoryCaptionPageSelection(page,expectedBase)",read)
        self.assertIn("patches=structuredClone(replacements)",preview)
        self.assertIn("serializeAdvisoryCaptionCorrections(page,expectedBase,patches,selected.compatibility.cue_count)",preview)
        self.assertLess(preview.index("structuredClone(replacements)"),preview.index("await invoke"))
        self.assertIn("result,selected,page,expectedBase,patches,expectedRevision",preview)

    def test_persistent_caption_revision_bridge_is_fixed_and_explicit(self):
        rust=(NATIVE/"src"/"main.rs").read_text(encoding="utf-8")
        frontend=(DESKTOP/"src"/"backend.ts").read_text(encoding="utf-8")
        for operation in ("prepare","save","history","lookup","replay"):
            route=rust.split("async fn backend_advisory_caption_revision_"+operation+"(",1)[1].split("#[tauri::command]",1)[0]
            for field,size in (("campaign_id",32),("lineage_sha256",64),("draft_sha256",64)):
                self.assertIn(f"hex_id(&{field},{size})",route)
            self.assertIn("long-transcription-caption-revision-"+operation,route)
            if operation in ("prepare","save"):
                self.assertIn("correction_json.into_bytes()",route)
                self.assertIn("bytes.len()>16384",route)
                self.assertIn("Some(bytes)",route)
                self.assertIn("hex_id(&expected_revision,64)",route)
                self.assertNotIn("correction_json.as_str()",route)
            else:
                self.assertNotIn("run_backend_input",route)
            if operation=="save":
                self.assertIn("!confirmed",route)
                self.assertIn("hex_id(&expected_record,64)",route)
                self.assertIn("hex_id(&expected_generation,64)",route)
                self.assertIn('"--expected-generation",&expected_generation',route)
                self.assertIn("--confirm-private-caption-storage",route)
            else:
                self.assertNotIn("--confirm-private-caption-storage",route)
            if operation in ("lookup","replay"):
                self.assertIn("hex_id(&record_sha256,64)",route)
            if operation=="history":
                self.assertIn("page>2",route)
            if operation=="replay":
                self.assertIn("page>249",route)
                self.assertIn("hex_id(&expected_base,64)",route)
                self.assertIn("hex_id(&expected_revision,64)",route)
        save=frontend.split("export async function saveAdvisoryCaptionRevision(",1)[1].split("export async function",1)[0]
        self.assertIn("confirmed!==true",save)
        self.assertIn("verifyAdvisoryCaptionRevisionPrepared",save)
        self.assertIn("parseAdvisoryCaptionRevisionSave",save)
        self.assertLess(save.index("verifyAdvisoryCaptionRevisionPrepared"),save.index("await invoke"))
        self.assertIn("expectedRecord:checked.record_sha256",save)
        self.assertIn("expectedGeneration:checked.generation",save)
        self.assertIn("serializeAdvisoryCaptionCorrections(0,",save)
        self.assertIn("verifyAdvisoryCaptionRevisionRecovery(result,selected,item,page)",frontend)

    def test_ipc_enum_checks_do_not_coerce_non_strings(self):
        frontend=(DESKTOP/"src"/"backend.ts").read_text(encoding="utf-8")
        helper=(DESKTOP/"src"/"reviewContract.ts").read_text(encoding="utf-8")
        script=(DESKTOP/"scripts"/"test-review-contract.mjs").read_text(encoding="utf-8")
        self.assertNotRegex(frontend,r"\.includes\(\s*String\(")
        self.assertIn('typeof value==="string"&&choices.includes(value)',helper)
        for field in ("r.automation_mode","s.state","item.platform","item.account_health",
                      "item.last_attempt_state","s.encoder","s.permission_record_status","s.integrity"):
            self.assertIn("strictEnum("+field+",",frontend)
        self.assertIn("strictEnum(bad,choices)",script)

    def test_schedule_consistency_source_wired(self):
        frontend=read_json(DESKTOP/"package.json")
        self.assertEqual(frontend["scripts"]["test:schedule-consistency"],"node scripts/test-schedule-consistency.mjs")
        backend=(DESKTOP/"src"/"backend.ts").read_text(encoding="utf-8")
        self.assertIn("!validSchedulerConsistency(r)",backend)
        self.assertIn("!validCalendarConsistency(r)",backend)
        self.assertTrue((DESKTOP/"src"/"scheduleConsistency.ts").is_file())
        self.assertTrue((DESKTOP/"scripts"/"test-schedule-consistency.mjs").is_file())

    def test_clip_consistency_profile_inventory_and_wiring(self):
        from cliplard.render_profiles import PROFILES
        frontend=read_json(DESKTOP/"package.json")
        self.assertEqual(frontend["scripts"]["test:clip-consistency"],"node scripts/test-clip-consistency.mjs")
        backend=(DESKTOP/"src"/"backend.ts").read_text(encoding="utf-8")
        self.assertIn("!validClipConsistency(request.mode,o,s,v.notes)",backend)
        self.assertIn("export const clipReviewProfiles=fixedClipProfiles;",backend)
        helper=(DESKTOP/"src"/"clipConsistency.ts").read_text(encoding="utf-8")
        layout=helper.split("const layouts:Record<string,string|null>={",1)[1].split("};",1)[0]
        entries=re.findall(r"(?:'([^']+)'|(source))\s*:\s*(null|'[^']+')",layout)
        actual={}
        for quoted,bare,style in entries:
            stem=quoted or bare
            for suffix in ("h264","nvenc"):
                actual[f"{stem}-{suffix}-aac-v1"]=None if style=="null" else style.strip("'")
        self.assertEqual(len(entries)*2,len(actual))
        self.assertEqual(actual,{name:p.caption_style for name,p in PROFILES.items()})
        self.assertTrue((DESKTOP/"scripts"/"test-clip-consistency.mjs").is_file())

    def test_queue_inspection_source_is_read_only_and_wired(self):
        rust=(NATIVE/"src"/"main.rs").read_text(encoding="utf-8")
        frontend=(DESKTOP/"src"/"backend.ts").read_text(encoding="utf-8")
        panel=(DESKTOP/"src"/"QueueInspectionPanel.tsx").read_text(encoding="utf-8")
        tasks=(DESKTOP/"src"/"ProcessingTasks.tsx").read_text(encoding="utf-8")
        self.assertIn('vec!["queue-inspection"',rust)
        self.assertIn('page>40000',rust)
        helper=(DESKTOP/"src"/"queueContract.ts").read_text(encoding="utf-8")
        self.assertIn('v.launch_authorized!==false',helper)
        self.assertIn('item.reasons.includes("device_mismatch")',helper)
        self.assertIn('return parseQueueInspection(await invoke<unknown>("backend_queue_inspection"',frontend)
        self.assertEqual(read_json(DESKTOP/"package.json")["scripts"]["test:queue-contract"],
                         "node scripts/test-queue-contract.mjs")
        self.assertTrue((DESKTOP/"scripts"/"test-queue-contract.mjs").is_file())
        self.assertIn("readQueueInspection(",panel)
        self.assertIn("QueueInspectionPanel refresh=",tasks)
        self.assertNotIn("controlTask(",panel)
        self.assertNotIn("invoke<",panel)

    def test_long_run_history_source_is_read_only_and_wired(self):
        rust=(NATIVE/"src"/"main.rs").read_text(encoding="utf-8")
        route=rust.split("async fn backend_long_run_history(",1)[1].split("#[tauri::command]",1)[0]
        self.assertIn("!hex_id(&campaign_id,32)||page>40000",route)
        self.assertIn('run_backend(&["long-transcription-list",campaign_id.as_str(),"--page",page.as_str()])',route)
        backend=(DESKTOP/"src"/"backend.ts").read_text(encoding="utf-8")
        self.assertIn('return parseLongRunHistory(await invoke<unknown>("backend_long_run_history"',backend)
        panel=(DESKTOP/"src"/"LongRunHistoryPanel.tsx").read_text(encoding="utf-8")
        tasks=(DESKTOP/"src"/"ProcessingTasks.tsx").read_text(encoding="utf-8")
        self.assertIn("readLongRunHistory(selection.id,selection.page)",panel)
        self.assertIn("outcome?.selection===selection&&outcome?.refresh===refresh",panel)
        self.assertIn("if(!cancelled)setOutcome",panel)
        self.assertIn("LongRunHistoryPanel refresh=",tasks)
        self.assertNotIn("invoke<",panel)
        self.assertNotIn("controlTask(",panel)
        self.assertEqual(read_json(DESKTOP/"package.json")["scripts"]["test:long-run-contract"],
                         "node scripts/test-long-run-contract.mjs")

    def test_attempt_evidence_route_is_bounded_and_read_only(self):
        rust=(NATIVE/"src"/"main.rs").read_text(encoding="utf-8")
        route=rust.split("async fn backend_attempt_evidence(",1)[1].split("#[tauri::command]",1)[0]
        self.assertIn("!hex_id(&campaign_id,32)||!hex_id(&run_id,32)||page>30",route)
        self.assertIn("page>0&&expected.is_none()",route)
        self.assertIn('vec!["long-transcription-evidence-page"',route)
        self.assertIn('"--expected-snapshot-sha256"',route)
        self.assertNotIn('"--expected-evidence-sha256"',route)
        backend=(DESKTOP/"src"/"backend.ts").read_text(encoding="utf-8")
        self.assertIn('return parseAttemptEvidence(await invoke<unknown>("backend_attempt_evidence"',backend)
        self.assertEqual(read_json(DESKTOP/"package.json")["scripts"]["test:attempt-evidence-contract"],
                         "node scripts/test-attempt-evidence-contract.mjs")

    def test_attempt_evidence_panel_is_scoped_read_only_and_fenced(self):
        history=(DESKTOP/"src"/"LongRunHistoryPanel.tsx").read_text(encoding="utf-8")
        panel=(DESKTOP/"src"/"AttemptEvidencePanel.tsx").read_text(encoding="utf-8")
        self.assertIn("review?.history===result",history)
        self.assertIn("result.items.find(item=>item.id===review.runId)",history)
        self.assertIn("selected&&<AttemptEvidencePanel",history)
        self.assertIn('key={result.campaign_id+":"+selected.id}',history)
        self.assertIn("readAttemptEvidence(campaignId,runId,query.page,query.expected)",panel)
        self.assertIn("expected:result.snapshot_sha256",panel)
        self.assertIn("setQuery({page:0,expected:null})",panel)
        self.assertIn("outcome?.query===query",panel)
        self.assertIn("if(!cancelled)setOutcome",panel)
        self.assertIn("a.config_sha256===configSha256",panel)
        self.assertIn("result.simulated===simulated",panel)
        self.assertIn("Worker liveness unknown.",panel)
        self.assertNotIn("invoke<",panel)
        self.assertNotIn("controlTask(",panel)

    def test_long_highlight_route_is_bounded_and_advisory(self):
        rust=(NATIVE/"src"/"main.rs").read_text(encoding="utf-8")
        route=rust.split("async fn backend_long_highlight_review(",1)[1].split("#[tauri::command]",1)[0]
        self.assertIn("!hex_id(&campaign_id,32)||!hex_id(&run_id,32)",route)
        self.assertIn("min_ms<1000||min_ms>target_ms||target_ms>max_ms||max_ms>120000",route)
        self.assertIn("!(1..=50).contains(&limit)",route)
        self.assertIn("expected.as_ref().is_some_and(|d|!hex_id(d,64))",route)
        self.assertIn('vec!["long-transcription-highlights"',route)
        for flag in ("--min-ms","--target-ms","--max-ms","--limit","--expected-review-sha256"):
            self.assertIn('"'+flag+'"',route)
        self.assertNotIn("--keyword",route)
        self.assertNotIn("--confirm",route)
        self.assertIn("run_backend(&args)",route)
        backend=(DESKTOP/"src"/"backend.ts").read_text(encoding="utf-8")
        self.assertIn("validateLongHighlightSelection(campaignId,runId,settings,expected)",backend)
        self.assertIn('return parseLongHighlightReview(await invoke<unknown>("backend_long_highlight_review"',backend)
        self.assertIn("}),campaignId,runId,requested,expected)",backend)
        self.assertEqual(read_json(DESKTOP/"package.json")["scripts"]["test:long-highlight-contract"],
                         "node scripts/test-long-highlight-contract.mjs")

    def test_long_highlight_panel_requires_explicit_scoped_review(self):
        history=(DESKTOP/"src"/"LongRunHistoryPanel.tsx").read_text(encoding="utf-8")
        panel=(DESKTOP/"src"/"LongHighlightPanel.tsx").read_text(encoding="utf-8")
        self.assertIn("highlight?.history===result",history)
        self.assertIn("item.id===highlight.runId&&item.complete",history)
        self.assertIn("disabled={!item.complete||result.campaign_paused}",history)
        self.assertIn('key={result.campaign_id+":"+highlightRun.id}',history)
        self.assertIn("useState<Query|null>(null)",panel)
        self.assertIn("if(!query)return",panel)
        self.assertIn("readLongHighlightReview(campaignId,runId,query.settings,query.expected)",panel)
        self.assertIn("result.simulated===simulated&&result.audio_ms===totalMs",panel)
        self.assertIn("outcome?.query===query",panel)
        self.assertIn("if(!cancelled)setOutcome",panel)
        self.assertIn("expected:result.review_sha256",panel)
        self.assertIn("setQuery(null);setOutcome(null)",panel)
        self.assertIn("validateLongHighlightSelection(campaignId,runId,settings,null)",panel)
        self.assertNotIn("invoke<",panel)
        self.assertNotIn("controlTask(",panel)

    def test_highlight_timeline_is_proportional_and_read_only(self):
        panel=(DESKTOP/"src"/"LongHighlightPanel.tsx").read_text(encoding="utf-8")
        timeline=(DESKTOP/"src"/"HighlightTimeline.tsx").read_text(encoding="utf-8")
        geometry=(DESKTOP/"src"/"highlightTimeline.ts").read_text(encoding="utf-8")
        self.assertIn("<HighlightTimeline totalMs={result.audio_ms} candidates={result.candidates}/>",panel)
        self.assertIn("highlightTimeline(totalMs,candidates)",timeline)
        self.assertIn("x={p.x}",timeline)
        self.assertIn("width={p.width}",timeline)
        self.assertIn("width:end-x",geometry)
        self.assertIn("spans.some",geometry)
        self.assertNotIn("invoke<",timeline)
        self.assertNotIn("onClick",timeline)
        self.assertEqual(read_json(DESKTOP/"package.json")["scripts"]["test:highlight-timeline"],
                         "node scripts/test-highlight-timeline.mjs")

    def test_long_proposal_preflight_desktop_route_is_exact_and_read_only(self):
        rust=(NATIVE/"src"/"main.rs").read_text(encoding="utf-8")
        route=rust.split("async fn backend_long_proposal_preflight(",1)[1].split("#[tauri::command]",1)[0]
        self.assertIn("!hex_id(&expected,64)||!hex_id(&proposal_sha256,64)",route)
        self.assertIn("min_ms<1000||min_ms>target_ms||target_ms>max_ms||max_ms>120000",route)
        self.assertIn("!(1..=50).contains(&limit)",route)
        self.assertIn('run_backend(&["long-transcription-proposal-preflight"',route)
        self.assertIn('"--expected-review-sha256",expected.as_str()',route)
        self.assertIn('"--proposal-sha256",proposal_sha256.as_str()',route)
        self.assertNotIn("--confirm",route)
        self.assertNotIn("--keyword",route)
        backend=(DESKTOP/"src"/"backend.ts").read_text(encoding="utf-8")
        self.assertIn("structuredClone(review)",backend)
        self.assertIn('return parseLongProposalPreflight(await invoke<unknown>("backend_long_proposal_preflight"',backend)
        panel=(DESKTOP/"src"/"LongHighlightPanel.tsx").read_text(encoding="utf-8")
        inspector=(DESKTOP/"src"/"LongProposalPreflightPanel.tsx").read_text(encoding="utf-8")
        self.assertIn("proposalSelection?.review===result",panel)
        self.assertIn("selected&&query&&<LongProposalPreflightPanel",panel)
        self.assertIn("setProposalSelection(null);setQuery",panel)
        self.assertIn("readLongProposalPreflight(review,settings,proposalSha256)",inspector)
        self.assertIn("outcome?.review===review&&outcome?.proposalSha256===proposalSha256",inspector)
        self.assertIn("if(!cancelled)setOutcome",inspector)
        self.assertIn("Production conversion blocked.",inspector)
        self.assertNotIn("invoke<",inspector)

    def test_clip_lineage_route_and_inspector_are_exact_and_read_only(self):
        rust=(NATIVE/"src"/"main.rs").read_text(encoding="utf-8")
        route=rust.split("async fn backend_long_clip_lineage(",1)[1].split("#[tauri::command]",1)[0]
        self.assertIn("!hex_id(&expected,64)||!hex_id(&proposal_sha256,64)",route)
        self.assertIn("expected_lineage.as_ref().is_some_and(|d|!hex_id(d,64))",route)
        self.assertIn("min_ms<1000||min_ms>target_ms||target_ms>max_ms||max_ms>120000",route)
        self.assertIn('vec!["long-transcription-clip-lineage"',route)
        self.assertIn('"--expected-lineage-sha256"',route)
        self.assertNotIn("--confirm",route)
        self.assertNotIn("--keyword",route)
        backend=(DESKTOP/"src"/"backend.ts").read_text(encoding="utf-8")
        self.assertIn('return parseLongClipLineage(await invoke<unknown>("backend_long_clip_lineage"',backend)
        self.assertIn("}),checked,proposalSha256,configSha256,expectedLineage)",backend)
        history=(DESKTOP/"src"/"LongRunHistoryPanel.tsx").read_text(encoding="utf-8")
        panel=(DESKTOP/"src"/"LongHighlightPanel.tsx").read_text(encoding="utf-8")
        pre=(DESKTOP/"src"/"LongProposalPreflightPanel.tsx").read_text(encoding="utf-8")
        inspector=(DESKTOP/"src"/"LongClipLineagePanel.tsx").read_text(encoding="utf-8")
        self.assertIn("configSha256={highlightRun.config_sha256}",history)
        self.assertIn("proposalSha256={selected} configSha256={configSha256}",panel)
        self.assertIn("lineageSelection===result&&<LongClipLineagePanel",pre)
        self.assertIn("readLongClipLineage(review,settings,proposalSha256,configSha256,query.expected)",inspector)
        self.assertIn("outcome?.query===query&&outcome?.review===review",inspector)
        self.assertIn("expected:result.lineage_sha256",inspector)
        self.assertIn("if(!cancelled)setOutcome",inspector)
        self.assertNotIn("invoke<",inspector)

    def test_advisory_history_route_and_browser_are_read_only(self):
        rust=(NATIVE/"src"/"main.rs").read_text(encoding="utf-8")
        route=rust.split("async fn backend_advisory_lineage_history(",1)[1].split("#[tauri::command]",1)[0]
        self.assertIn("!hex_id(&campaign_id,32)||page>40000",route)
        self.assertIn('run_backend(&["long-transcription-lineage-history",campaign_id.as_str(),"--page",page.as_str()])',route)
        self.assertNotIn("lineage-save",route)
        self.assertNotIn("--confirm",route)
        backend=(DESKTOP/"src"/"backend.ts").read_text(encoding="utf-8")
        self.assertIn("validateAdvisoryHistorySelection(campaignId,page)",backend)
        self.assertIn('return parseAdvisoryLineageHistory(await invoke<unknown>("backend_advisory_lineage_history"',backend)
        history=(DESKTOP/"src"/"LongRunHistoryPanel.tsx").read_text(encoding="utf-8")
        panel=(DESKTOP/"src"/"AdvisoryLineageHistoryPanel.tsx").read_text(encoding="utf-8")
        self.assertIn("saved?.history===result&&<AdvisoryLineageHistoryPanel",history)
        self.assertIn("readAdvisoryLineageHistory(campaignId,query.page)",panel)
        self.assertIn("outcome?.query===query&&outcome?.campaignId===campaignId",panel)
        self.assertIn("if(!cancelled)setOutcome",panel)
        self.assertIn("result.page+1)*result.page_size>=result.total",panel)
        self.assertIn("Historical metadata and fingerprints only",panel)
        self.assertNotIn("invoke<",panel)
        self.assertNotIn("saveAdvisory",panel)

    def test_advisory_save_route_requires_explicit_exact_confirmation(self):
        rust=(NATIVE/"src"/"main.rs").read_text(encoding="utf-8")
        route=rust.split("async fn backend_advisory_lineage_save(",1)[1].split("#[tauri::command]",1)[0]
        self.assertIn("if !confirmed||!hex_id(&campaign_id,32)||!hex_id(&run_id,32)||!hex_id(&expected,64)",route)
        self.assertIn("!hex_id(&proposal_sha256,64)||!hex_id(&expected_lineage,64)",route)
        self.assertIn("min_ms<1000||min_ms>target_ms||target_ms>max_ms||max_ms>120000",route)
        self.assertIn('run_backend(&["long-transcription-lineage-save"',route)
        self.assertIn('"--expected-lineage-sha256",expected_lineage.as_str(),"--confirm-advisory-save"',route)
        self.assertNotIn("--keyword",route)
        backend=(DESKTOP/"src"/"backend.ts").read_text(encoding="utf-8")
        self.assertIn('if(confirmed!==true)throw Error("Explicit advisory save confirmation required")',backend)
        self.assertIn("const projection=structuredClone(lineage)",backend)
        self.assertIn("const validated=parseLongClipLineage(projection,checked,proposalSha256,configSha256",backend)
        self.assertIn('return parseAdvisoryLineageSave(await invoke<unknown>("backend_advisory_lineage_save"',backend)
        self.assertIn("expectedLineage:validated.lineage_sha256,confirmed:true",backend)
        inspector=(DESKTOP/"src"/"LongClipLineagePanel.tsx").read_text(encoding="utf-8")
        panel=(DESKTOP/"src"/"AdvisoryLineageSavePanel.tsx").read_text(encoding="utf-8")
        self.assertIn("<AdvisoryLineageSavePanel key={result.lineage_sha256}",inspector)
        self.assertIn("if(lock.current||!confirmed||outcome.kind",panel)
        self.assertIn("lock.current=true;setConfirmed(false)",panel)
        self.assertIn("await saveAdvisoryLineage(review,settings,proposalSha256,configSha256,lineage,true)",panel)
        self.assertIn('setOutcome({kind:"uncertain"})',panel)
        self.assertIn("The record may already exist",panel)
        self.assertIn("Leaving this panel does not cancel",panel)
        self.assertNotIn("useEffect",panel)
        self.assertNotIn("invoke<",panel)

    def test_advisory_save_reconciliation_is_read_only_and_exact(self):
        rust=(NATIVE/"src"/"main.rs").read_text(encoding="utf-8")
        route=rust.split("async fn backend_advisory_lineage_lookup(",1)[1].split("#[tauri::command]",1)[0]
        self.assertIn("!hex_id(&campaign_id,32)||!hex_id(&lineage_sha256,64)",route)
        self.assertIn('run_backend(&["long-transcription-lineage-lookup",campaign_id.as_str(),lineage_sha256.as_str()])',route)
        self.assertNotIn("lineage-save",route)
        self.assertNotIn("--confirm",route)
        backend=(DESKTOP/"src"/"backend.ts").read_text(encoding="utf-8")
        self.assertIn('parseAdvisoryLineageLookup(await invoke<unknown>("backend_advisory_lineage_lookup"',backend)
        self.assertIn("!matchAdvisoryLineageItem(result.item,snapshot)",backend)
        panel=(DESKTOP/"src"/"AdvisoryLineageSavePanel.tsx").read_text(encoding="utf-8")
        check=panel.split("async function checkStatus()",1)[1].split("return <div",1)[0]
        self.assertIn('if(lock.current||outcome.kind!="uncertain")',check.replace("!==","!="))
        self.assertIn("await checkAdvisoryLineageSave(lineage)",check)
        self.assertIn('if(item===null)setLookup("missing")',check)
        self.assertNotIn("saveAdvisoryLineage(",check)
        self.assertIn("does not prove the earlier save failed",panel)
        self.assertIn("Check save status",panel)

    def test_advisory_draft_routes_are_fixed_and_confirmed(self):
        rust=(NATIVE/"src"/"main.rs").read_text(encoding="utf-8")
        frontend=(DESKTOP/"src"/"backend.ts").read_text(encoding="utf-8")
        for name,parser in (("prepare","Prepared"),("save","Save"),("history","History"),("lookup","Lookup"),("replay","Replay")):
            route=rust.split("async fn backend_advisory_draft_"+name+"(",1)[1].split("#[tauri::command]",1)[0]
            self.assertIn('run_backend(&["long-transcription-draft-'+name+'"',route)
            self.assertIn('parseAdvisoryDraft'+parser+'(await invoke<unknown>("backend_advisory_draft_'+name+'"',frontend)
            self.assertEqual("--confirm-advisory-draft-save" in route,name=="save")
            self.assertNotIn("--keyword",route)
        save=rust.split("async fn backend_advisory_draft_save(",1)[1].split("#[tauri::command]",1)[0]
        self.assertIn("!confirmed",save)
        self.assertIn("bytes.len()>4096",save)
        self.assertIn("if(confirmed!==true)throw Error",frontend)
        self.assertIn("canonicalAdvisoryEditRecipe(selected.recipe)",frontend)
        self.assertIn("matchAdvisoryEditRecipe(result.item.recipe,selected.recipe)",frontend)

    def test_advisory_draft_history_and_replay_are_parent_scoped(self):
        parent=(DESKTOP/"src"/"AdvisoryLineageHistoryPanel.tsx").read_text(encoding="utf-8")
        panel=(DESKTOP/"src"/"AdvisoryDraftHistoryPanel.tsx").read_text(encoding="utf-8")
        self.assertIn("draftSelection?.history===result",parent)
        self.assertIn("key={selected.lineage_sha256} parent={selected}",parent)
        self.assertIn("sameParent(parent,result.value.parent)",panel)
        self.assertIn("outcome?.parent===parent&&outcome?.query===query",panel)
        self.assertIn("request.outcome===visible",panel)
        self.assertIn("if(!active)return;",panel)
        self.assertIn("replayAdvisoryDraft(active.outcome.parent,active.item)",panel)
        self.assertIn("setRequest(null);setReplayed(null);setQuery(next)",panel)
        self.assertIn("readAdvisoryDraftLookup(parent.campaign_id,parent.lineage_sha256,query.digest)",panel)
        self.assertIn("if(!cancelled)setReplayed",panel)
        self.assertNotIn("saveAdvisoryDraft(",panel)
        self.assertNotIn("invoke<",panel)

    def test_advisory_caption_text_editor_is_explicit_and_transient(self):
        parent=(DESKTOP/"src"/"AdvisoryDraftHistoryPanel.tsx").read_text(encoding="utf-8")
        panel=(DESKTOP/"src"/"AdvisoryCaptionTextPanel.tsx").read_text(encoding="utf-8")
        self.assertIn("key={replayResult.result.draft_sha256} replay={replayResult.result}",parent)
        self.assertIn("useState<Query|null>(null)",panel)
        self.assertIn("if(!query)return;",panel)
        self.assertIn("if(!cancelled)setOutcome({replay,query,page})",panel)
        self.assertIn("outcome?.query===query&&outcome?.replay===replay",panel)
        self.assertIn("setEdit(null);setError(false);setOutcome(null);setQuery(next)",panel)
        self.assertIn("revision:page.revision_sha256,patches:query.patches",panel)
        self.assertIn("previewAdvisoryCaptionCorrections(replay,query.page,query.base,query.patches,query.revision)",panel)
        self.assertIn("updateAdvisoryCaptionPatch(page,query.patches,index,text)",panel)
        self.assertIn("change(cue.index,null)",panel)
        self.assertIn("Close and discard caption text",panel)
        self.assertIn("Text is hidden",panel)
        for forbidden in ("invoke<","localStorage","sessionStorage","dangerouslySetInnerHTML","saveAdvisory","console."):
            self.assertNotIn(forbidden,panel)

    def test_caption_editor_last_good_checkpoint_requires_fresh_verification(self):
        panel=(DESKTOP/"src"/"AdvisoryCaptionTextPanel.tsx").read_text(encoding="utf-8")
        self.assertIn("type Checkpoint={replay:AdvisoryDraftReplay;query:Query}",panel)
        self.assertIn("useState<Checkpoint|null>(null)",panel)
        self.assertIn("if(scope!==replay)",panel)
        self.assertIn("setScope(replay);setQuery(null);setOutcome(null);setEdit(null);setError(false);setLastGood(null)",panel)
        self.assertIn("lastGood?.replay===replay?lastGood:null",panel)
        self.assertIn("if(!preserve||next===null)setLastGood(null)",panel)
        self.assertIn("else if(page&&query)",panel)
        self.assertIn("revision:page.revision_sha256,patches:structuredClone(query.patches)",panel)
        restore=panel.split("function restoreLastGood()",1)[1].split("function navigate",1)[0]
        self.assertIn("if(!visible||page||!checkpoint)return",restore)
        self.assertIn("request(structuredClone(checkpoint.query),true)",restore)
        self.assertNotIn("setOutcome(",restore)
        self.assertIn("revision:null,patches},true)",panel)
        self.assertIn("revision:page.revision_sha256,patches:query.patches},true)",panel)
        self.assertIn("Recheck last successful corrections",panel)
        self.assertIn("The failed correction will not be included",panel)
        self.assertIn("Text is hidden",panel)

    def test_caption_revision_history_panel_is_historical_and_recovery_explicit(self):
        parent=(DESKTOP/"src"/"AdvisoryDraftHistoryPanel.tsx").read_text(encoding="utf-8")
        panel=(DESKTOP/"src"/"AdvisoryCaptionRevisionHistoryPanel.tsx").read_text(encoding="utf-8")
        self.assertIn("Browse saved caption revisions",parent)
        self.assertIn("revisionSelection.outcome===visible",parent)
        self.assertIn("setRevisionSelection(null);setRequest(null);setReplayed(null);setQuery(next)",parent)
        self.assertIn("key={revisionActive.item.draft_sha256}",parent)
        self.assertIn("useState<RecoveryRequest|null>(null)",panel)
        self.assertIn("readAdvisoryCaptionRevisionHistory(parent,draft,query.page)",panel)
        self.assertIn("readAdvisoryCaptionRevisionLookup(parent,draft,query.digest)",panel)
        self.assertIn("outcome?.parent===parent&&outcome?.draft===draft&&outcome?.query===query",panel)
        self.assertIn("request.outcome===visible",panel)
        self.assertIn("if(!active)return;",panel)
        self.assertIn("replayAdvisoryDraft(active.outcome.parent,active.outcome.draft)",panel)
        self.assertIn("if(cancelled)return;",panel)
        self.assertIn("recoverAdvisoryCaptionRevision(replay,active.item,active.page)",panel)
        self.assertIn("recovered?.request===active",panel)
        self.assertIn("setRequest(null);setRecovered(null);setOutcome(null);setQuery(next)",panel)
        self.assertIn("Text is hidden",panel)
        self.assertIn("does not prove an earlier save failed",panel)
        self.assertIn("unencrypted in the local database and its backups",panel)
        for forbidden in ("invoke<","localStorage","sessionStorage","dangerouslySetInnerHTML","saveAdvisory","console.","textarea"):
            self.assertNotIn(forbidden,panel)

    def test_advisory_conversion_panel_is_explicit_scope_fenced_and_read_only(self):
        panel=(DESKTOP/"src"/"AdvisoryConversionReviewPanel.tsx").read_text(encoding="utf-8")
        history=(DESKTOP/"src"/"AdvisoryCaptionRevisionHistoryPanel.tsx").read_text(encoding="utf-8")
        self.assertIn("useState<Query|null>(null)",panel)
        self.assertIn("q.parent===parent&&q.draft===draft&&q.choice===choice",panel)
        self.assertIn("outcome?.query===active",panel)
        self.assertIn("if(!active)return;",panel)
        self.assertIn("return ()=>{cancelled=true;}",panel)
        self.assertIn("replayAdvisoryDraft(active!.parent,active!.draft)",panel)
        self.assertIn("page:await readAdvisoryCaptionPage(replay,0)",panel)
        self.assertIn("readAdvisoryConversionReview(replay,selection,active!.expected)",panel)
        self.assertIn("setOutcome(null);setQuery({parent,draft,choice,expected})",panel)
        self.assertIn("setCheckpoint({query:active!,digest:reviewed.review_sha256})",panel)
        self.assertIn("request(prior)",panel)
        self.assertIn("if(expected===null)setCheckpoint(null)",panel)
        self.assertIn("result.blockers.map",panel)
        self.assertIn("Production conversion remains unavailable",panel)
        self.assertIn("not verified media duration",panel)
        self.assertIn("conversion.outcome===visible&&!removalActive",history)
        self.assertIn("request.outcome===visible&&!removalActive&&!conversionActive",history)
        self.assertIn("setRequest(null);setRecovered(null);setConversion({outcome:visible,choice})",history)
        self.assertIn('openConversion({kind:"original"})',history)
        self.assertIn('openConversion({kind:"saved_revision",item})',history)
        self.assertIn("onClose={()=>setConversion(null)}",history)
        for forbidden in ("invoke<","localStorage","sessionStorage","console.","dangerouslySetInnerHTML","cue.text","textarea","confirmAdvisoryCaptionRemoval","saveAdvisoryCaptionRevision"):
            self.assertNotIn(forbidden,panel)

    def test_advisory_conversion_bridge_is_exact_and_read_only(self):
        rust=(NATIVE/"src"/"main.rs").read_text(encoding="utf-8")
        frontend=(DESKTOP/"src"/"backend.ts").read_text(encoding="utf-8")
        route=rust.split("async fn backend_advisory_conversion_review(",1)[1].split("#[tauri::command]",1)[0]
        for field,size in (("campaign_id",32),("lineage_sha256",64),("draft_sha256",64),
                           ("expected_base",64),("expected_revision",64)):
            self.assertIn(f"hex_id(&{field},{size})",route)
        self.assertIn('("original",None)=>true',route)
        self.assertIn('("saved_revision",Some(digest))=>hex_id(digest,64)',route)
        self.assertIn("expected_review.as_ref().is_some_and",route)
        for flag in ("--original-captions","--record-sha256","--expected-base-sha256",
                     "--expected-revision-sha256","--expected-review-sha256"):
            self.assertIn(flag,route)
        self.assertNotIn("--confirm",route)
        self.assertNotIn("run_backend_input",route)
        wrapper=frontend.split("export async function readAdvisoryConversionReview(",1)[1]
        self.assertIn("captionReplaySnapshot(replay),caption=structuredClone(selection)",wrapper)
        self.assertIn("advisoryConversionSelectionMetadata(selected,caption)",wrapper)
        self.assertLess(wrapper.index("advisoryConversionSelectionMetadata"),wrapper.index("await invoke"))
        self.assertIn("recordSha256:metadata.record_sha256",wrapper)
        self.assertIn("verifyAdvisoryConversionReview(result,selected,caption,expectedReview)",wrapper)

    def test_caption_removal_contract_and_native_confirmation_are_exact(self):
        contract=(DESKTOP/"src"/"longHighlightContract.ts").read_text(encoding="utf-8")
        frontend=(DESKTOP/"src"/"backend.ts").read_text(encoding="utf-8")
        rust=(NATIVE/"src"/"main.rs").read_text(encoding="utf-8")
        self.assertIn("verifyAdvisoryCaptionRemovalPreview",contract)
        self.assertIn("await captionHash(selection)!==response.selection_sha256",contract)
        self.assertIn("!sameRevision(actual,item)||actual.recorded_at!==item.recorded_at",contract)
        self.assertIn("response.item!==null||response.selection_sha256!==null",contract)
        self.assertIn("v.expected_generation!==selected.generation||v.selection_sha256!==selected.selection_sha256",contract)
        self.assertIn('v.status!==(v.latest_marker_matches?"latest_marker_matched":"unknown")',contract)
        self.assertIn("v.current_absence_verified!==false",contract)
        for operation in ("preview","confirmed","receipt"):
            route=rust.split("async fn backend_advisory_caption_removal_"+operation+"(",1)[1].split("#[tauri::command]",1)[0]
            self.assertIn("long-transcription-caption-removal-"+operation,route)
            self.assertNotIn("run_backend_input",route)
            if operation!="receipt":
                for field,size in (("campaign_id",32),("lineage_sha256",64),("draft_sha256",64),("record_sha256",64)):
                    self.assertIn(f"hex_id(&{field},{size})",route)
            if operation!="preview":
                self.assertIn("hex_id(&expected_generation,64)",route)
                self.assertIn("hex_id(&expected_selection_sha256,64)",route)
                self.assertIn('"--expected-generation",&expected_generation',route)
                self.assertIn('"--expected-selection-sha256",&expected_selection_sha256',route)
            if operation=="confirmed":
                self.assertIn("!confirmed",route)
                self.assertIn("--confirm-logical-removal",route)
            else:
                self.assertNotIn("--confirm-logical-removal",route)
        confirmed=frontend.split("export async function confirmAdvisoryCaptionRemoval(",1)[1].split("export async function",1)[0]
        self.assertIn("confirmed!==true",confirmed)
        self.assertIn("snapshot=structuredClone(reviewed)",confirmed)
        self.assertIn("if(!checked.found)",confirmed)
        self.assertIn("expectedGeneration:checked.generation",confirmed)
        self.assertIn("expectedSelectionSha256:checked.selection_sha256",confirmed)
        self.assertIn("parseAdvisoryCaptionRemovalResult",confirmed)
        self.assertLess(confirmed.index("verifyAdvisoryCaptionRemovalPreview"),confirmed.index("await invoke"))
        self.assertNotIn("previewAdvisoryCaptionRemoval(",confirmed)
        panel=(DESKTOP/"src"/"AdvisoryCaptionRevisionHistoryPanel.tsx").read_text(encoding="utf-8")
        self.assertNotIn("confirmAdvisoryCaptionRemoval",panel)

    def test_offline_desktop_runner_has_fixed_suite_and_no_install(self):
        manifest=json.loads((DESKTOP/"package.json").read_text(encoding="utf-8"))
        self.assertEqual(manifest["scripts"]["check:offline"],"node scripts/check-offline.mjs")
        script=(DESKTOP/"scripts"/"check-offline.mjs").read_text(encoding="utf-8")
        workflow=(ROOT/".github"/"workflows"/"desktop-source.yml").read_text(encoding="utf-8")
        for name,command in manifest["scripts"].items():
            if name.startswith("test:") or name in ("check:source","check:backend-types"):
                self.assertIn('"'+command.split("/")[-1]+'"',script)
        self.assertIn("spawnSync(process.execPath",script)
        self.assertIn("shell:false",script)
        self.assertIn("if(passed!==results.length)process.exitCode=1",script)
        self.assertIn("react_typecheck_performed:false",script)
        self.assertIn("native_build_performed:false",script)
        self.assertIn("permissions:\n  contents: read",workflow)
        self.assertIn("persist-credentials: false",workflow)
        self.assertIn("npm root -g",workflow)
        self.assertIn("node scripts/check-offline.mjs",workflow)
        self.assertIn("apps/desktop/**",workflow)
        self.assertIn("node scripts/check-offline.mjs --contracts-only",workflow)
        self.assertIn("BLOCKED (compiler unavailable)",workflow)
        self.assertIn("compiler_suites_blocked:contractsOnly?",script)
        self.assertIn('contractsOnly?scripts.filter(s=>s.startsWith("test-")):scripts',script)
        self.assertIn("CLIPLARD_CONTRACT_MODE:mode",script)
        loader=(DESKTOP/"scripts"/"contract-loader.mjs").read_text(encoding="utf-8")
        self.assertIn('mode==="node-strip"',loader)
        self.assertIn("return await import(url.href)",loader)
        self.assertIn("ts.transpileModule",loader)
        for forbidden in ("npm install","npm ci","npx ","contents: write","workflow_dispatch","pull_request_target"):
            self.assertNotIn(forbidden,workflow)

    def test_caption_removal_panel_requires_separate_review_and_confirmation(self):
        history=(DESKTOP/"src"/"AdvisoryCaptionRevisionHistoryPanel.tsx").read_text(encoding="utf-8")
        parent=(DESKTOP/"src"/"AdvisoryDraftHistoryPanel.tsx").read_text(encoding="utf-8")
        panel=(DESKTOP/"src"/"AdvisoryCaptionRemovalPanel.tsx").read_text(encoding="utf-8")
        self.assertIn("removal.outcome===visible",history)
        self.assertIn("request.outcome===visible&&!removalActive",history)
        self.assertIn("setRequest(null);setRecovered(null);setRemoval({outcome:visible,item})",history)
        self.assertIn("key={removalActive.item.record_sha256}",history)
        self.assertIn("onRefresh={()=>navigate({kind:",history)
        self.assertIn("setRevisionSelection(null);setRequest({item,outcome:visible})",parent)
        self.assertIn("setRequest(null);setReplayed(null);setRevisionSelection({item,outcome:visible})",parent)
        self.assertIn("const lock=useRef(false)",panel)
        self.assertIn("previewAdvisoryCaptionRemoval(parent,draft,item)",panel)
        self.assertIn('if(lock.current||!confirmed||state.kind!=="ready")return;',panel)
        self.assertIn("confirmAdvisoryCaptionRemoval(parent,draft,item,reviewed,true)",panel)
        self.assertIn('if(lock.current||state.kind!=="uncertain")return;',panel)
        self.assertIn("readAdvisoryCaptionRemovalReceipt(reviewed.generation,reviewed.selection_sha256)",panel)
        self.assertIn("setConfirmed(false)",panel)
        self.assertIn("not secure erasure",panel)
        self.assertIn("does not cancel an already requested removal",panel)
        self.assertIn("does not prove removal failed",panel)
        self.assertIn("Close review and refresh revision history",panel)
        for forbidden in ("useEffect","invoke<","localStorage","sessionStorage","console.","dangerouslySetInnerHTML","textarea"):
            self.assertNotIn(forbidden,panel)

    def test_caption_revision_save_panel_is_explicit_and_preview_scoped(self):
        editor=(DESKTOP/"src"/"AdvisoryCaptionTextPanel.tsx").read_text(encoding="utf-8")
        panel=(DESKTOP/"src"/"AdvisoryCaptionRevisionSavePanel.tsx").read_text(encoding="utf-8")
        self.assertIn("query&&edit===null&&page.changed_count>0",editor)
        self.assertIn('key={page.revision_sha256+":"+page.page}',editor)
        self.assertIn("preview={page} replacements={query.patches}",editor)
        self.assertIn("const lock=useRef(false)",panel)
        self.assertIn("prepareAdvisoryCaptionRevision(replay,preview,replacements)",panel)
        self.assertIn('if(lock.current||!confirmed||(state.kind!=="ready"&&state.kind!=="uncertain"))return;',panel)
        self.assertIn("saveAdvisoryCaptionRevision(replay,preview,replacements,prepared,true)",panel)
        self.assertIn("readAdvisoryCaptionRevisionLookup(replay.parent,replay.item,prepared.record_sha256)",panel)
        self.assertIn("item.record_sha256!==prepared.record_sha256",panel)
        self.assertIn("item.revision_sha256!==prepared.revision_sha256",panel)
        self.assertIn("setConfirmed(false)",panel)
        self.assertIn("unencrypted in the local database and its backups",panel)
        self.assertIn("does not prove the earlier save failed",panel)
        self.assertIn("does not cancel an already requested save",panel)
        for forbidden in ("useEffect","invoke<","localStorage","sessionStorage","console.","dangerouslySetInnerHTML"):
            self.assertNotIn(forbidden,panel)

    def test_advisory_draft_save_panel_is_explicit_and_preview_scoped(self):
        parent=(DESKTOP/"src"/"AdvisoryCaptionCompatibilityPanel.tsx").read_text(encoding="utf-8")
        panel=(DESKTOP/"src"/"AdvisoryDraftSavePanel.tsx").read_text(encoding="utf-8")
        self.assertIn("key={result.compatibility_sha256}",parent)
        self.assertIn("compatibility={result}",parent)
        self.assertIn("const lock=useRef(false)",panel)
        self.assertIn('if(lock.current||!confirmed||(state.kind!=="ready"&&state.kind!=="uncertain"))return;',panel)
        self.assertIn("saveAdvisoryDraft(prepared,lineage,settings,compatibility,true)",panel)
        self.assertIn('if(lock.current||state.kind!=="uncertain")return;',panel)
        self.assertIn("checkAdvisoryDraftSave(prepared,lineage,settings,compatibility)",panel)
        self.assertIn("setConfirmed(false)",panel)
        self.assertIn("does not prove the earlier save failed",panel)
        self.assertIn("does not cancel an already requested save",panel)
        self.assertNotIn("useEffect",panel)
        self.assertNotIn("invoke<",panel)

    def test_advisory_caption_preview_route_and_controls_are_exact(self):
        rust=(NATIVE/"src"/"main.rs").read_text(encoding="utf-8")
        route=rust.split("async fn backend_advisory_caption_compatibility(",1)[1].split("#[tauri::command]",1)[0]
        self.assertIn("trim_end_ms.checked_sub(trim_start_ms).unwrap_or(0)<1000",route)
        self.assertIn('matches!(mode.as_str(),"segments"|"words"|"emphasis")',route)
        self.assertIn('vec!["long-transcription-caption-compatibility"',route)
        self.assertIn('"--expected-compatibility-sha256"',route)
        self.assertNotIn("--confirm",route)
        self.assertNotIn("--keyword",route)
        backend=(DESKTOP/"src"/"backend.ts").read_text(encoding="utf-8")
        self.assertIn("validateAdvisoryCaptionSelection(validated,trimSnapshot,expectedCompatibility)",backend)
        self.assertIn('return parseAdvisoryCaptionCompatibility(await invoke<unknown>("backend_advisory_caption_compatibility"',backend)
        self.assertIn("}),validated,trimSnapshot,expectedCompatibility)",backend)
        inspector=(DESKTOP/"src"/"LongClipLineagePanel.tsx").read_text(encoding="utf-8")
        panel=(DESKTOP/"src"/"AdvisoryCaptionCompatibilityPanel.tsx").read_text(encoding="utf-8")
        self.assertIn("captionSelection===result&&<AdvisoryCaptionCompatibilityPanel",inspector)
        self.assertIn("if(!query)return;",panel)
        self.assertIn("if(!cancelled)setOutcome",panel)
        self.assertIn("outcome?.query===query&&outcome?.lineage===lineage",panel)
        self.assertIn("setQuery(null);setOutcome(null)",panel)
        self.assertIn("expected:result.compatibility_sha256",panel)
        self.assertIn("No complete caption cues",panel)
        self.assertNotIn("invoke<",panel)
        self.assertNotIn("saveAdvisory",panel)

    def test_dependency_inventory_does_not_execute_packages(self):
        node=shutil.which("node")
        if node is None:
            self.skipTest("Node unavailable; no installation attempted")
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            (root/"scripts").mkdir()
            (root/"src-tauri").mkdir()
            shutil.copyfile(DESKTOP/"scripts"/"check-dependencies.mjs",root/"scripts"/"check-dependencies.mjs")
            shutil.copyfile(DESKTOP/"package.json",root/"package.json")
            def inventory():
                result=subprocess.run([node,str(root/"scripts"/"check-dependencies.mjs")],
                    cwd=root,capture_output=True,text=True,encoding="utf-8",timeout=60)
                self.assertEqual(result.returncode,0,result.stdout+result.stderr)
                report=json.loads(result.stdout)
                for flag in ("version_compatibility_verified","dependency_integrity_verified",
                             "dependency_resolution_performed","native_dependencies_verified",
                             "installation_performed","network_access_performed","native_build_performed"):
                    self.assertIs(report[flag],False)
                return report
            missing=inventory()
            self.assertEqual(len(missing["packages"]),8)
            self.assertTrue(all(p["state"]=="missing" for p in missing["packages"]))
            self.assertEqual(missing["locks"],{"npm":"missing","cargo":"missing"})
            for item in missing["packages"]:
                folder=root/"node_modules"/item["name"]
                folder.mkdir(parents=True)
                (folder/"package.json").write_text(json.dumps({"name":item["name"],
                    "version":"1.2.3","main":"index.js"}),encoding="utf-8")
                (folder/"index.js").write_text('throw Error("must not execute");',encoding="utf-8")
            (root/"package-lock.json").write_text("fixture",encoding="utf-8")
            (root/"src-tauri"/"Cargo.lock").write_text("fixture",encoding="utf-8")
            present=inventory()
            self.assertTrue(present["all_package_metadata_detected"])
            self.assertTrue(present["lockfiles_present"])
            (root/"node_modules"/"react"/"package.json").write_text('{"name":"react","version":"PRIVATE PATH"}',encoding="utf-8")
            malformed=inventory()
            self.assertFalse(malformed["all_package_metadata_detected"])
            self.assertEqual(next(p for p in malformed["packages"] if p["name"]=="react")["state"],"unknown")
            self.assertNotIn("PRIVATE",json.dumps(malformed))


    def test_setup_panel_uses_fixed_metadata_only_route(self):
        rust=(NATIVE/"src"/"main.rs").read_text(encoding="utf-8")
        route=rust.split("async fn backend_setup_diagnostics(",1)[1].split("fn main()",1)[0]
        self.assertTrue(route.startswith(")"))
        self.assertIn('run_backend(&["setup-diagnostics"])',route)
        self.assertNotIn("run_backend_input",route)
        backend=(DESKTOP/"src"/"backend.ts").read_text(encoding="utf-8")
        self.assertIn('parseSetupDiagnostics(await invoke<unknown>("backend_setup_diagnostics"))',backend)
        panel=(DESKTOP/"src"/"SetupDiagnosticsPanel.tsx").read_text(encoding="utf-8")
        self.assertIn("Runtime verification is still required",panel)
        self.assertIn("role=\"status\"",panel)
        self.assertIn("<SetupDiagnosticsPanel/>",(DESKTOP/"src"/"App.tsx").read_text(encoding="utf-8"))
        self.assertIn("test-setup-contract.mjs",(DESKTOP/"scripts"/"check-offline.mjs").read_text(encoding="utf-8"))

    def test_fixed_mock_pair_routes_share_app_owned_journal_barrier(self):
        app=(DESKTOP/"src"/"App.tsx").read_text(encoding="utf-8")
        for kind,hook_name,panel_name in (("draft","DraftCreation","DraftCreatePanel"),("reservation","Reservation","ReservationPanel")):
            hook=(DESKTOP/"src"/f"use{hook_name}Session.ts").read_text(encoding="utf-8")
            panel=(DESKTOP/"src"/f"{panel_name}.tsx").read_text(encoding="utf-8")
            self.assertIn(f"use{hook_name}Session(journalRecovery)",app)
            self.assertLess(hook.index(f'journal.claim("{kind}")'),hook.index("update(pending)"))
            self.assertIn("finally{journal.finish(claim);}",hook)
            self.assertIn("writeAvailable",panel)
            self.assertIn("does not clear the persistent journal",panel)
        for kind,module in (("draft","desktop_draft_create"),("reservation","desktop_slot_reservation")):
            route=(ROOT/"cliplard"/(module+".py")).read_text(encoding="utf-8")
            self.assertIn(f'admission.admit_fresh(conn,"{kind}",raw,clock=clock)',route)
            self.assertIn(f'admission.execute_admitted(conn,"{kind}",raw,reference=admitted["reference"]',route)
