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


class AttemptTests(unittest.TestCase):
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

    def test_due_and_confirmation(self):
        with database(self.data) as conn:
            did=self.reserved(conn)
            self.assertEqual(status(conn,self.cid,did)["state"],"not_started")
            for now,confirmed in ((599,True),(600,False)):
                with self.assertRaises(ValueError):
                    self.start(conn,did,now=now,confirmed=confirmed)
            result=self.start(conn,did)
            self.assertTrue(result["requires_reconciliation"])
            self.assertFalse(result["published"])

    def test_pending_and_ambiguous_persist_across_restart(self):
        with database(self.data) as conn:
            did=self.reserved(conn)
            key=self.start(conn,did)["idempotency_key"]
        with database(self.data) as conn:
            with self.assertRaises(ValueError):
                self.start(conn,did,n=1)
            result=self.observe(conn,did,"ambiguous")
            self.assertTrue(result["requires_reconciliation"])
        with database(self.data) as conn:
            self.assertEqual(status(conn,self.cid,did)["idempotency_key"],key)
            with self.assertRaises(ValueError):
                self.start(conn,did,n=1,now=800)
            result=self.observe(conn,did,"accepted",expected="ambiguous",now=810)
            self.assertEqual(result["state"],"accepted")
            self.assertFalse(result["published"])
            with self.assertRaises(ValueError):
                self.start(conn,did,n=1,now=900)

    def test_rate_limit_and_retry_key(self):
        with database(self.data) as conn:
            did=self.reserved(conn)
            key=self.start(conn,did)["idempotency_key"]
            self.observe(conn,did,"rate_limited",cooldown=120)
            with self.assertRaises(ValueError):
                self.start(conn,did,n=1,now=729)
            result=self.start(conn,did,n=1,now=730)
            self.assertEqual([a["idempotency_key"] for a in result["attempts"]],[key,key])
            self.assertEqual(result["attempts"][0]["state"],"rate_limited")

    def test_bounded_retry_count_and_cooldown(self):
        with database(self.data) as conn:
            did=self.reserved(conn)
            for n in range(3):
                at=600+n*100
                self.start(conn,did,n=n,now=at)
                for cooldown in (None,True,59,86401):
                    with self.assertRaises(ValueError):
                        self.observe(conn,did,"not_found",n=n+1,now=at+1,cooldown=cooldown)
                self.observe(conn,did,"not_found",n=n+1,now=at+1,cooldown=60)
            self.assertFalse(status(conn,self.cid,did,clock=lambda:1000)["retry_window_open"])
            with self.assertRaises(ValueError):
                self.start(conn,did,n=3,now=1000)

    def test_terminal_rejection_and_stale_state(self):
        with database(self.data) as conn:
            did=self.reserved(conn)
            self.start(conn,did)
            with self.assertRaises(ValueError):
                self.start(conn,did)
            with self.assertRaises(ValueError):
                self.observe(conn,did,"accepted",expected="ambiguous")
            self.observe(conn,did,"rejected")
            with self.assertRaises(ValueError):
                self.observe(conn,did,"accepted")
            with self.assertRaises(ValueError):
                self.start(conn,did,n=1,now=800)

    def test_revocation_blocks_new_attempt_but_not_reconciliation(self):
        with database(self.data) as conn:
            did=self.reserved(conn)
            self.start(conn,did)
            revoke_local_permission(conn,self.cid,self.source)
            conn.commit()
            self.observe(conn,did,"not_found",cooldown=60)
            with self.assertRaises(ValueError):
                self.start(conn,did,n=1,now=700)
            self.assertEqual(len(status(conn,self.cid,did)["attempts"]),1)

    def test_scope_and_changed_provenance(self):
        with database(self.data) as conn:
            did=self.reserved(conn)
            other=create_campaign(conn,"Other").id
            conn.commit()
            with self.assertRaises(ValueError):
                status(conn,other,did)
            self.output.write_bytes(b"changed")
            with self.assertRaises(ValueError):
                self.start(conn,did)
            self.assertEqual(status(conn,self.cid,did)["attempts"],[])

    def test_schema33_upgrade(self):
        with database(self.data) as conn:
            did=self.reserved(conn)
            conn.execute("DROP TABLE IF EXISTS media_runtime_attempts")
            conn.execute("DROP TABLE synthetic_daily_metrics")
            conn.execute("DROP TABLE translation_revisions")
            conn.execute("DROP TABLE metadata_revisions")
            conn.execute("DROP TABLE mock_publication_attempts")
            conn.execute("DROP TABLE IF EXISTS synthetic_learning_revisions")
            conn.execute("PRAGMA user_version=33")
        with database(self.data) as conn:
            self.assertEqual(conn.execute("PRAGMA user_version").fetchone()[0],SCHEMA_VERSION)
            self.assertEqual(status(conn,self.cid,did)["state"],"not_started")
