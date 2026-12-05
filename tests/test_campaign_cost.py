import contextlib
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from cliplard.__main__ import main
from cliplard.campaigns import create_campaign
from cliplard.cost_reporting import Assumptions
from cliplard.cost_preferences import save
from cliplard import campaign_cost, cost_reporting
from cliplard.storage import database,register_candidate


class CombinedCostTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root=Path(temp.name)
        self.path=self.root/"private.mp4"
        self.path.write_bytes(b"fixture")
        self.data=self.root/"db"
        self.a=Assumptions(100,200,150000,"USD")
        with database(self.data) as conn:
            self.cid=create_campaign(conn,"A").id
            self.other=create_campaign(conn,"B").id
            register_candidate(conn,self.path)
            conn.executemany("INSERT INTO campaign_candidates VALUES (?,?)",
                             [(self.cid,str(self.path)),(self.other,str(self.path))])

    def inspection(self,conn,cid,identifier,start,end):
        conn.execute("""INSERT INTO inspection_runs
            (id,campaign_id,path,source_sha256,permission_sha256,started_at,finished_at,
             state,duration_seconds,width,height,has_audio)
            VALUES (?,?,?,?,?,?,?,'completed',3,320,180,1)""",
            (identifier,cid,str(self.path),"a"*64,"b"*64,start,end))

    def attempt(self,conn,cid,identifier,start,ms):
        conn.execute("""INSERT INTO media_tasks
            (id,campaign_id,kind,request_json,request_sha256,state,priority,attempts,created_at)
            VALUES (?,?,'transcribe','{}',?,'completed',50,1,?)""",
            (identifier,cid,"c"*64,start))
        conn.execute("INSERT INTO media_runtime_attempts VALUES (?,1,?,'completed',?)",
                     (identifier,start,ms))

    def test_combined_scope_and_no_total_estimate(self):
        with database(self.data) as conn:
            self.inspection(conn,self.cid,"i",0,3600)
            self.inspection(conn,self.other,"j",0,7200)
            self.attempt(conn,self.cid,"t",0,7200000)
            self.attempt(conn,self.other,"u",0,100)
            conn.commit()
            result=campaign_cost.report(conn,self.cid,0,3600,assumptions=self.a)
            self.assertEqual(result["inspection"]["estimate"]["cost_microunits_low"],15000)
            self.assertEqual(result["queued_workers"]["by_kind"]["transcribe"]["summed_task_ms"],7200000)
            self.assertIsNone(result["estimated_total_device_cost_microunits"])
            self.assertFalse(result["complete_cost"])
            self.assertFalse(result["guaranteed_revenue"])
            self.assertNotIn(str(self.path),json.dumps(result))

    def test_empty_and_explicit_saved_assumptions(self):
        with database(self.data) as conn:
            with self.assertRaises(ValueError):
                campaign_cost.report(conn,self.cid,0,10,use_saved=True)
            save(conn,self.a,expected_revision=0,confirmed=True)
            empty=campaign_cost.report(conn,self.cid,0,10)
            self.assertIsNone(empty["assumptions"])
            self.assertIsNone(empty["inspection"]["estimate"])
            self.assertIsNone(empty["queued_workers"]["by_kind"]["render"]["summed_task_ms"])
            result=campaign_cost.report(conn,self.cid,0,10,use_saved=True)
            self.assertEqual(result["assumptions_revision"],1)
            self.assertEqual(result["assumptions"]["currency"],"USD")
            with self.assertRaises(ValueError):
                campaign_cost.report(conn,self.cid,0,10,use_saved=True,assumptions=self.a)

    def test_snapshot_excludes_concurrent_commit(self):
        with database(self.data) as conn:
            self.inspection(conn,self.cid,"i",0,10)
            conn.commit()
            original=cost_reporting._report_locked
            def interleave(*args):
                result=original(*args)
                with database(self.data) as other:
                    self.attempt(other,self.cid,"t",2,500)
                return result
            with patch("cliplard.cost_reporting._report_locked",side_effect=interleave):
                result=campaign_cost.report(conn,self.cid,0,10)
            self.assertEqual(result["queued_workers"]["by_kind"]["transcribe"]["attempt_count"],0)
            self.assertEqual(campaign_cost.report(conn,self.cid,0,10)["queued_workers"]["by_kind"]["transcribe"]["attempt_count"],1)

    def test_invalid_input_and_transaction_ownership(self):
        with database(self.data) as conn:
            for start,end in ((0,0),(True,2),(0,32*86400)):
                with self.assertRaises(ValueError):
                    campaign_cost.report(conn,self.cid,start,end)
            with self.assertRaises(ValueError):
                campaign_cost.report(conn,"f"*32,0,10)
            conn.execute("BEGIN")
            with self.assertRaises(ValueError):
                campaign_cost.report(conn,self.cid,0,10)
            self.assertTrue(conn.in_transaction)
            conn.rollback()

    def test_cli_round_trip(self):
        with contextlib.redirect_stdout(io.StringIO()) as out,contextlib.redirect_stderr(io.StringIO()):
            rc=main(["--data-dir",str(self.data),"campaign-cost-report",self.cid,
                     "--start-utc","0","--end-utc","10","--low-watts","100",
                     "--high-watts","200","--rate-microunits","150000","--currency","USD"])
            self.assertEqual(rc,0)
            self.assertEqual(json.loads(out.getvalue())["assumptions_source"],"inline")

    def test_desktop_cost_report_read_only_scenario_and_saved(self):
        from cliplard.desktop_cost import report
        with database(self.data) as conn:
            self.inspection(conn,self.cid,"i",0,3600)
            conn.commit()
            save(conn,self.a,expected_revision=0,confirmed=True)
        before=(self.data/"cliplard.sqlite3").read_bytes()
        req={"campaign_id":self.cid,"start_utc":0,"end_utc":3600,"mode":"inline",
             "assumptions":{"low_watts":100,"high_watts":200,"rate_microunits_per_kwh":150000,"currency":"USD"}}
        result=report(self.data,json.dumps(req))
        self.assertEqual(result["inspection"]["estimate"]["cost_microunits_low"],15000)
        self.assertTrue(result["read_only"])
        self.assertFalse(result["preferences_changed"])
        self.assertEqual(report(self.data,json.dumps({**req,"mode":"saved","assumptions":None}))["assumptions_revision"],1)
        self.assertIsNone(report(self.data,json.dumps({**req,"mode":"none","assumptions":None}))["inspection"]["estimate"])
        self.assertEqual((self.data/"cliplard.sqlite3").read_bytes(),before)

    def test_desktop_cost_invalid_request_does_not_initialize(self):
        from cliplard.desktop_cost import report
        missing=self.root/"absent"
        req={"campaign_id":self.cid,"start_utc":0,"end_utc":10,"mode":"none","assumptions":None}
        for raw in ('{"mode":"none","mode":"saved"}',json.dumps({**req,"mode":"saved","assumptions":{}}),
                    json.dumps({**req,"mode":"inline","assumptions":None}),"x"*2049):
            with self.assertRaises(ValueError):
                report(missing,raw)
        with self.assertRaises(OSError):
            report(missing,json.dumps(req))
        self.assertFalse(missing.exists())
