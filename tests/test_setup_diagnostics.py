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


    def test_grouped_prerequisites_distinguish_optional_workflows(self):
        from cliplard.setup_diagnostics import _prerequisite_groups
        tools=dict.fromkeys(TOOLS,"detected")
        packages={name:{"state":"detected","version":"1.0"} for name in PACKAGES}
        tools["nvidia-smi"]="not_detected"
        tools["pkg-config"]="not_detected"
        packages["opencv-python"]["state"]="not_detected"
        packages["opencv-python-headless"]["state"]="not_detected"
        packages["faster-whisper"]["state"]="not_detected"
        groups={row["group"]:row for row in _prerequisite_groups(
            "linux",True,tools,packages,"file_detected","directory_detected")}
        self.assertEqual(list(groups),["cli","desktop_launch","desktop_build","media_processing","local_transcription"])
        self.assertEqual(groups["local_transcription"]["status"],"attention_required")
        for name in ("cli","desktop_launch","desktop_build","media_processing"):
            self.assertEqual(groups[name]["status"],"detected")
        for group in groups.values():
            self.assertFalse(group["runtime_verified"])
            self.assertTrue(group["remaining_validation"])
        self.assertTrue(all(row["guidance"] is None for row in groups["cli"]["checks"]))

    def test_unknown_and_missing_are_distinct_with_fixed_guidance(self):
        from cliplard.setup_diagnostics import _prerequisite_groups
        tools=dict.fromkeys(TOOLS,"detected")
        packages={name:{"state":"detected","version":"1.0"} for name in PACKAGES}
        tools["ffprobe"]="unknown"
        groups={row["group"]:row for row in _prerequisite_groups(
            "windows",True,tools,packages,"not_windows_executable","link_or_junction")}
        self.assertEqual(groups["media_processing"]["status"],"unknown")
        self.assertEqual(groups["desktop_launch"]["status"],"attention_required")
        self.assertIn(".exe",groups["desktop_launch"]["checks"][1]["guidance"])
        self.assertIn("junction",groups["desktop_launch"]["checks"][2]["guidance"])
        tools["ffmpeg"]="not_detected"
        groups={row["group"]:row for row in _prerequisite_groups(
            "windows",False,tools,packages,"unknown","unknown")}
        self.assertEqual(groups["cli"]["status"],"attention_required")
        self.assertEqual(groups["desktop_launch"]["status"],"unknown")
        self.assertEqual(groups["media_processing"]["status"],"attention_required")

    def test_report_exposes_advisory_groups_without_private_values(self):
        with patch("cliplard.setup_diagnostics.shutil.which",side_effect=OSError("PRIVATE_PATH")),patch(
                "cliplard.setup_diagnostics.metadata.version",side_effect=OSError("PRIVATE_PACKAGE")),patch(
                "cliplard.setup_diagnostics._interpreter_configuration",return_value="unknown"),patch(
                "cliplard.setup_diagnostics._data_directory_configuration",return_value="unknown"),patch(
                "subprocess.Popen",side_effect=AssertionError("no subprocess")),patch(
                "sqlite3.connect",side_effect=AssertionError("no database")):
            result=report()
        self.assertEqual(len(result["prerequisite_groups"]),5)
        self.assertNotIn("PRIVATE",json.dumps(result))
        self.assertTrue(all(not row["runtime_verified"] for row in result["prerequisite_groups"]))
        self.assertFalse(result["desktop_build_verified"])
        self.assertFalse(result["subprocesses_launched"])
