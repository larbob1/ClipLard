from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from cliplard.hardware import encoder_args,hardware_status,select_profile
from cliplard.render_profiles import SOURCE,NVENC_FALLBACK,get_profile


class HardwareTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.tool=Path(tmp.name).resolve()/"ffmpeg.exe"
        self.tool.touch()
        self.inventory=b" V....D libx264 software\n V....D h264_nvenc NVIDIA\n A..... aac audio\n"

    def test_inventory_is_not_runtime_success(self):
        with patch("cliplard.hardware._run",return_value=self.inventory) as run:
            result=hardware_status(self.tool)
        self.assertTrue(result["libx264_listed"])
        self.assertTrue(result["h264_nvenc_listed"])
        self.assertEqual(result["nvenc_runtime"],"not_tested")
        self.assertEqual(run.call_count,1)

    def test_synthetic_preflight(self):
        with patch("cliplard.hardware._run",side_effect=[self.inventory,b""]) as run:
            self.assertEqual(hardware_status(self.tool,test_gpu=True)["nvenc_runtime"],"preflight_passed")
            args=run.call_args.args[0]
            self.assertIn("h264_nvenc",args)
            self.assertIn("lavfi",args)
            self.assertIn("null",args)
        with patch("cliplard.hardware._run",side_effect=[self.inventory,ValueError("fixture")]):
            self.assertEqual(hardware_status(self.tool,test_gpu=True)["nvenc_runtime"],"preflight_failed")

    def test_missing_encoder_never_runs_probe(self):
        with patch("cliplard.hardware._run",return_value=b" V....D libx264 software\n") as run:
            self.assertEqual(hardware_status(self.tool,test_gpu=True)["nvenc_runtime"],"not_listed")
            self.assertEqual(run.call_count,1)

    def test_fallback_explicit_and_layout_preserved(self):
        for gpu,cpu in NVENC_FALLBACK.items():
            self.assertEqual(get_profile(gpu).filtergraph,get_profile(cpu).filtergraph)
            self.assertEqual(get_profile(gpu).caption_style,get_profile(cpu).caption_style)
            self.assertEqual(get_profile(gpu).composite,get_profile(cpu).composite)
            self.assertEqual(get_profile(gpu).audio_normalized,get_profile(cpu).audio_normalized)
            with patch("cliplard.hardware._run",side_effect=[self.inventory,ValueError("fixture")]):
                self.assertEqual(select_profile(self.tool,gpu,allow_cpu_fallback=True),(cpu,True))
            with patch("cliplard.hardware._run",side_effect=[self.inventory,ValueError("fixture")]):
                with self.assertRaises(ValueError):
                    select_profile(self.tool,gpu)

    def test_cpu_default_and_fixed_encoder_args(self):
        with patch("cliplard.hardware._run") as run:
            self.assertEqual(select_profile(self.tool,SOURCE),(SOURCE,False))
            run.assert_not_called()
        self.assertIn("p4",encoder_args("h264_nvenc"))
        self.assertIn("vbr",encoder_args("h264_nvenc"))
        self.assertIn("-crf",encoder_args("libx264"))
        with self.assertRaises(ValueError):
            encoder_args("arbitrary")
