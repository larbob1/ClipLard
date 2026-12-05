"""Optional compiler-backed desktop checks; no downloads, installs or native build."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import unittest

DESKTOP=Path(__file__).resolve().parents[1]/"apps"/"desktop"
SCRIPTS=("check-source.mjs","test-cost-contract.mjs","test-review-contract.mjs",
         "test-schedule-consistency.mjs","test-clip-consistency.mjs")


def installed_compiler():
    candidates=[DESKTOP/"node_modules"/"typescript"/"lib"/"typescript.js"]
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
                                     sum(p.suffix in (".ts",".tsx") for p in (DESKTOP/"src").iterdir()))
                    self.assertTrue(report["syntax_checked"])
                    self.assertFalse(report["react_typecheck_performed"])
                    self.assertFalse(report["native_build_performed"])
                    self.assertEqual(report["errors"],[])
                    self.assertTrue(report["compiler_version"])
                print(script+": "+result.stdout.strip(),flush=True)
