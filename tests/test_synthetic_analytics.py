import hashlib
import json
from pathlib import Path
import tempfile
import unittest

from cliplard.migrations import SCHEMA_VERSION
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


class AnalyticsTests(unittest.TestCase):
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

    def test_persistent_idempotent_daily_import(self):
        with database(self.data) as conn:
            did=self.accepted(conn)
            first=self.ingest(conn,did)
            self.assertEqual(first["state"],"imported")
        with database(self.data) as conn:
            again=self.ingest(conn,did)
            self.assertEqual(again["state"],"unchanged")
            self.assertEqual(first["payload_sha256"],again["payload_sha256"])
            self.assertEqual(summary(conn,self.cid)["row_count"],1)
            with self.assertRaises(ValueError):
                self.ingest(conn,did,metrics=self.metrics(views=101))

    def test_missing_zero_and_empty_scope(self):
        with database(self.data) as conn:
            empty=summary(conn,self.cid)
            self.assertIsNone(empty["metrics"]["views"]["sum"])
            did=self.accepted(conn)
            self.ingest(conn,did)
            data=summary(conn,self.cid)["metrics"]
            self.assertEqual(data["likes"],{"sum":0,"known_rows":1,"missing_rows":0})
            self.assertEqual(data["comments"],{"sum":None,"known_rows":0,"missing_rows":1})

    def test_aggregate_and_date_filter(self):
        with database(self.data) as conn:
            did=self.accepted(conn)
            self.ingest(conn,did)
            self.ingest(conn,did,DAY,self.metrics(views=200,likes=None,comments=3))
            report=summary(conn,self.cid,clip_id=self.clip)
            self.assertEqual(report["row_count"],2)
            self.assertEqual(report["clip_count"],1)
            self.assertEqual(report["metrics"]["views"]["sum"],300)
            self.assertEqual(report["metrics"]["likes"],{"sum":0,"known_rows":1,"missing_rows":1})
            filtered=summary(conn,self.cid,start_day=DAY,end_day=2*DAY)
            self.assertEqual(filtered["metrics"]["views"]["sum"],200)
            self.assertEqual(summary(conn,self.cid,start_day=2*DAY)["row_count"],0)

    def test_timestamp_and_confirmation_validation(self):
        with database(self.data) as conn:
            did=self.accepted(conn)
            for day,now,changes in ((1,3*DAY,{}),(-DAY,3*DAY,{}),(True,3*DAY,{}),
                                    (DAY,DAY+10,{}),(0,3*DAY,{"confirmed":False}),
                                    (0,3*DAY,{"simulated":False})):
                with self.subTest(day=day,changes=changes),self.assertRaises(ValueError):
                    self.ingest(conn,did,day,now=now,**changes)
            with self.assertRaises(ValueError):
                summary(conn,self.cid,start_day=DAY,end_day=DAY)
            self.assertEqual(summary(conn,self.cid)["row_count"],0)

    def test_invalid_metric_values(self):
        with database(self.data) as conn:
            did=self.accepted(conn)
            for metrics in (self.metrics(views=True),self.metrics(likes=-1),self.metrics(views=1.5),
                            self.metrics(completed_views=101),self.metrics(watch_ms=10**12),
                            self.metrics(views=0,completed_views=0),self.metrics(extra=1),
                            {k:None for k in self.metrics()}):
                with self.subTest(metrics=metrics),self.assertRaises(ValueError):
                    self.ingest(conn,did,metrics=metrics)

    def test_only_accepted_fixture_and_campaign_scope(self):
        with database(self.data) as conn:
            did=self.reserved(conn)
            with self.assertRaises(ValueError):
                self.ingest(conn,did)
            self.start(conn,did)
            self.observe(conn,did,"ambiguous")
            with self.assertRaises(ValueError):
                self.ingest(conn,did)
            self.observe(conn,did,"accepted",expected="ambiguous",now=620)
            other=create_campaign(conn,"Other").id
            conn.commit()
            with self.assertRaises(ValueError):
                self.ingest(conn,did,campaign_id=other)
            self.ingest(conn,did)
            self.assertEqual(summary(conn,other)["row_count"],0)
            with self.assertRaises(ValueError):
                summary(conn,other,clip_id=self.clip)

    def test_tampering_rejected(self):
        with database(self.data) as conn:
            did=self.accepted(conn)
            self.ingest(conn,did)
            conn.execute("UPDATE synthetic_daily_metrics SET payload_json='{}'")
            conn.commit()
            with self.assertRaises(ValueError):
                summary(conn,self.cid)
            with self.assertRaises(ValueError):
                self.ingest(conn,did)

    def test_schema36_upgrade(self):
        with database(self.data) as conn:
            conn.execute("DROP TABLE local_write_recovery")
            conn.execute("DROP TABLE long_window_execution_observations")
            conn.execute("DROP TABLE advisory_caption_generation")
            conn.execute("DROP TABLE advisory_caption_revisions")
            conn.execute("DROP INDEX advisory_draft_campaign_identity")
            conn.execute("DROP TABLE advisory_edit_drafts")
            conn.execute("DROP TABLE advisory_clip_lineage")
            conn.execute("DROP INDEX long_run_campaign_identity")
            conn.execute("DROP TABLE long_window_attempt_evidence")
            conn.execute("DROP TABLE IF EXISTS media_runtime_attempts")
            conn.execute("DROP TABLE synthetic_daily_metrics")
            conn.execute("DROP TABLE IF EXISTS synthetic_learning_revisions")
            conn.execute("PRAGMA user_version=36")
        with database(self.data) as conn:
            self.assertEqual(conn.execute("PRAGMA user_version").fetchone()[0],SCHEMA_VERSION)
            self.assertEqual(summary(conn,self.cid)["row_count"],0)
