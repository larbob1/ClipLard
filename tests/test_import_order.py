"""Fresh interpreter import tests detect import-order dependent initialization."""
import subprocess
import sys
import unittest


class ImportOrderTests(unittest.TestCase):
    def test_runtime_and_media_import_orders(self):
        modules=("cliplard.worker_runtime","cliplard.media_tasks",
                 "cliplard.publication_drafts","cliplard.timeline_editor",
                 "cliplard.__main__")
        for first in modules:
            with self.subTest(first=first):
                order=(first,)+tuple(name for name in modules if name!=first)
                source="import importlib\nfor name in "+repr(order)+":\n    importlib.import_module(name)\n"
                result=subprocess.run([sys.executable,"-c",source],capture_output=True,
                                      text=True,timeout=30,check=False)
                self.assertEqual(result.returncode,0,result.stderr)

    def test_runtime_has_no_publication_or_scheduler_dependency(self):
        source=("import sys\n"
                "import cliplard.worker_runtime\n"
                "assert 'cliplard.publication_drafts' not in sys.modules\n"
                "assert 'cliplard.scheduler_config' not in sys.modules\n"
                "assert 'cliplard.media_tasks' not in sys.modules\n")
        result=subprocess.run([sys.executable,"-c",source],capture_output=True,
                              text=True,timeout=30,check=False)
        self.assertEqual(result.returncode,0,result.stderr)
