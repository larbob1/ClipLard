from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from cliplard.resources import Resources,GIB,admission,sample_resources,resource_status,_gpu_sample
from cliplard.settings import DEFAULTS


class ResourceTests(unittest.TestCase):
    def test_defaults_and_thresholds(self):
        sample=Resources(20*GIB,4*GIB,10,74,2*GIB)
        self.assertTrue(admission(DEFAULTS,sample,requires_gpu=True)["allowed"])
        denied=admission(DEFAULTS,Resources(19*GIB,3*GIB,85,75,0),requires_gpu=True)
        self.assertEqual(set(denied["reasons"]),{"disk_low","ram_low","cpu_busy","gpu_busy","vram_low"})

    def test_unknown_required_measurements(self):
        result=resource_status(DEFAULTS,Resources())
        self.assertFalse(result["cpu_admission"]["allowed"])
        self.assertIn("gpu_unknown",result["gpu_admission"]["reasons"])
        self.assertIsNone(result["measurements"]["gpu_percent"])

    def test_modes_and_activity(self):
        sample=Resources(30*GIB,8*GIB,30,gaming=True,idle=False)
        self.assertIn("gaming",admission(DEFAULTS,sample)["reasons"])
        eco={**DEFAULTS,"resource_mode":"eco","max_local_jobs":4,"pause_while_gaming":False}
        self.assertEqual(admission(eco,sample,running=1)["reasons"],["worker_limit"])
        idle={**eco,"resource_mode":"idle_only"}
        self.assertIn("idle_not_confirmed",admission(idle,sample)["reasons"])
        self.assertIn("cpu_busy",admission(idle,sample)["reasons"])

    def test_invalid_sample(self):
        for kwargs in ({"cpu_percent":101},{"gpu_percent":float("nan")},{"free_ram_bytes":True},{"gaming":1}):
            with self.assertRaises(ValueError):
                Resources(**kwargs)

    def test_gpu_conservative_aggregate(self):
        with tempfile.TemporaryDirectory() as tmp:
            executable=Path(tmp).resolve()/"nvidia-smi.exe"
            executable.touch()
            with patch("cliplard.resources._run",return_value=b"10, 5000\n90, 1024\n"):
                self.assertEqual(_gpu_sample(executable),(90,GIB))

    def test_sample_unavailable_is_unknown(self):
        with patch("cliplard.resources.shutil.disk_usage",side_effect=OSError),patch("cliplard.resources._cpu_percent",side_effect=OSError),patch("cliplard.resources.sys.platform","linux"),patch("cliplard.resources._linux_ram",side_effect=OSError):
            self.assertEqual(sample_resources(Path(".")),Resources())
