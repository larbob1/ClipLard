import hashlib
import json
import csv
from pathlib import Path
import tempfile
import unittest

from cliplard.campaigns import create_campaign,set_paused
from cliplard.clip_candidates import generate_candidates,review_candidate,_row
from cliplard.clip_library import record_prepared,mark_export
from cliplard.eligibility import record_local_permission,revoke_local_permission
from cliplard.media_tools import MediaInfo
from cliplard.storage import database,register_candidate
from cliplard.transcription import Transcript,Segment
from cliplard.mock_accounts import change
from cliplard.publication_drafts import create
from cliplard.mock_publication_schedule import reserve
from cliplard.mock_publication_attempts import status,begin,reconcile
from cliplard.synthetic_analytics import import_day,summary,DAY
from cliplard.analytics_dashboard import dashboard,export_csv


class DashboardTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name).resolve()
        self.data=self.root/"db"
        self.source=self.root/"source.mp4"
        self.source.write_bytes(b"synthetic")
        self.output=self.root/"export.mp4"
        self.output.write_bytes(b"export bytes")
        self.clock=lambda:20
        with database(self.data) as conn:
            self.cid=create_campaign(conn,"Library").id
            set_paused(conn,self.cid,False)
            register_candidate(conn,self.source)
            conn.execute("INSERT INTO campaign_candidates VALUES (?,?)",(self.cid,str(self.source)))
            record_local_permission(conn,self.cid,self.source,"Synthetic",now=10)
            sha=conn.execute("SELECT sha256 FROM local_permissions").fetchone()[0]
            t=Transcript("en",6000,(Segment(1000,5000,"Example."),))
            conn.execute("INSERT INTO transcripts VALUES (?,?,?,?,?,?,?,?,?,?)",
                ("t",self.cid,str(self.source),sha,"fixture-test","test",0,6000,11,json.dumps(t.to_dict())))
        with database(self.data) as conn:
            self.candidate=generate_candidates(conn,self.cid,"t",clock=lambda:12,
                min_ms=1000,max_ms=6000,target_ms=4000)[0]["id"]
        with database(self.data) as conn:
            review_candidate(conn,self.cid,self.candidate,"approved",clock=lambda:13)
        with database(self.data) as conn:
            self.clip=self.export(conn,self.output,"exported")

    def export(self,conn,path,state):
        row=_row(conn,self.cid,self.candidate)
        payload=b"export bytes"
        identifier=record_prepared(conn,row,path,hashlib.sha256(payload).hexdigest(),len(payload),
                                   MediaInfo(4,320,180,25,True),now=15)
        if state!="prepared":
            mark_export(conn,identifier,state)
        conn.commit()
        return identifier


    def account(self,conn,platform="youtube"):
        a=change(conn,json.dumps({"action":"create","platform":platform,"confirmed":True}),clock=lambda:16)
        return change(conn,json.dumps({"action":"authorize","id":a["id"],"revision":a["revision"],"confirmed":True}),clock=lambda:17)

    def request(self,account,**overrides):
        return json.dumps({"campaign_id":self.cid,"clip_id":self.clip,"account_id":account["id"],
                           "metadata":{"title":"Example clip","description":"Offline fixture"},
                           "confirmed":True,**overrides})

    def draft(self,conn):
        return create(conn,self.request(self.account(conn)),clock=self.clock)


    def slot(self,conn,draft,stamp,**overrides):
        data={"campaign_id":self.cid,"draft_id":draft["id"],"scheduled_at":stamp,
              "timezone":"UTC","spacing_seconds":300,"confirmed":True,**overrides}
        return reserve(conn,json.dumps(data),clock=self.clock)


    def reserved(self,conn):
        d=self.draft(conn)
        self.slot(conn,d,600)
        return d["id"]

    def start(self,conn,did,n=0,now=600,confirmed=True):
        return begin(conn,self.cid,did,expected_attempt=n,confirmed=confirmed,clock=lambda:now)

    def observe(self,conn,did,outcome,n=1,expected="pending",now=610,cooldown=None):
        return reconcile(conn,self.cid,did,attempt=n,expected_state=expected,outcome=outcome,
                         cooldown_seconds=cooldown,confirmed=True,clock=lambda:now)


    def accepted(self,conn):
        did=self.reserved(conn)
        self.start(conn,did)
        self.observe(conn,did,"accepted")
        return did

    def metrics(self,**changes):
        return {"views":100,"likes":0,"comments":None,"shares":5,
                "watch_ms":120000,"completed_views":50,**changes}

    def ingest(self,conn,did,day=0,metrics=None,now=3*DAY,**changes):
        data={"campaign_id":self.cid,"draft_id":did,"day_utc":day,
              "metrics":self.metrics() if metrics is None else metrics,
              "simulated":True,"confirmed":True,**changes}
        return import_day(conn,json.dumps(data),clock=lambda:now)


    def test_missing_day_differs_from_zero(self):
        with database(self.data) as conn:
            did=self.accepted(conn)
            self.ingest(conn,did,0,self.metrics(views=0,watch_ms=0,completed_views=0))
            self.ingest(conn,did,2*DAY,self.metrics(views=None,watch_ms=None,completed_views=None))
            report=dashboard(conn,[self.cid],0,3*DAY)
            self.assertTrue(report["simulated"])
            self.assertFalse(report["publishing_enabled"])
            days=report["campaigns"][0]["days"]
            self.assertEqual([d["views"] for d in days],[0,None,None])
            self.assertEqual([d["row_count"] for d in days],[1,0,1])
            self.assertEqual([d["views_known_rows"] for d in days],[1,0,0])

    def test_paired_weighted_watch_and_completion(self):
        with database(self.data) as conn:
            did=self.accepted(conn)
            self.ingest(conn,did,0,self.metrics(views=100,watch_ms=200000,completed_views=25))
            self.ingest(conn,did,DAY,self.metrics(views=300,watch_ms=None,completed_views=150))
            self.ingest(conn,did,2*DAY,self.metrics(views=None,watch_ms=900000,completed_views=100))
            result=dashboard(conn,[self.cid],0,3*DAY)["campaigns"][0]
            self.assertEqual(result["average_watch_ms"],{"value":2000.0,"paired_rows":1,"denominator_views":100})
            self.assertEqual(result["completion_fraction"],{"value":.4375,"paired_rows":2,"denominator_views":400})

    def test_zero_denominator_and_empty_report(self):
        with database(self.data) as conn:
            empty=dashboard(conn,[self.cid],0,DAY)["campaigns"][0]
            self.assertIsNone(empty["average_watch_ms"]["value"])
            did=self.accepted(conn)
            self.ingest(conn,did,metrics=self.metrics(views=0,watch_ms=0,completed_views=0))
            report=dashboard(conn,[self.cid],0,DAY)["campaigns"][0]
            self.assertEqual(report["completion_fraction"],{"value":None,"paired_rows":1,"denominator_views":0})

    def test_comparison_and_read_only(self):
        with database(self.data) as conn:
            other=create_campaign(conn,"=not exported").id
            conn.commit()
            did=self.accepted(conn)
            self.ingest(conn,did)
            before=conn.total_changes
            result=dashboard(conn,[other,self.cid],0,DAY)
            self.assertEqual([r["campaign_id"] for r in result["campaigns"]],[other,self.cid])
            self.assertIsNone(result["campaigns"][0]["summary"]["metrics"]["views"]["sum"])
            self.assertEqual(result["campaigns"][1]["summary"]["metrics"]["views"]["sum"],100)
            self.assertEqual(conn.total_changes,before)

    def test_bounded_selection(self):
        with database(self.data) as conn:
            for ids,start,end in (([],0,DAY),([self.cid,self.cid],0,DAY),
                                  ([self.cid],0,32*DAY),([self.cid],1,DAY),
                                  ([self.cid],DAY,DAY),(["f"*32],0,DAY)):
                with self.subTest(ids=ids,start=start,end=end),self.assertRaises(ValueError):
                    dashboard(conn,ids,start,end)

    def test_csv_missing_values_and_formula_safe_fields(self):
        with database(self.data) as conn:
            other=create_campaign(conn,"=1+1").id
            conn.commit()
            did=self.accepted(conn)
            self.ingest(conn,did)
            dest=self.root/"report.csv"
            with self.assertRaises(ValueError):
                export_csv(conn,[other,self.cid],0,2*DAY,dest)
            result=export_csv(conn,[other,self.cid],0,2*DAY,dest,confirmed=True)
            self.assertEqual(result["rows"],4)
            with dest.open(newline="",encoding="utf-8") as stream:
                records=list(csv.DictReader(stream))
            self.assertEqual(records[0]["views"],"")
            self.assertEqual(records[2]["views"],"100")
            self.assertEqual(records[3]["views"],"")
            original=dest.read_bytes()
            self.assertNotIn(b"=1+1",original)
            self.assertNotIn(str(self.root).encode(),original)
            with self.assertRaises(FileExistsError):
                export_csv(conn,[other,self.cid],0,2*DAY,dest,confirmed=True)
            self.assertEqual(dest.read_bytes(),original)

    def test_tampered_metric_refuses_dashboard_and_export(self):
        with database(self.data) as conn:
            did=self.accepted(conn)
            self.ingest(conn,did)
            conn.execute("UPDATE synthetic_daily_metrics SET payload_json='{}'")
            conn.commit()
            with self.assertRaises(ValueError):
                dashboard(conn,[self.cid],0,DAY)
            dest=self.root/"bad.csv"
            with self.assertRaises(ValueError):
                export_csv(conn,[self.cid],0,DAY,dest,confirmed=True)
            self.assertFalse(dest.exists())

    def test_aggregation_matches_reference_with_missing_zero_and_large_values(self):
        from cliplard.synthetic_analytics import _aggregate,LIMITS
        from cliplard.analytics_dashboard import _paired
        rows=[]
        for i in range(137):
            metrics={k:None if (i+j)%4==0 else 0 if (i+j)%3==0 else limit
                     for j,(k,limit) in enumerate(LIMITS.items())}
            rows.append({"draft_id":str(i%7),"clip_id":str(i%3),"metrics":metrics})
        for data in ([],rows[:1],rows[:32],rows):
            actual=_aggregate(data)
            self.assertEqual(actual["row_count"],len(data))
            self.assertEqual(actual["draft_count"],len({r["draft_id"] for r in data}))
            self.assertEqual(actual["clip_count"],len({r["clip_id"] for r in data}))
            for key in LIMITS:
                known=[r["metrics"][key] for r in data if r["metrics"][key] is not None]
                self.assertEqual(actual["metrics"][key],{"sum":sum(known) if known else None,
                    "known_rows":len(known),"missing_rows":len(data)-len(known)})
            for key in ("watch_ms","completed_views"):
                pairs=[(r["metrics"]["views"],r["metrics"][key]) for r in data
                       if r["metrics"]["views"] is not None and r["metrics"][key] is not None]
                views=sum(v for v,_ in pairs)
                self.assertEqual(_paired(data,key),{"value":round(sum(n for _,n in pairs)/views,6) if views else None,
                    "paired_rows":len(pairs),"denominator_views":views})
