import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from cliplard.__main__ import main
from cliplard.desktop_resources import snapshot,save
from cliplard.resources import Resources,GIB
from cliplard.settings import DEFAULTS,read_settings,write_setting
from cliplard.storage import database


class DesktopResourcesTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name).resolve()
        self.good=Resources(30*GIB,8*GIB,10,20,4*GIB)

    def request(self,conn,**changes):
        old=snapshot(conn,self.good,clock=lambda:20)
        return json.dumps({"revision":old["revision"],"settings":{**old["settings"],**changes}})

    def test_snapshot_and_unknown_gpu(self):
        with database(self.root) as conn:
            data=snapshot(conn,Resources(30*GIB,8*GIB,10),clock=lambda:20)
            self.assertEqual(data["settings"],DEFAULTS)
            self.assertTrue(data["cpu_admission"]["allowed"])
            self.assertEqual(data["gpu_admission"]["reasons"],["gpu_unknown","vram_unknown"])
            self.assertIsNone(data["measurements"]["gaming"])
            self.assertFalse(data["publishing_enabled"])

    def test_atomic_save_and_refresh(self):
        with database(self.root) as conn:
            result=save(conn,self.request(conn,resource_mode="eco",max_local_jobs=3,gpu_busy_percent=45))
        with database(self.root) as conn:
            updated=snapshot(conn,self.good,clock=lambda:20)
            self.assertEqual(updated["revision"],result["revision"])
            self.assertEqual(updated["settings"],result["settings"])
            self.assertEqual(updated["cpu_admission"]["worker_limit"],1)

    def test_stale_save_does_not_overwrite_other_changes(self):
        with database(self.root) as conn:
            payload=self.request(conn,resource_mode="eco")
        with database(self.root) as conn:
            write_setting(conn,"min_free_ram_gb",6)
        with database(self.root) as conn:
            with self.assertRaisesRegex(ValueError,"refresh"):
                save(conn,payload)
            self.assertEqual(read_settings(conn),dict(DEFAULTS,min_free_ram_gb=6))

    def test_invalid_fields_and_types_are_atomic(self):
        with database(self.root) as conn:
            for updates in ({"resource_mode":"unknown"},{"max_local_jobs":True},{"gpu_busy_percent":101},
                            {"publishing_enabled":True},{"pause_while_gaming":1}):
                with self.subTest(updates=updates),self.assertRaises(ValueError):
                    save(conn,self.request(conn,**updates))
            self.assertEqual(read_settings(conn),DEFAULTS)
            for payload in ("[]","{}", "x"*4097):
                with self.assertRaises(ValueError):
                    save(conn,payload)

    def test_mode_and_active_reservations_explained(self):
        with database(self.root) as conn:
            save(conn,self.request(conn,resource_mode="idle_only"))
            conn.execute("INSERT INTO media_slots VALUES ('fixture','inspect',10)")
            conn.commit()
            data=snapshot(conn,self.good,clock=lambda:20)
            self.assertEqual(data["running"],1)
            self.assertEqual(data["cpu_admission"]["reasons"],["worker_limit","idle_not_confirmed"])
            save(conn,self.request(conn,resource_mode="gaming"))
            data=snapshot(conn,self.good,clock=lambda:20)
            self.assertIn("gaming",data["cpu_admission"]["reasons"])
            self.assertEqual(conn.execute("SELECT COUNT(*) FROM media_slots").fetchone()[0],1)

    def test_cli_read_and_save_roundtrip(self):
        prefix=["--data-dir",str(self.root)]
        with patch("cliplard.__main__.sample_media",return_value=self.good),contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(main(prefix+["desktop-resources"]),0)
            data=json.loads(out.getvalue())
        payload=json.dumps({"revision":data["revision"],"settings":{**data["settings"],"gpu_busy_percent":60}}).encode()
        with patch("cliplard.__main__.sys.stdin") as stream,contextlib.redirect_stdout(io.StringIO()) as out:
            stream.buffer.read.return_value=payload
            self.assertEqual(main(prefix+["desktop-resources-save"]),0)
            self.assertEqual(json.loads(out.getvalue())["settings"]["gpu_busy_percent"],60)
        with database(self.root) as conn:
            self.assertEqual(read_settings(conn)["gpu_busy_percent"],60)

    def test_vram_setting_persists_and_changes_admission(self):
        with database(self.root) as conn:
            save(conn,self.request(conn,min_free_vram_gb=5))
        with database(self.root) as conn:
            result=snapshot(conn,self.good,clock=lambda:20)
            self.assertEqual(result["settings"]["min_free_vram_gb"],5)
            self.assertEqual(result["gpu_admission"]["reasons"],["vram_low"])
            self.assertTrue(result["cpu_admission"]["allowed"])
            self.assertIsNone(result["measurements"]["gpu_temperature_c"])
