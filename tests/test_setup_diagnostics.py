import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from importlib import metadata

from cliplard.__main__ import main
from cliplard.setup_diagnostics import report,TOOLS,PACKAGES


class SetupDiagnosticsTests(unittest.TestCase):
    def test_inventory_no_execution_or_database(self):
        with patch("cliplard.setup_diagnostics.shutil.which",return_value="/PRIVATE_TOOL"), \
             patch("cliplard.setup_diagnostics.metadata.version",return_value="1.2.3"), \
             patch("cliplard.setup_diagnostics._interpreter_configuration",return_value="file_detected"), \
             patch("subprocess.Popen",side_effect=AssertionError("no process")), \
             patch("sqlite3.connect",side_effect=AssertionError("no database")):
            result=report()
        self.assertTrue(result["desktop_build_tools_detected"])
        self.assertTrue(result["media_tools_detected"])
        self.assertTrue(result["transcription_packages_detected"])
        self.assertFalse(result["desktop_build_verified"])
        self.assertFalse(result["interpreter_identity_verified"])
        self.assertFalse(result["gpu_runtime_verified"])
        self.assertEqual(set(result["tools"]),set(TOOLS))
        self.assertEqual(set(result["package_metadata"]),set(PACKAGES))
        self.assertNotIn("PRIVATE_TOOL",json.dumps(result))

    def test_missing_dependencies_are_not_runtime_failures(self):
        with patch("cliplard.setup_diagnostics.shutil.which",return_value=None), \
             patch("cliplard.setup_diagnostics.metadata.version",side_effect=metadata.PackageNotFoundError("PRIVATE")), \
             patch.dict("os.environ",{"CLIPLARD_PYTHON":""}):
            result=report()
        self.assertFalse(result["desktop_build_tools_detected"])
        self.assertEqual(result["desktop_interpreter_configuration"],"not_configured")
        self.assertTrue(all(v["state"]=="not_detected" for v in result["package_metadata"].values()))
        self.assertNotIn("PRIVATE",json.dumps(result))

    def test_untrusted_metadata_and_lookup_failure_redacted(self):
        with patch("cliplard.setup_diagnostics.shutil.which",side_effect=OSError("PRIVATE_PATH")), \
             patch("cliplard.setup_diagnostics.metadata.version",return_value="PRIVATE PATH / secret"):
            result=report()
        self.assertTrue(all(v=="unknown" for v in result["tools"].values()))
        self.assertTrue(all(v["version"] is None for v in result["package_metadata"].values()))
        self.assertNotIn("PRIVATE",json.dumps(result))

    def test_relative_and_missing_interpreter(self):
        with patch.dict("os.environ",{"CLIPLARD_PYTHON":"PRIVATE-relative"}):
            self.assertEqual(report()["desktop_interpreter_configuration"],"not_absolute")
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp).resolve()/"PRIVATE-missing.exe"
            with patch.dict("os.environ",{"CLIPLARD_PYTHON":str(path)}):
                result=report()
            self.assertEqual(result["desktop_interpreter_configuration"],"file_not_detected")
            self.assertNotIn("PRIVATE",json.dumps(result))

    def test_cli_does_not_create_data_directory(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/"absent"
            with contextlib.redirect_stdout(io.StringIO()) as out:
                self.assertEqual(main(["--data-dir",str(path),"setup-diagnostics"]),0)
                result=json.loads(out.getvalue())
            self.assertFalse(result["database_opened"])
            self.assertFalse(result["installation_performed"])
            self.assertFalse(path.exists())


    def test_desktop_data_directory_configuration_redacted_and_noncreating(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp).resolve()
            good=root/"PRIVATE-fixture"
            good.mkdir()
            file=root/"PRIVATE-file"
            file.write_bytes(b"fixture")
            missing=root/"PRIVATE-missing"
            cases=(("", "not_configured"),("PRIVATE-relative","not_absolute"),
                   (str(good),"directory_detected"),(str(file),"not_directory"),
                   (str(missing),"directory_not_detected"),(str(Path(root.anchor)),"filesystem_root"))
            for path,state in cases:
                with self.subTest(state=state),patch.dict("os.environ",{"CLIPLARD_DESKTOP_DATA_DIR":path}),patch(
                        "cliplard.setup_diagnostics._interpreter_configuration",return_value="file_detected"),patch(
                        "sqlite3.connect",side_effect=AssertionError("no database")),patch(
                        "subprocess.Popen",side_effect=AssertionError("no subprocess")):
                    result=report()
                    self.assertEqual(result["desktop_data_directory_configuration"],state)
                    self.assertEqual(result["desktop_launch_configuration_detected"],state=="directory_detected")
                    self.assertFalse(result["desktop_data_directory_isolation_verified"])
                    self.assertNotIn("PRIVATE",json.dumps(result))
            self.assertFalse(missing.exists())
            self.assertEqual(list(good.iterdir()),[])

    def test_data_directory_junction_and_stat_error(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp).resolve()
            with patch.dict("os.environ",{"CLIPLARD_DESKTOP_DATA_DIR":str(path)}):
                with patch("cliplard.setup_diagnostics.Path.is_junction",return_value=True):
                    self.assertEqual(report()["desktop_data_directory_configuration"],"link_or_junction")
                with patch("cliplard.setup_diagnostics.Path.lstat",side_effect=OSError("PRIVATE-error")):
                    result=report()
                    self.assertEqual(result["desktop_data_directory_configuration"],"unknown")
                    self.assertNotIn("PRIVATE-error",json.dumps(result))
