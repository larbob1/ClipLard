"""Static desktop development configuration guards, not a native build test."""
import json
from pathlib import Path
import re
import tomllib
import unittest

from cliplard import __version__

ROOT=Path(__file__).resolve().parents[1]
DESKTOP=ROOT/"apps"/"desktop"
NATIVE=DESKTOP/"src-tauri"
EXPECTED_HANDLERS=frozenset(["backend_status","backend_campaign_state","backend_campaign_detail","backend_campaign_save","backend_tasks","backend_task_control","backend_library","backend_library_preview","backend_library_review","backend_library_verify","backend_permission_detail","backend_permission_check","backend_permission_change","backend_discovery_folders","backend_discovery_detail","backend_discovery_save","backend_discovery_history","backend_discovery_scan","backend_discovery_jobs","backend_discovery_cancel","backend_source_audit","backend_inspection_history","backend_models_list","backend_resources","backend_resources_save","backend_workflows","backend_workflow_save","backend_activity","backend_mock_accounts","backend_mock_account_change","backend_mock_draft_preview","backend_analytics","backend_cost_report","backend_maintenance_review","backend_backup_preview"])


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
        self.assertIn('command.args(["-I", "-m", "cliplard"]).args(args)',rust)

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
        self.assertIn('import ts from "typescript"',script)
        self.assertIn("ts.createSourceFile",script)
        self.assertIn("source.parseDiagnostics",script)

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
