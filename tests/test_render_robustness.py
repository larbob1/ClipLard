"""Real Python child lifecycle tests; no user media."""
import sys
import tempfile
from pathlib import Path
import time
import unittest
from unittest.mock import patch
from types import SimpleNamespace

from cliplard.media_tools import _run
from cliplard.processing_input import require_disk_space,DISK_RESERVE_BYTES


def command(source):
    return [sys.executable,"-c",source]


class RobustnessTests(unittest.TestCase):
    def test_exact_limit_and_empty_output(self):
        self.assertEqual(_run(command("import sys;sys.stdout.buffer.write(b'x'*4096)"),5,4096),b"x"*4096)
        self.assertEqual(_run(command("pass"),5,0),b"")

    def test_overflow_terminates_without_waiting_for_child(self):
        start=time.monotonic()
        with self.assertRaisesRegex(ValueError,"exceeded limit"):
            _run(command("import sys,time;sys.stdout.buffer.write(b'x'*262144);sys.stdout.flush();time.sleep(30)"),8,1024)
        self.assertLess(time.monotonic()-start,8)

    def test_timeout_and_nonzero_exit(self):
        with self.assertRaisesRegex(ValueError,"timed out"):
            _run(command("import time;time.sleep(30)"),.3,1024)
        with self.assertRaisesRegex(ValueError,"failed"):
            _run(command("raise SystemExit(2)"),5,1024)

    def test_cooperative_cancellation(self):
        deadline=time.monotonic()+.3
        with self.assertRaisesRegex(ValueError,"cancelled"):
            _run(command("import time;time.sleep(30)"),8,1024,cancelled=lambda:time.monotonic()>=deadline)
        with patch("cliplard.media_tools.subprocess.Popen") as spawn:
            with self.assertRaisesRegex(ValueError,"cancelled"):
                _run(command("pass"),5,1,cancelled=lambda:True)
            spawn.assert_not_called()

    def test_private_working_directory_and_stderr_discard(self):
        with tempfile.TemporaryDirectory() as tmp:
            result=_run(command("import os,sys;sys.stderr.write('secret');print(os.getcwd())"),5,8192,cwd=tmp)
            self.assertEqual(Path(result.decode().strip()).resolve(),Path(tmp).resolve())
            self.assertNotIn(b"secret",result)

    def test_disk_reserve_and_unknown_disk_fail_closed(self):
        for free in (DISK_RESERVE_BYTES+100,DISK_RESERVE_BYTES+99):
            with patch("cliplard.processing_input.shutil.disk_usage",return_value=SimpleNamespace(free=free)):
                if free==DISK_RESERVE_BYTES+100:
                    require_disk_space(".",100)
                else:
                    with self.assertRaisesRegex(ValueError,"Insufficient"):
                        require_disk_space(".",100)
        with patch("cliplard.processing_input.shutil.disk_usage",side_effect=OSError):
            with self.assertRaisesRegex(ValueError,"unavailable"):
                require_disk_space(".",100)
