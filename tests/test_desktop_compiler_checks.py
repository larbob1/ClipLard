"""Optional compiler-backed desktop checks; no downloads, installs or native build."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import tempfile
import unittest

DESKTOP=Path(__file__).resolve().parents[1]/"apps"/"desktop"
SCRIPTS=("check-source.mjs","test-cost-contract.mjs","test-review-contract.mjs","test-setup-contract.mjs","test-onboarding.mjs","test-campaign-review-selection.mjs",
         "test-schedule-consistency.mjs","test-clip-consistency.mjs","test-clip-references.mjs","test-draft-inventory.mjs","test-draft-review.mjs","test-mock-account-contract.mjs","test-export-compatibility.mjs","test-draft-create.mjs","test-reservation-contract.mjs","test-queue-contract.mjs",
         "test-long-run-contract.mjs","test-attempt-evidence-contract.mjs",
         "test-long-highlight-contract.mjs","test-highlight-timeline.mjs")


def installed_compiler():
    candidates=[DESKTOP/"node_modules"/"typescript"/"lib"/"typescript.js"]
    node=shutil.which("node")
    if node:
        for directory in {Path(node).parent,Path(node).resolve().parent}:
            candidates.extend((directory/"node_modules"/"typescript"/"lib"/"typescript.js",
                               directory.parent/"lib"/"node_modules"/"typescript"/"lib"/"typescript.js"))
    tsc=shutil.which("tsc")
    if tsc:
        executable=Path(tsc)
        candidates.extend((executable.resolve().parent.parent/"lib"/"typescript.js",
                           executable.parent/"node_modules"/"typescript"/"lib"/"typescript.js"))
    return next((p.resolve() for p in candidates if p.is_file()),None)


class DesktopCompilerChecks(unittest.TestCase):
    def test_installed_compiler_source_and_contract_checks(self):
        node=shutil.which("node")
        compiler=installed_compiler()
        if not node or compiler is None:
            self.skipTest("Node or installed TypeScript compiler unavailable; no installation attempted")
        env=os.environ.copy()
        env["CLIPLARD_TYPESCRIPT_MODULE"]=str(compiler)
        for script in SCRIPTS:
            with self.subTest(script=script):
                result=subprocess.run([node,str(DESKTOP/"scripts"/script)],cwd=DESKTOP,
                                      env=env,capture_output=True,text=True,
                                      encoding="utf-8",timeout=30,check=False)
                self.assertEqual(result.returncode,0,result.stdout+"\n"+result.stderr)
                if script=="check-source.mjs":
                    report=json.loads(result.stdout)
                    self.assertEqual(report["source_files"],
                                     sum(p.is_file() and p.suffix in (".ts",".tsx") for p in (DESKTOP/"src").rglob("*")))
                    self.assertTrue(report["syntax_checked"])
                    self.assertTrue(report["declaration_conflicts_checked"])
                    self.assertFalse(report["react_typecheck_performed"])
                    self.assertFalse(report["native_build_performed"])
                    self.assertEqual(report["errors"],[])
                    self.assertTrue(report["compiler_version"])
                print(script+": "+result.stdout.strip(),flush=True)

    def test_nested_source_checker_fixture(self):
        node=shutil.which("node")
        compiler=installed_compiler()
        if not node or compiler is None:
            self.skipTest("Node or installed TypeScript compiler unavailable; no installation attempted")
        env=os.environ.copy()
        env["CLIPLARD_TYPESCRIPT_MODULE"]=str(compiler)
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            (root/"scripts").mkdir()
            (root/"src"/"nested").mkdir(parents=True)
            for name in ("check-source.mjs","typescript-loader.mjs"):
                shutil.copyfile(DESKTOP/"scripts"/name,root/"scripts"/name)
            src=root/"src"
            (src/"a.ts").write_text('import {nested} from "./nested";\nimport "./styles.css";\nexport const value=nested;\n',encoding="utf-8")
            (src/"b.tsx").write_text('import {value} from "./a";\nexport function B(){return <div>{value}</div>;}\n',encoding="utf-8")
            nested=src/"nested"/"index.ts"
            nested.write_text("export const nested=1;\n",encoding="utf-8")
            css=src/"styles.css"
            css.write_text("body {}\n",encoding="utf-8")
            def check(expected):
                result=subprocess.run([node,str(root/"scripts"/"check-source.mjs")],cwd=root,
                                      env=env,capture_output=True,text=True,encoding="utf-8",timeout=30)
                self.assertEqual(result.returncode,expected,result.stdout+result.stderr)
                return json.loads(result.stdout)
            report=check(0)
            self.assertEqual((report["source_files"],report["local_imports"]),(3,3))
            css.unlink()
            self.assertTrue(any("unresolved local stylesheet" in e for e in check(1)["errors"]))
            css.write_text("body {}\n",encoding="utf-8")
            nested.write_text("export const broken = ;\n",encoding="utf-8")
            self.assertTrue(any("syntax TS" in e for e in check(1)["errors"]))
            nested.write_text("export const nested=1;\nconst resourceReasons=[];\nconst resourceReasons=[];\n",encoding="utf-8")
            self.assertTrue(any("declaration TS2451" in e for e in check(1)["errors"]))
            nested.write_text("export const nested=1;\nconst resourceReasons=[];\n",encoding="utf-8")
            self.assertEqual(check(0)["errors"],[])

    def test_backend_typecheck_fixture_detects_narrowing_and_unresolved_imports(self):
        node=shutil.which("node")
        compiler=installed_compiler()
        if not node or compiler is None:
            self.skipTest("Node or installed TypeScript compiler unavailable; no installation attempted")
        env=os.environ.copy()
        env["CLIPLARD_TYPESCRIPT_MODULE"]=str(compiler)
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            (root/"scripts").mkdir()
            (root/"src").mkdir()
            for name in ("check-backend-types.mjs","typescript-loader.mjs"):
                shutil.copyfile(DESKTOP/"scripts"/name,root/"scripts"/name)
            entry=root/"src"/"backend.ts"
            good=('import {invoke} from "@tauri-apps/api/core";\n'
                  'import {valid} from "./contract";\n'
                  'export async function read():Promise<number>{'
                  'const r=await invoke<unknown>("read",{page:0});'
                  'if(!valid(r))throw Error("invalid");return r.schema_version;}\n')
            (root/"src"/"contract.ts").write_text(
                'export function valid(v:unknown):v is {schema_version:number}{'
                'return typeof v==="object"&&v!==null&&"schema_version" in v'
                '&&typeof v.schema_version==="number";}',encoding="utf-8")
            def check(source,expected):
                entry.write_text(source,encoding="utf-8")
                result=subprocess.run([node,str(root/"scripts"/"check-backend-types.mjs")],
                    cwd=root,env=env,capture_output=True,text=True,encoding="utf-8",timeout=30)
                self.assertEqual(result.returncode,expected,result.stdout+result.stderr)
                report=json.loads(result.stdout)
                self.assertTrue(report["strict_backend_typecheck_performed"])
                self.assertTrue(report["virtual_ipc_declaration"])
                self.assertFalse(report["real_tauri_types_checked"])
                self.assertFalse(report["react_typecheck_performed"])
                self.assertFalse(report["native_build_performed"])
                self.assertEqual(report["source_files"],["backend.ts","contract.ts"])
                return report["errors"]
            self.assertEqual(check(good,0),[])
            self.assertIn(2339,[e["code"] for e in check(good.replace("r.schema_version","r.missing"),1)])
            self.assertIn(2307,[e["code"] for e in check(good+'\nimport {bad} from "missing-package";\n',1)])
