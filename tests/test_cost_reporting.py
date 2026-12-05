import json
from pathlib import Path
import tempfile
import unittest

from cliplard.campaigns import create_campaign
from cliplard.cost_reporting import Assumptions, report
from cliplard.storage import database, register_candidate


class CostReportTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.path=self.root/"private-source.mp4"
        self.path.write_bytes(b"fixture")
        self.data=self.root/"db"
        with database(self.data) as conn:
            self.cid=create_campaign(conn,"A").id
            self.other=create_campaign(conn,"B").id
            register_candidate(conn,self.path)
            conn.executemany("INSERT INTO campaign_candidates VALUES (?,?)",
                             [(self.cid,str(self.path)),(self.other,str(self.path))])

    def add(self,conn,cid,identifier,start,end,state="completed"):
        conn.execute("""INSERT INTO inspection_runs
            (id,campaign_id,path,source_sha256,permission_sha256,started_at,finished_at,
             state,error_code,duration_seconds,width,height,has_audio)
            VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (identifier,cid,str(self.path),"a"*64,"b"*64,start,end,state,
             "inspection_failed" if state=="failed" else None,
             *( (3,320,180,1) if state=="completed" else (None,None,None,None))))
        conn.commit()

    def test_exact_cost_and_units(self):
        with database(self.data) as conn:
            self.add(conn,self.cid,"a",0,3600)
            r=report(conn,self.cid,0,3600,assumptions=Assumptions(100,200,150000,"USD"))
            self.assertEqual(r["covered_wall_seconds"],3600)
            self.assertEqual(r["estimate"]["energy_mwh_low"],100000)
            self.assertEqual(r["estimate"]["energy_mwh_high"],200000)
            self.assertEqual(r["estimate"]["cost_microunits_low"],15000)
            self.assertEqual(r["estimate"]["cost_microunits_high"],30000)
            self.assertFalse(r["measured_energy"])

    def test_overlap_clipping_failed_and_campaign_scope(self):
        with database(self.data) as conn:
            self.add(conn,self.cid,"a",0,100)
            self.add(conn,self.cid,"b",50,150,"failed")
            self.add(conn,self.other,"c",0,999)
            r=report(conn,self.cid,25,125)
            self.assertEqual(r["covered_wall_seconds"],100)
            self.assertEqual(r["summed_wall_seconds"],150)
            self.assertEqual(r["run_counts"],{"completed":1,"failed":1,"running":0})
            self.assertIsNone(r["estimate"])
            self.assertNotIn(str(self.path),json.dumps(r))

    def test_unknown_duration_and_no_data_not_zero_cost(self):
        with database(self.data) as conn:
            self.add(conn,self.cid,"a",4,4)
            self.add(conn,self.cid,"b",8,None,"running")
            r=report(conn,self.cid,0,20,assumptions=Assumptions(100,200,0,"USD"))
            self.assertEqual(r["zero_resolution_runs"],1)
            self.assertEqual(r["run_counts"]["running"],1)
            self.assertIsNone(r["estimate"])
            self.assertIsNone(report(conn,self.other,0,20)["estimate"])

    def test_half_open_boundaries(self):
        with database(self.data) as conn:
            self.add(conn,self.cid,"a",0,10)
            self.add(conn,self.cid,"b",20,30)
            self.add(conn,self.cid,"c",10,10)
            r=report(conn,self.cid,10,20)
            self.assertEqual(r["run_counts"]["completed"],1)
            self.assertEqual(r["covered_wall_seconds"],0)

    def test_invalid_requests(self):
        for args in ((True,200,1,"USD"),(200,100,1,"USD"),(0,5001,1,"USD"),
                     (0,100,-1,"USD"),(0,100,1,"usd"),(0,100,1.1,"USD")):
            with self.assertRaises(ValueError):
                Assumptions(*args)
        with database(self.data) as conn:
            for start,end in ((0,0),(10,1),(0,32*86400),(True,10)):
                with self.assertRaises(ValueError):
                    report(conn,self.cid,start,end)
            with self.assertRaises(ValueError):
                report(conn,"f"*32,0,10)

    def test_coverage_labels_and_explicit_zero_rate(self):
        with database(self.data) as conn:
            self.add(conn,self.cid,"a",0,1)
            r=report(conn,self.cid,0,2,assumptions=Assumptions(100,200,0,"USD"))
            self.assertEqual(r["estimate"]["cost_microunits_high"],0)
            self.assertFalse(r["complete_cost"])
            self.assertFalse(r["cross_campaign_additive"])
            self.assertFalse(r["guaranteed_revenue"])
            self.assertFalse(r["publishing_enabled"])

    def test_bounded_rows(self):
        from unittest.mock import patch
        with database(self.data) as conn:
            self.add(conn,self.cid,"a",0,1)
            self.add(conn,self.cid,"b",1,2)
            with patch("cliplard.cost_reporting.MAX_ROWS",1):
                with self.assertRaises(ValueError):
                    report(conn,self.cid,0,10)
