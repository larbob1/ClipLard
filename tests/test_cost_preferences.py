import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest

from cliplard.__main__ import main
from cliplard.campaigns import create_campaign
from cliplard.cost_preferences import KEY,save,status,saved_report
from cliplard.cost_reporting import Assumptions
from cliplard.settings import DEFAULTS,read_settings,write_setting
from cliplard.storage import database


class CostPreferencesTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.values=Assumptions(100,200,150000,"USD")
        with database(self.root) as conn:
            self.cid=create_campaign(conn,"A").id

    def test_persistence_and_resource_isolation(self):
        with database(self.root) as conn:
            self.assertIsNone(status(conn)["assumptions"])
            self.assertEqual(save(conn,self.values,expected_revision=0,confirmed=True)["revision"],1)
            self.assertEqual(read_settings(conn),DEFAULTS)
            write_setting(conn,"max_local_jobs",2)
        with database(self.root) as conn:
            self.assertEqual(status(conn)["assumptions"]["currency"],"USD")
            self.assertEqual(read_settings(conn),dict(DEFAULTS,max_local_jobs=2))

    def test_stale_reset_and_explicit_confirmation(self):
        with database(self.root) as conn:
            save(conn,self.values,expected_revision=0,confirmed=True)
            for revision,confirm in ((0,True),(1,False),(True,True)):
                with self.assertRaises(ValueError):
                    save(conn,None,expected_revision=revision,confirmed=confirm)
            self.assertEqual(save(conn,None,expected_revision=1,confirmed=True)["revision"],2)
            self.assertIsNone(status(conn)["assumptions"])

    def test_generic_resource_write_cannot_modify_cost_preferences(self):
        with database(self.root) as conn:
            with self.assertRaises(ValueError):
                write_setting(conn,KEY,{})
            self.assertEqual(status(conn)["revision"],0)

    def test_invalid_stored_data_fails_closed(self):
        with database(self.root) as conn:
            conn.execute("INSERT INTO settings VALUES (?,?)",(KEY,'{"revision":1,"assumptions":{}}'))
            conn.commit()
            with self.assertRaises(ValueError):
                status(conn)
            with self.assertRaises(ValueError):
                read_settings(conn)

    def test_explicit_saved_report_revision(self):
        with database(self.root) as conn:
            with self.assertRaises(ValueError):
                saved_report(conn,self.cid,0,10)
            save(conn,self.values,expected_revision=0,confirmed=True)
            result=saved_report(conn,self.cid,0,10)
            self.assertEqual(result["assumptions_revision"],1)
            self.assertEqual(result["assumptions_source"],"saved_device_preference")
            self.assertIsNone(result["estimate"])

    def test_cli_round_trip(self):
        prefix=["--data-dir",str(self.root)]
        def run(*args):
            with contextlib.redirect_stdout(io.StringIO()) as out,contextlib.redirect_stderr(io.StringIO()):
                rc=main(prefix+list(args))
                return rc,json.loads(out.getvalue()) if out.getvalue() else None
        rc,data=run("cost-preferences-set","--revision","0","--confirm",
                    "--low-watts","100","--high-watts","200","--rate-microunits","150000","--currency","USD")
        self.assertEqual(rc,0)
        self.assertEqual(data["revision"],1)
        rc,data=run("cost-preview",self.cid,"--start-utc","0","--end-utc","10","--use-saved")
        self.assertEqual(rc,0)
        self.assertEqual(data["assumptions_revision"],1)
        self.assertEqual(run("cost-preview",self.cid,"--start-utc","0","--end-utc","10","--use-saved","--low-watts","100")[0],1)
        self.assertEqual(run("cost-preferences-reset","--revision","1","--confirm")[0],0)
